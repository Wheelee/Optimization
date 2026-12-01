"""Génère une instance faisable du problème 1 général au format JSON."""

import argparse
import json
from math import hypot
from pathlib import Path
from random import Random


def generate_instance(stations, products, trucks, periods, seed):
    """Construit les données à partir d'une affectation de secours faisable.

    Dans cette affectation, chaque station reçoit sa demande à chaque période
    avec une tournée dédiée. Le MILP reste libre de trouver un meilleur plan.
    """
    if min(stations, products, trucks, periods) < 1:
        raise ValueError("Stations, produits, camions et périodes doivent être positifs")

    rng = Random(seed)
    coordinates = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(stations + 1)]
    compartments = [
        [rng.randint(3000, 12000) for _ in range(products + k % 2)]
        for k in range(trucks)
    ]
    stations_by_truck = [0] * trucks
    safety, initial, capacity, demand = [], [], [], []
    for i in range(stations):
        truck = i % trucks
        stations_by_truck[truck] += 1
        storage_minimum = [rng.randint(100, 1000) for _ in range(products)]
        stock = [minimum + rng.randint(0, 1000) for minimum in storage_minimum]
        consumption = [
            [rng.randint(500, compartment) for _ in range(periods)]
            for compartment in compartments[truck][:products]
        ]
        safety.append(storage_minimum)
        initial.append(stock)
        demand.append(consumption)
        capacity.append([start + max(series) + rng.randint(0, 2000)
                         for start, series in zip(stock, consumption)])

    return {
        "distances": [[round(hypot(x - u, y - v), 3) for u, v in coordinates]
                      for x, y in coordinates],
        "compartment_sizes": compartments,
        "max_trips": [max(1, count) for count in stations_by_truck],
        "initial_inventory": initial,
        "safety_stock": safety,
        "tank_capacity": capacity,
        "demand": demand,
    }


def main():
    parser = argparse.ArgumentParser(description="Générer une instance générale faisable")
    parser.add_argument("output", type=Path, help="Nouveau fichier JSON")
    parser.add_argument("--stations", type=int, default=3)
    parser.add_argument("--products", type=int, default=2)
    parser.add_argument("--trucks", type=int, default=2)
    parser.add_argument("--periods", type=int, default=2)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".json":
        parser.error("Le fichier de sortie doit avoir l'extension .json")
    try:
        data = generate_instance(args.stations, args.products, args.trucks, args.periods, args.seed)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Erreur : {exc}\n")
    print(f"Instance générée dans {args.output}")


if __name__ == "__main__":
    main()
