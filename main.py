import argparse
from collections import defaultdict
from pathlib import Path

import gurobipy as gp

from instance_reader import load_instance
from model import build_model
from solver import solve_model


INSTANCE_PATH = Path(__file__).resolve().parent / "instances/mcd-10-1-3-5-1-1.dat"


def print_header(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def print_model_status(solution) -> None:
    print_header("RÉSULTAT DU SOLVEUR")

    print(f"Statut : {solution.status}")
    print(f"Temps de résolution : {solution.seconds:.2f} secondes")

    if solution.values is None:
        print("Aucune solution n'a été trouvée.")
    if solution.objective is not None:
        print(f"Valeur de la fonction objectif : {solution.objective:.2f}")
    if solution.best_bound is not None:
        print(f"Meilleure borne : {solution.best_bound:.2f}")
    if solution.gap is not None:
        print(f"Écart relatif : {solution.gap * 100:.4f} %")


def print_inventory(instance, variables) -> None:
    print_header("STOCKS EN FIN DE PÉRIODE")

    for i in range(1, instance.n + 1):
        for p in range(1, instance.m + 1):
            print(f"\nStation {i}, produit {p}")

            for t in range(1, instance.h + 1):
                stock = variables["I"][i, p, t]
                print(f"  Période {t} : {stock:.2f}")


def print_deliveries(variables) -> None:
    print_header("LIVRAISONS")

    totals = defaultdict(float)
    for (i, p, _k, _l, _r, t), quantity in variables["q"].items():
        totals[i, p, t] += quantity
    deliveries = [(key, quantity) for key, quantity in totals.items() if quantity > 1e-6]
    for (i, p, t), quantity in sorted(deliveries):
        print(f"Station {i}, produit {p}, période {t} : {quantity:.2f}")
    if not deliveries:
        print("Aucune livraison n'a été effectuée.")


def print_visits(variables) -> None:
    print_header("VISITES DES STATIONS")

    found = False

    for (i, k, r, t), visit in variables["y"].items():
        if visit > 0.5:
            found = True
            print(f"Station {i}, camion {k}, tournée {r}, période {t}.")

    if not found:
        print("Aucune station n'a été visitée.")


def print_routes(instance, variables) -> None:
    print_header("ROUTES UTILISÉES")

    found = False

    for (k, r, t), active in variables["a"].items():
        if active <= 0.5:
            continue

        route = [0]
        current = 0
        for _ in range(instance.n + 1):
            next_stops = [
                j for j in range(instance.n + 1)
                if j != current and variables["x"][current, j, k, r, t] > 0.5
            ]
            if len(next_stops) != 1:
                route.append("parcours invalide")
                break
            current = next_stops[0]
            route.append(current)
            if current == 0:
                break
        else:
            route.append("parcours invalide")

        found = True
        print(f"\nCamion {k}, tournée {r}, période {t} : " + " -> ".join(map(str, route)))

    if not found:
        print("Aucune tournée n'a été utilisée.")


def print_compartment_assignments(variables) -> None:
    print_header("AFFECTATIONS AUX COMPARTIMENTS")

    found = False

    for (i, p, k, l, r, t), variable in variables["z"].items():
        if variable > 0.5:
            found = True
            print(
                f"Camion {k}, tournée {r}, période {t} : "
                f"compartiment {l} -> station {i}, produit {p}"
            )

    if not found:
        print("Aucun compartiment n'a été affecté.")


def print_compartment_loads(variables) -> None:
    print_header("CHARGEMENTS DES COMPARTIMENTS")

    found = False

    for (i, p, k, l, r, t), variable in variables["q"].items():
        if variable > 1e-6:
            found = True
            print(
                f"Camion {k}, tournée {r}, période {t} : "
                f"station {i}, produit {p}, compartiment {l} : "
                f"{variable:.2f}"
            )

    if not found:
        print("Aucun compartiment n'a été chargé.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Résoudre le problème 1 de réapprovisionnement")
    parser.add_argument("instance", type=Path, nargs="?", default=INSTANCE_PATH)
    parser.add_argument("--mode", choices=("general", "benchmark"), default="general")
    parser.add_argument("--solver", choices=("gurobi", "highs"), default="gurobi")
    parser.add_argument("--max-trips", type=int, help="Plafond commun qui remplace celui de l'instance")
    parser.add_argument("--time-limit", type=int, default=300, help="Limite de résolution en secondes")
    parser.add_argument("--verbose", action="store_true", help="Affiche le journal du solveur")
    args = parser.parse_args()
    if args.time_limit <= 0:
        parser.error("--time-limit doit être strictement positif")

    try:
        instance = load_instance(args.instance, max_trips=args.max_trips)
        model, variables = build_model(instance, args.time_limit, benchmark=args.mode == "benchmark")
        with model:
            solution = solve_model(model, args.solver, verbose=args.verbose)
            if solution.values is not None:
                values = {
                    name: {key: solution.values[var.index] for key, var in group.items()}
                    for name, group in variables.items() if name != "u"
                }
    except (OSError, ValueError, gp.GurobiError) as exc:
        parser.exit(1, f"Erreur : {exc}\n")

    print_model_status(solution)
    if solution.values is not None:
        if args.mode == "benchmark":
            distance = sum(instance.distances[i][j] * value
                           for (i, j, _k, _r, _t), value in values["x"].items())
            print(f"Distance totale : {distance:.2f}")
            print(f"Coût de stockage : {solution.objective - distance:.2f}")
        print_deliveries(values)
        print_visits(values)
        print_inventory(instance, values)
        print_routes(instance, values)
        print_compartment_assignments(values)
        print_compartment_loads(values)


if __name__ == "__main__":
    main()
