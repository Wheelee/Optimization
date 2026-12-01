"""Résout en série les instances MCD et enregistre un bilan CSV par instance."""

import argparse
import csv
from pathlib import Path
from time import perf_counter

import gurobipy as gp

from instance_reader import load_instance
from model import build_model
from solver import solve_model


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_INSTANCE_DIR = PROJECT_ROOT / "instances"
DEFAULT_OUTPUT = PROJECT_ROOT / "results" / "benchmark_summary.csv"

FIELDS = [
    "instance", "solver", "time_limit", "stations", "products", "compartments", "trucks", "periods",
    "variables", "constraints", "status", "objective", "distance", "holding_cost", "best_bound", "gap",
    "build_seconds", "solve_seconds", "active_trips", "delivered_total", "error",
]


def solve_one(path, time_limit, solver="gurobi"):
    """Résout une instance et retourne une ligne de résultats, même en cas d'erreur."""
    row = {field: "" for field in FIELDS}
    row.update(instance=path.name, time_limit=time_limit, solver=solver)
    build_start = perf_counter()
    try:
        instance = load_instance(path)
        row.update(
            stations=instance.n,
            products=instance.m,
            compartments=instance.comps,
            trucks=instance.k,
            periods=instance.h,
        )
        model, variables = build_model(instance, time_limit, benchmark=True)
        with model:
            model.update()
            row.update(
                build_seconds=round(perf_counter() - build_start, 3),
                variables=model.NumVars,
                constraints=model.NumConstrs,
            )
            solution = solve_model(model, solver)
            row.update(status=solution.status, solve_seconds=round(solution.seconds, 3))
            if solution.best_bound is not None:
                row["best_bound"] = round(solution.best_bound, 6)
            if solution.gap is not None:
                row["gap"] = round(solution.gap, 8)
            if solution.values is not None:
                values = solution.values
                distance = sum(instance.distances[i][j] * values[var.index]
                               for (i, j, _k, _r, _t), var in variables["x"].items())
                active_trips = sum(values[var.index] > 0.5 for var in variables["a"].values())
                delivered = sum(values[var.index] for var in variables["q"].values())
                row.update(
                    objective=round(solution.objective, 6),
                    distance=round(float(distance), 6),
                    holding_cost=round(float(solution.objective - distance), 6),
                    active_trips=int(active_trips),
                    delivered_total=round(float(delivered), 6),
                )
    except gp.GurobiError as exc:
        row["status"] = f"GUROBI_ERROR_{exc.errno}"
        row["error"] = str(exc).replace("\n", " ")
    except Exception as exc:  # Keep the batch running and record the failing case.
        row["status"] = f"ERROR_{type(exc).__name__}"
        row["error"] = str(exc).replace("\n", " ")
        if not row["build_seconds"]:
            row["build_seconds"] = round(perf_counter() - build_start, 3)
    return row


def main():
    parser = argparse.ArgumentParser(
        description="Résoudre toutes les instances .dat du dossier MCD."
    )
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--solver", choices=("gurobi", "highs"), default="gurobi")
    parser.add_argument("--pattern", action="append",
                        help="Motif de nom d'instance à inclure. Option répétable.")
    parser.add_argument("--time-limit", type=int, default=300,
                        help="Limite en secondes par instance (défaut : 300).")
    parser.add_argument("--resume", action="store_true",
                        help="Reprend le CSV existant en sautant les instances déjà listées.")
    args = parser.parse_args()

    patterns = args.pattern or ["*.dat"]
    files = sorted({path for pattern in patterns for path in args.instances.glob(pattern)
                    if path.is_file() and path.suffix == ".dat"})
    if not files:
        parser.error(f"Aucun fichier .dat trouvé dans {args.instances}")
    if args.time_limit <= 0:
        parser.error("--time-limit doit être strictement positif")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    completed = set()
    if args.output.exists():
        if not args.resume:
            parser.error(
                f"Le fichier {args.output} existe déjà ; utiliser --resume "
                "ou choisir un autre --output."
            )
        with args.output.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                parser.error("Le CSV ne correspond pas au format du benchmark actuel")
            completed = {(row["instance"], row["solver"], row["time_limit"]) for row in reader}

    mode = "a" if args.resume and args.output.exists() else "w"
    with args.output.open(mode, newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        if mode == "w":
            writer.writeheader()
            stream.flush()
        pending = [path for path in files if (path.name, args.solver, str(args.time_limit)) not in completed]
        print(f"Instances trouvées : {len(files)} ; à traiter : {len(pending)}")
        for index, path in enumerate(pending, start=1):
            row = solve_one(path, args.time_limit, args.solver)
            writer.writerow(row)
            stream.flush()
            objective = row["objective"] if row["objective"] != "" else "-"
            gap = row["gap"] if row["gap"] != "" else "-"
            print(
                f"[{index}/{len(pending)}] {path.name}: {row['status']} "
                f"obj={objective} gap={gap} "
                f"build={row['build_seconds']}s solve={row['solve_seconds']}s",
                flush=True,
            )

    print(f"Bilan enregistré dans : {args.output}")


if __name__ == "__main__":
    main()
