import argparse
from collections import defaultdict
from pathlib import Path

from generate_instances import load_case
from instance_reader import load_instance
from model import build_model
from model_p2 import build_model as build_model_p2


INSTANCE_PATH = "instances/mcd-10-1-3-5-1-1.dat"
MAX_TRIPS = 1
TIME_LIMIT = 300


def print_header(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def print_model_status(model) -> None:
    print_header("RÉSULTAT DU SOLVEUR")

    print(f"Statut : {model.Status}")
    print(f"Temps de résolution : {model.Runtime:.2f} secondes")

    if model.SolCount == 0:
        print("Aucune solution n'a été trouvée.")
        return

    print(f"Valeur de la fonction objectif : {model.ObjVal:.2f}")
    print(f"Meilleure borne : {model.ObjBound:.2f}")
    print(f"Écart relatif : {model.MIPGap * 100:.4f} %")


def print_inventory(instance, variables) -> None:
    print_header("STOCKS EN FIN DE PÉRIODE")

    for i in range(1, instance.n + 1):
        for p in range(1, instance.m + 1):
            print(f"\nStation {i}, produit {p}")

            for t in range(1, instance.h + 1):
                stock = variables["I"][i, p, t].X
                print(f"  Période {t} : {stock:.2f}")


def print_deliveries(variables) -> None:
    print_header("LIVRAISONS")

    totals = defaultdict(float)
    for (i, p, _k, _l, _r, t), variable in variables["q"].items():
        totals[i, p, t] += variable.X
    deliveries = [(key, volume) for key, volume in totals.items() if volume > 1e-6]
    for (i, p, t), volume in sorted(deliveries):
        print(f"Station {i}, produit {p}, période {t} : {volume:.2f}")
    if not deliveries:
        print("Aucune livraison n'a été effectuée.")


def print_routes(instance, variables) -> None:
    print_header("ROUTES UTILISÉES")

    found = False

    for k in range(1, instance.k + 1):
        for r in instance.trips_for(k):
            for t in range(1, instance.h + 1):
                if variables["a"][k, r, t].X <= 0.5:
                    continue

                route = [0]
                current = 0
                for _ in range(instance.n + 1):
                    next_stops = [
                        j for j in range(instance.n + 1)
                        if j != current
                        and variables["x"][current, j, k, r, t].X > 0.5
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
                print(
                    f"\nCamion {k}, tournée {r}, période {t} : "
                    + " -> ".join(map(str, route))
                )

    if not found:
        print("Aucune tournée n'a été utilisée.")


def print_compartment_loads(variables) -> None:
    print_header("CHARGEMENTS DES COMPARTIMENTS")

    found = False

    for (i, p, k, l, r, t), variable in variables["q"].items():
        if variable.X > 1e-6:
            found = True
            print(
                f"Camion {k}, tournée {r}, période {t} : "
                f"station {i}, produit {p}, compartiment {l} : "
                f"{variable.X:.2f}"
            )

    if not found:
        print("Aucun compartiment n'a été chargé.")


def print_schedule(instance, variables, schedule):
    print_header("HORAIRES EN MINUTES DEPUIS L'OUVERTURE DU DÉPÔT")
    for (k, r, t), active in variables["a"].items():
        if active.X < 0.5:
            continue
        key = (k, r, t)
        bay = next(b for b in range(1, schedule.bays + 1)
                   if variables["beta"][(b,) + key].X > 0.5)
        volume = variables["q"].sum('*', '*', k, '*', r, t).getValue()
        start = variables["sigma"][key].X
        end = start + schedule.setup + volume / schedule.rate
        print(f"Jour {t}, camion {k}, tournée {r}, quai {bay} : "
              f"chargement {start:.2f}–{end:.2f} ({volume:.1f} L), "
              f"départ {variables['delta'][key].X:.2f}, retour {variables['omega'][key].X:.2f}")
        visits = sorted((variables["h"][(i,) + key].X, i) for i in range(1, instance.n + 1)
                        if variables["y"][(i,) + key].X > 0.5)
        for time, i in visits:
            print(f"  Station {i} : service {time:.2f}–{time + schedule.service[i]:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Résoudre une instance de ravitaillement.")
    parser.add_argument("instance", nargs="?", type=Path, default=Path(INSTANCE_PATH))
    parser.add_argument("--mode", choices=("p1", "p2", "benchmark"), default="p1")
    parser.add_argument("--trips", type=int, help="Remplace la limite de tournées du fichier.")
    parser.add_argument("--time-limit", type=int, default=TIME_LIMIT)
    args = parser.parse_args()
    if args.time_limit < 1 or (args.trips is not None and args.trips < 1):
        parser.error("Les limites de durée et de tournées doivent être positives.")
    if args.mode == "benchmark" and args.trips not in (1, None):
        parser.error("Le benchmark impose une seule tournée par camion et par période.")
    schedule = None
    if args.mode != "benchmark" and args.instance.with_suffix(".json").is_file():
        instance, schedule = load_case(args.instance, with_schedule=args.mode == "p2")
    elif args.mode == "p2":
        parser.error("Le mode p2 attend le .json horaire associé au fichier .dat.")
    else:
        instance = load_instance(args.instance, max_trips=MAX_TRIPS)
    if args.trips is not None:
        instance.max_trips = args.trips

    if args.mode == "p2":
        model, variables = build_model_p2(instance, schedule, time_limit=args.time_limit)
    else:
        model, variables = build_model(
            instance, time_limit=args.time_limit, benchmark=args.mode == "benchmark",
        )

    with model:
        model.optimize()
        print_model_status(model)
        if model.SolCount == 0:
            return
        print_deliveries(variables)
        print_inventory(instance, variables)
        print_routes(instance, variables)
        print_compartment_loads(variables)
        if args.mode == "p2":
            print_schedule(instance, variables, schedule)


if __name__ == "__main__":
    main()
