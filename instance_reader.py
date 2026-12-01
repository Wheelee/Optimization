"""Lecture des instances MCD et des instances générales de réapprovisionnement."""

import json
from dataclasses import dataclass, replace
from math import hypot, isfinite
from pathlib import Path
from typing import List, Optional, Tuple, Union


@dataclass
class Instance:
    """Regroupe les dimensions et tableaux lus dans une instance MCD.

    Le dépôt porte l'indice 0. Les stations, produits, camions, compartiments et
    périodes commencent à 1. Le champ comps donne le maximum de compartiments
    par camion et station_order conserve les identifiants d'origine.
    """
    n: int
    m: int
    comps: int
    k: int
    h: int
    coordinates: Optional[List[Tuple[int, int]]]
    compartment_sizes: List[List[float]]
    initial_inventory: List[List[float]]
    demand: List[List[List[float]]]
    tank_capacity: List[List[float]]
    holding_cost: List[List[float]]
    safety_stock: List[List[float]]
    max_trips: Union[int, List[int]]
    distances: List[List[float]]
    station_order: List[int]

    @property
    def vehicles(self) -> int:
        """Renvoie le nombre de camions (alias lisible du paramètre k)."""
        return self.k

    @property
    def periods(self) -> int:
        """Renvoie le nombre de périodes (alias lisible du paramètre h)."""
        return self.h

    def trip_limit(self, vehicle: int) -> int:
        """Renvoie le plafond commun ou celui du camion demandé."""
        if isinstance(self.max_trips, list):
            return self.max_trips[vehicle - 1]
        return self.max_trips

    def compartments(self, vehicle: int) -> range:
        return range(1, len(self.compartment_sizes[vehicle]))


def _rounded_euclidean(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Calcule la distance euclidienne, arrondie à l'entier (0,5 vers le haut)."""
    return int(hypot(a[0] - b[0], a[1] - b[1]) + 0.5)


def _order_stations(instance: Instance, option: int) -> List[int]:
    """Renvoie les identifiants des stations dans l'ordre choisi, sans les modifier.

    Options : 0 = ordre du fichier ; 1 = demande totale décroissante ;
    2 = demande du produit 1 décroissante ; 3/4 = distance au dépôt
    croissante/décroissante. Une option inconnue déclenche ValueError.
    """
    stations = list(range(1, instance.n + 1))

    if option == 0:
        return stations

    if option == 1:
        return sorted(
            stations,
            key=lambda i: sum(
                instance.demand[i][p][t]
                for p in range(1, instance.m + 1)
                for t in range(1, instance.h + 1)
            ),
            reverse=True,
        )

    if option == 2:
        return sorted(
            stations,
            key=lambda i: sum(
                instance.demand[i][1][t]
                for t in range(1, instance.h + 1)
            ),
            reverse=True,
        )

    if option == 3:
        return sorted(
            stations,
            key=lambda i: instance.distances[0][i],
        )

    if option == 4:
        return sorted(
            stations,
            key=lambda i: instance.distances[0][i],
            reverse=True,
        )

    raise ValueError("option doit valoir 0, 1, 2, 3 ou 4")


def _reorder(instance: Instance, station_order: List[int]) -> Instance:
    """Crée une instance réindexée selon station_order en conservant le dépôt à 0.

    Réordonne les données des stations et les deux axes de la matrice des
    distances. Les caractéristiques des camions restent identiques.
    """
    order = [0] + station_order

    return replace(
        instance,
        coordinates=(None if instance.coordinates is None
                     else [instance.coordinates[i] for i in order]),
        initial_inventory=[instance.initial_inventory[i][:] for i in order],
        demand=[[product[:] for product in instance.demand[i]] for i in order],
        tank_capacity=[instance.tank_capacity[i][:] for i in order],
        holding_cost=[instance.holding_cost[i][:] for i in order],
        safety_stock=[instance.safety_stock[i][:] for i in order],
        distances=[
            [instance.distances[i][j] for j in order]
            for i in order
        ],
        station_order=station_order,
    )


def load_instance(
    path: Union[str, Path],
    option: int = 0,
    max_trips: Optional[Union[int, List[int]]] = None,
) -> Instance:
    """Charge et vérifie une instance MCD (.dat) ou du cas général (.json)."""
    path = Path(path)
    content = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        instance = _load_json(content)
    else:
        instance = _load_mcd(content)
    if max_trips is not None:
        instance.max_trips = max_trips
    _validate_instance(instance)
    station_order = _order_stations(instance, option)
    return _reorder(instance, station_order) if option else instance


def _load_mcd(content: str) -> Instance:
    """Lit le format MCD, avec stock de sécurité nul et une tournée par défaut."""
    tokens = content.split()

    cursor = 0

    def take_int() -> int:
        """Lit le prochain entier et avance le curseur ; signale une fin prématurée."""
        nonlocal cursor
        if cursor >= len(tokens):
            raise ValueError(
                f"Fichier incomplet à la position {cursor}"
            )
        value = int(tokens[cursor])
        cursor += 1
        return value

    def take_float() -> float:
        """Lit le prochain réel et avance le curseur ; signale une fin prématurée."""
        nonlocal cursor
        if cursor >= len(tokens):
            raise ValueError(
                f"Fichier incomplet à la position {cursor}"
            )
        value = float(tokens[cursor])
        cursor += 1
        return value

    n, m, comps, k, h = (take_int() for _ in range(5))
    if min(n, m, comps, k, h) < 1:
        raise ValueError("Les cinq dimensions MCD doivent être strictement positives")

    coordinates = [(take_int(), take_int())]

    compartment_sizes = [[0] * (comps + 1) for _ in range(k + 1)]

    for vehicle in range(1, k + 1):
        for compartment in range(1, comps + 1):
            compartment_sizes[vehicle][compartment] = take_int()

    initial_inventory = [[0] * (m + 1) for _ in range(n + 1)]
    demand = [
        [[0] * (h + 2) for _ in range(m + 1)]
        for _ in range(n + 1)
    ]
    tank_capacity = [[0] * (m + 1) for _ in range(n + 1)]
    holding_cost = [[0.0] * (m + 1) for _ in range(n + 1)]
    safety_stock = [[0] * (m + 1) for _ in range(n + 1)]

    for station in range(1, n + 1):
        coordinates.append((take_int(), take_int()))

        for product in range(1, m + 1):
            initial_inventory[station][product] = take_int()

        for product in range(1, m + 1):
            for period in range(1, h + 1):
                demand[station][product][period] = take_int()

        for product in range(1, m + 1):
            tank_capacity[station][product] = take_int()
            holding_cost[station][product] = take_float()

    if cursor != len(tokens):
        raise ValueError(
            f"{len(tokens) - cursor} valeur(s) inattendue(s) à la fin"
        )

    distances = [
        [
            _rounded_euclidean(coordinates[i], coordinates[j])
            for j in range(n + 1)
        ]
        for i in range(n + 1)
    ]

    return Instance(
        n=n,
        m=m,
        comps=comps,
        k=k,
        h=h,
        coordinates=coordinates,
        compartment_sizes=compartment_sizes,
        initial_inventory=initial_inventory,
        demand=demand,
        tank_capacity=tank_capacity,
        holding_cost=holding_cost,
        safety_stock=safety_stock,
        max_trips=1,
        distances=distances,
        station_order=list(range(1, n + 1)),
    )


def _load_json(content: str) -> Instance:
    """Lit les tableaux JSON sans indices fictifs, sauf le dépôt des distances."""
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError("L'instance JSON doit être un objet")

    def array(value, label, size=None):
        if not isinstance(value, list) or not value or (size is not None and len(value) != size):
            expected = "non vide" if size is None else f"de longueur {size}"
            raise ValueError(f"{label} doit être un tableau {expected}")
        return value

    initial = array(data.get("initial_inventory"), "initial_inventory")
    n = len(initial)
    m = len(array(initial[0], "initial_inventory[0]"))

    def station_matrix(value, label):
        rows = array(value, label, n)
        return [[0] * (m + 1)] + [[0, *array(row, label, m)] for row in rows]

    demand_rows = array(data.get("demand"), "demand", n)
    first_station = array(demand_rows[0], "demand[0]", m)
    h = len(array(first_station[0], "demand[0][0]"))
    demand = [[[0] * (h + 1) for _ in range(m + 1)]]
    for row in demand_rows:
        series = [[0, *array(values, "demand", h)] for values in array(row, "demand", m)]
        demand.append([[0] * (h + 1), *series])

    trucks = array(data.get("compartment_sizes"), "compartment_sizes")
    compartment_sizes = [[0, *array(row, "compartment_sizes")] for row in trucks]
    distances = [array(row, "distances", n + 1)
                 for row in array(data.get("distances"), "distances", n + 1)]
    holding_cost = data.get("holding_cost", [[0] * m for _ in range(n)])
    return Instance(
        n=n, m=m, comps=max(map(len, compartment_sizes)) - 1, k=len(trucks), h=h,
        coordinates=None,
        compartment_sizes=[[], *compartment_sizes],
        initial_inventory=station_matrix(initial, "initial_inventory"),
        demand=demand,
        tank_capacity=station_matrix(data.get("tank_capacity"), "tank_capacity"),
        holding_cost=station_matrix(holding_cost, "holding_cost"),
        safety_stock=station_matrix(data.get("safety_stock"), "safety_stock"),
        max_trips=data.get("max_trips"),
        distances=distances,
        station_order=list(range(1, n + 1)),
    )


def _validate_instance(instance: Instance) -> None:
    """Vérifie les données et le respect des limites au stock initial."""
    def nonnegative(value, label):
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            raise ValueError(f"{label} doit être un nombre fini positif ou nul")

    limits = instance.max_trips
    if isinstance(limits, list) and len(limits) != instance.k:
        raise ValueError("max_trips doit donner une limite pour chaque camion")
    for k in range(1, instance.k + 1):
        limit = instance.trip_limit(k)
        if type(limit) is not int or limit < 1:
            raise ValueError(f"max_trips du camion {k} doit être un entier strictement positif")
        for l in instance.compartments(k):
            capacity = instance.compartment_sizes[k][l]
            nonnegative(capacity, f"Capacité du camion {k}, compartiment {l}")
            if capacity == 0:
                raise ValueError(f"Capacité nulle du camion {k}, compartiment {l}")

    for i in range(1, instance.n + 1):
        for p in range(1, instance.m + 1):
            label = f"station {i}, produit {p}"
            initial = instance.initial_inventory[i][p]
            safety = instance.safety_stock[i][p]
            capacity = instance.tank_capacity[i][p]
            nonnegative(initial, f"Stock initial, {label}")
            nonnegative(safety, f"Stock de sécurité, {label}")
            nonnegative(capacity, f"Capacité de cuve, {label}")
            if capacity == 0 or not safety <= initial <= capacity:
                raise ValueError(f"Stock initial ou capacité de cuve hors limites, {label}")
            nonnegative(instance.holding_cost[i][p], f"Coût de stockage, {label}")
            for t in range(1, instance.h + 1):
                nonnegative(instance.demand[i][p][t], f"Demande, {label}, période {t}")

    for i, row in enumerate(instance.distances):
        for j, distance in enumerate(row):
            nonnegative(distance, f"Distance {i} → {j}")
        if row[i] != 0:
            raise ValueError(f"La distance du lieu {i} à lui-même doit valoir zéro")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Inspecter une instance de réapprovisionnement"
    )

    parser.add_argument("instance")
    parser.add_argument(
        "--option",
        type=int,
        default=0,
        choices=range(5),
    )
    parser.add_argument(
        "--trips",
        type=int,
        help="Remplace le nombre maximal de tournées par camion et par période.",
    )

    args = parser.parse_args()

    data = load_instance(
        args.instance,
        args.option,
        max_trips=args.trips,
    )

    print(
        f"stations={data.n}, produits={data.m}, "
        f"compartiments={data.comps}, vehicules={data.k}, "
        f"periodes={data.h}"
    )
    print(f"ordre des stations: {data.station_order}")
    if data.coordinates is not None:
        print(f"coordonnées du dépôt : {data.coordinates[0]}")
    print(f"tournées maximales par camion et période: {data.max_trips}")
