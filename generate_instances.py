"""Génération d'un cas P1 et de son extension horaire P2, avec plan réalisable."""

import argparse
import json
from dataclasses import asdict, replace
from math import ceil, isfinite
from pathlib import Path
from random import Random

from instance_reader import load_instance, _rounded_euclidean
from model_p2 import Schedule


def generate_case(path, *, stations=4, products=2, periods=2, trucks=2, trips=2,
                  seed=1, margin=20, bays=1):
    """Écrit un .dat au format MCD et un .json portant les paramètres du projet.

    Le plan témoin dessert au plus deux stations par tournée, dans l'ordre des
    indices. La graine détermine géographie, demandes, stocks et services.
    """
    if min(stations, products, periods, trucks, trips, bays) < 1 or margin < 0:
        raise ValueError("Dimensions positives et marge de fenêtre non négative requises.")
    if stations > 2 * trucks * trips:
        raise ValueError("Le plan témoin requiert n <= 2 × camions × tournées.")
    rng = Random(seed)
    path = Path(path)
    if path.suffix != ".dat":
        raise ValueError("Le fichier de base doit porter l'extension .dat.")
    rng_points = rng.sample([(x, y) for x in range(-20, 21) for y in range(-20, 21)
                             if (x, y) != (0, 0)], stations)
    coords = [(0, 0)] + rng_points
    travel = [[ceil(60 * _rounded_euclidean(a, b) / 50) for b in coords] for a in coords]
    # Deux stations par tournée et un compartiment de chaque produit pour chacune.
    compartments = [[rng.randrange(45, 61) * 100 for _ in range(2 * products)]
                    for _ in range(trucks)]
    lines = [f"{stations} {products} {2 * products} {trucks} {periods}", "0 0",
             " ".join(str(v) for truck in compartments for v in truck)]
    safety = [[0] * (products + 1)]
    max_load = [0]
    for i in range(1, stations + 1):
        demand = [[100 * rng.randint(12, 40) for _ in range(periods)] for _ in range(products)]
        reserve = [100 * rng.randint(2, 6) for _ in range(products)]
        initial = [s + rng.choice((0, 0, d[0])) for s, d in zip(reserve, demand)]
        tanks = [v + 2 * max(d) for v, d in zip(initial, demand)]
        fields = [*coords[i], *initial, *(v for d in demand for v in d)]
        for cap in tanks:
            fields.extend((cap, 0))
        lines.append(" ".join(map(str, fields)))
        safety.append([0] + reserve)
        max_load.append(sum(max(d) for d in demand))

    day, setup, rate = 720, 10, 250
    service = [0] + [rng.randint(25, 45) for _ in range(stations)]
    opening, closing = [0] * (stations + 1), [day] * (stations + 1)
    truck_free, bay_free = [0] * trucks, 0
    for route, first in enumerate(range(1, stations + 1, 2)):
        vehicle = route % trucks
        stops = list(range(first, min(first + 2, stations + 1)))
        clock = max(truck_free[vehicle], bay_free)
        clock += setup + ceil(sum(max_load[i] for i in stops) / rate)
        bay_free = clock
        previous = 0
        for i in stops:
            clock += travel[previous][i]
            opening[i] = max(0, clock - margin)
            clock += service[i]
            closing[i] = min(day, clock + margin)
            previous = i
        truck_free[vehicle] = clock + travel[previous][0]
    if max(truck_free) > day:
        raise ValueError("Le plan témoin dépasse 720 minutes. Réduire la taille ou ajouter des camions.")

    schedule = Schedule(bays, day, setup, rate, travel, service, opening, closing)
    schedule.validate(stations)
    metadata = dict(seed=seed, margin=margin, max_trips=trips, safety_stock=safety,
                    schedule=asdict(schedule))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def load_case(path, *, with_schedule=True):
    """Recharge les paramètres communs et, pour P2, les horaires du .json."""
    path = Path(path)
    metadata = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    instance = load_instance(path, max_trips=metadata["max_trips"])
    safety = metadata["safety_stock"]
    if (len(safety) != instance.n + 1
            or any(len(row) != instance.m + 1 for row in safety)
            or any(not 0 <= safety[i][p] <= instance.initial_inventory[i][p]
                   <= instance.tank_capacity[i][p]
                   for i in range(1, instance.n + 1) for p in range(1, instance.m + 1))):
        raise ValueError("Vérifier les stocks du scénario.")
    capacities = metadata.get("compartment_sizes", [row[1:] for row in instance.compartment_sizes[1:]])
    if (not isinstance(capacities, list) or len(capacities) != instance.k
            or any(not isinstance(row, list) or not row
                   or any(type(capacity) is not int or capacity <= 0 for capacity in row)
                   for row in capacities)):
        raise ValueError("Fournir au moins une capacité entière positive par camion.")
    distances = metadata.get("distances", instance.distances)
    size = instance.n + 1
    if (not isinstance(distances, list) or len(distances) != size
            or any(not isinstance(row, list) or len(row) != size for row in distances)
            or any(type(d) not in (int, float) or not isfinite(d) or d < 0
                   for row in distances for d in row)
            or any(distances[i][i] != 0 for i in range(size))):
        raise ValueError("La matrice des distances doit inclure le dépôt, avec des distances "
                         "finies, non négatives et une diagonale nulle.")
    instance = replace(
        instance,
        distances=distances,
        comps=max(map(len, capacities)),
        compartment_sizes=[[0]] + [[0, *row] for row in capacities],
        safety_stock=safety,
        minimum_delivery=metadata.get("minimum_delivery", instance.minimum_delivery),
    )
    if not with_schedule:
        return instance, None
    if "schedule" not in metadata:
        raise ValueError("Le mode p2 attend une section schedule dans le fichier JSON.")
    schedule = Schedule(**metadata["schedule"])
    schedule.validate(instance.n)
    return instance, schedule


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Fichier .dat à créer, accompagné de son .json")
    for name, default in dict(stations=4, products=2, periods=2, trucks=2, trips=2,
                              seed=1, margin=20, bays=1).items():
        parser.add_argument("--" + name, type=int, default=default)
    args = vars(parser.parse_args())
    generate_case(**args)
