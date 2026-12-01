"""Construit et vérifie rapidement des plans faisables pour le benchmark MCD."""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import csv
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from itertools import accumulate, pairwise, permutations
from math import atan2, tau
from pathlib import Path
from time import perf_counter

from instance_reader import load_instance


PROJECT_ROOT = Path(__file__).resolve().parent
FIELDS = (
    "instance", "stations", "products", "periods", "status", "objective",
    "distance", "holding_cost", "active_trips", "delivered_total", "seconds", "error",
)


@dataclass(frozen=True)
class Route:
    stations: tuple[int, ...]
    loads: tuple[tuple[int, int], ...]


def compartment_capacity(instance):
    """Renvoie la capacité commune des compartiments dans une instance MCD."""
    capacities = {
        value for row in instance.compartment_sizes[1:] for value in row[1:]
    }
    if len(capacities) != 1 or instance.coordinates is None:
        raise ValueError("La méthode attend une instance MCD à compartiments de capacité égale")
    return capacities.pop()


def schedule_loads(instance, capacity):
    """Place les compartiments par période en respectant les fenêtres des cuves."""
    horizon = instance.h
    due = [[] for _ in range(horizon + 1)]
    for i in range(1, instance.n + 1):
        for p in range(1, instance.m + 1):
            initial = instance.initial_inventory[i][p]
            tank = instance.tank_capacity[i][p]
            consumed = list(accumulate(instance.demand[i][p][1:horizon + 1], initial=0))
            needed = max(0, -((initial - consumed[-1]) // capacity))
            for lot in range(1, needed + 1):
                # Date d'ouverture de la place en cuve, puis date limite contre la rupture.
                release = bisect_left(consumed, initial + lot * capacity - tank, hi=horizon) + 1
                deadline = bisect_right(consumed, initial + (lot - 1) * capacity, lo=1)
                if release > deadline:
                    raise ValueError(f"Aucune période admissible pour la station {i}, produit {p}")
                due[deadline].append((-release, i, p))

    available = []
    periods = [[] for _ in range(horizon)]
    slots = instance.k * instance.comps
    for t in range(horizon, 0, -1):
        for job in due[t]:
            heappush(available, job)
        for _ in range(min(slots, len(available))):
            release, i, p = heappop(available)
            if -release > t:
                raise ValueError(f"Les fenêtres de livraison saturent la flotte en période {t}")
            periods[t - 1].append((i, p))
    if available:
        raise ValueError("Les livraisons à réaliser dépassent la capacité de la flotte")
    return periods


def route_distance(distances, stations):
    return sum(distances[i][j] for i, j in pairwise((0, *stations, 0)))


def build_plan(instance, capacity):
    """Regroupe les livraisons voisines puis minimise l'ordre de chaque tournée."""
    period_loads = schedule_loads(instance, capacity)
    depot_x, depot_y = instance.coordinates[0]
    angles = [atan2(y - depot_y, x - depot_x) for x, y in instance.coordinates]

    @lru_cache(maxsize=None)
    def best_tour(stations):
        return min((route_distance(instance.distances, order), order)
                   for order in permutations(stations))

    def group_routes(loads):
        routes, distance = [], 0
        for start in range(0, len(loads), instance.comps):
            assigned = tuple(loads[start:start + instance.comps])
            cost, order = best_tour(tuple(sorted({station for station, _ in assigned})))
            routes.append(Route(order, assigned))
            distance += cost
        return distance, routes

    plan = []
    for loads in period_loads:
        if not loads:
            plan.append([])
            continue
        ordered = sorted(loads, key=lambda pair: (angles[pair[0]], *pair))
        first = max(range(len(ordered)), key=lambda index: (
            angles[ordered[index][0]] - angles[ordered[index - 1][0]]) % tau)
        starts = ((first + offset) % len(ordered)
                  for offset in range(min(instance.comps, len(ordered))))
        _, routes = min(
            (group_routes(ordered[start:] + ordered[:start]) for start in starts),
            key=lambda candidate: candidate[0],
        )
        plan.append(routes)
    return plan


def validate_plan(instance, plan, capacity):
    """Recalcule les stocks, les charges et les coûts à partir des itinéraires."""
    if len(plan) != instance.h:
        raise ValueError("Le nombre de périodes du plan diffère de l'horizon")
    stocks = [row.copy() for row in instance.initial_inventory]
    distance = holding = trips = delivered = 0
    for t, routes in enumerate(plan, start=1):
        if len(routes) > instance.k:
            raise ValueError(f"Le nombre de camions est dépassé en période {t}")
        trips += len(routes)
        quantities = Counter()
        for route in routes:
            if not 1 <= len(route.loads) <= instance.comps:
                raise ValueError(f"Nombre de compartiments invalide en période {t}")
            visits = set(route.stations)
            if len(visits) != len(route.stations) or visits != {i for i, _ in route.loads}:
                raise ValueError(f"Visites incohérentes en période {t}")
            for i, p in route.loads:
                if not 1 <= i <= instance.n or not 1 <= p <= instance.m:
                    raise ValueError(f"Station ou produit inconnu en période {t}")
                quantities[i, p] += capacity
                delivered += capacity
            distance += route_distance(instance.distances, route.stations)
        for i in range(1, instance.n + 1):
            for p in range(1, instance.m + 1):
                filled = stocks[i][p] + quantities[i, p]
                stocks[i][p] = filled - instance.demand[i][p][t]
                if filled > instance.tank_capacity[i][p] or stocks[i][p] < instance.safety_stock[i][p]:
                    raise ValueError(f"Stock hors limites en station {i}, produit {p}, période {t}")
                holding += instance.holding_cost[i][p] * stocks[i][p]
    return dict(objective=round(distance + holding, 6), distance=distance,
                holding_cost=round(holding, 6), active_trips=trips, delivered_total=delivered)


def print_plan(plan, capacity):
    for t, routes in enumerate(plan, start=1):
        print(f"Période {t}")
        for truck, route in enumerate(routes, start=1):
            path = " -> ".join(map(str, (0, *route.stations, 0)))
            print(f"  Camion {truck}  {path}")
            for compartment, (station, product) in enumerate(route.loads, start=1):
                print(f"    Compartiment {compartment}  station {station}, produit {product}, quantité {capacity}")


def main():
    parser = argparse.ArgumentParser(description="Construire des plans faisables sur les instances MCD")
    parser.add_argument("--pattern", default="*.dat", help="Filtre sur le nom des instances")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "results" / "benchmark_heuristique.csv")
    parser.add_argument("--show-plan", action="store_true", help="Affiche les tournées et les livraisons")
    args = parser.parse_args()
    files = sorted((PROJECT_ROOT / "instances").glob(args.pattern))
    if not files:
        parser.error("Aucune instance ne correspond au motif")

    counts = Counter()
    start = perf_counter()
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            for path in files:
                begin = perf_counter()
                row = {"instance": path.name}
                try:
                    instance = load_instance(path)
                    row.update(stations=instance.n, products=instance.m, periods=instance.h)
                    capacity = compartment_capacity(instance)
                    plan = build_plan(instance, capacity)
                    row.update(validate_plan(instance, plan, capacity), status="FEASIBLE")
                except (OSError, ValueError) as exc:
                    row.update(status="ERROR", error=str(exc))
                row["seconds"] = round(perf_counter() - begin, 6)
                writer.writerow(row)
                counts[row["status"]] += 1
                if args.show_plan and row["status"] == "FEASIBLE":
                    print(path.name)
                    print_plan(plan, capacity)
    except OSError as exc:
        parser.exit(1, f"Erreur : {exc}\n")
    print(f"{counts['FEASIBLE']}/{len(files)} plans faisables vérifiés en {perf_counter() - start:.2f} s")
    print(f"Bilan enregistré dans {args.output}")
    if counts["ERROR"]:
        parser.exit(1, f"{counts['ERROR']} instance(s) sans résultat, voir la colonne error\n")


if __name__ == "__main__":
    main()
