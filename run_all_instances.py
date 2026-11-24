"""Résout en série les instances MCD et enregistre un bilan CSV par instance."""

import argparse
import csv
from pathlib import Path
from time import perf_counter

import gurobipy as gp
from gurobipy import GRB

from instance_reader import load_instance
from model import build_model


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_INSTANCE_DIR = PROJECT_ROOT / "instances"
DEFAULT_OUTPUT = PROJECT_ROOT / "results" / "all_instances_summary.csv"

FIELDS = [
    "instance", "stations", "products", "compartments", "trucks", "periods",
    "variables", "constraints", "status", "objective", "best_bound", "gap",
    "build_seconds", "solve_seconds", "active_trips", "delivered_total", "error",
]


def status_name(status):
    """Convertit les statuts Gurobi usuels en libellés lisibles."""
    names = {
        GRB.OPTIMAL: "OPTIMAL",
        GRB.INFEASIBLE: "INFEASIBLE",
        GRB.INF_OR_UNBD: "INF_OR_UNBD",
        GRB.UNBOUNDED: "UNBOUNDED",
        GRB.TIME_LIMIT: "TIME_LIMIT",
        GRB.INTERRUPTED: "INTERRUPTED",
        GRB.NUMERIC: "NUMERIC",
        GRB.SUBOPTIMAL: "SUBOPTIMAL",
    }
    return names.get(status, f"STATUS_{status}")


def solve_one(path, time_limit):
    """Résout une instance et retourne une ligne de résultats, même en cas d'erreur."""
    row = {field: "" for field in FIELDS}
    row["instance"] = path.name
    model = None
    build_start = perf_counter()
    try:
        instance = load_instance(path, option=0, max_trips=1)
        row.update(
            stations=instance.n,
            products=instance.m,
            compartments=instance.comps,
            trucks=instance.k,
            periods=instance.h,
        )
        model, variables = build_model(instance, time_limit=time_limit)
        row["build_seconds"] = round(perf_counter() - build_start, 3)
        model.Params.OutputFlag = 0
        model.update()
        row["variables"] = model.NumVars
        row["constraints"] = model.NumConstrs
        model.optimize()
        row["status"] = status_name(model.Status)
        row["solve_seconds"] = round(model.Runtime, 3)
        if model.SolCount:
            row["objective"] = round(model.ObjVal, 6)
            row["best_bound"] = round(model.ObjBound, 6)
            row["gap"] = round(model.MIPGap, 8)
            row["active_trips"] = sum(
                variable.X > 0.5 for variable in variables["a"].values()
            )
            row["delivered_total"] = round(
                sum(variable.X for variable in variables["q"].values()), 6
            )
        else:
            row["best_bound"] = round(model.ObjBound, 6)
    except gp.GurobiError as exc:
        row["status"] = f"GUROBI_ERROR_{exc.errno}"
        row["error"] = str(exc).replace("\n", " ")
    except Exception as exc:  # Keep the batch running and record the failing case.
        row["status"] = f"ERROR_{type(exc).__name__}"
        row["error"] = str(exc).replace("\n", " ")
        if not row["build_seconds"]:
            row["build_seconds"] = round(perf_counter() - build_start, 3)
    finally:
        if model is not None:
            model.dispose()
    return row


def main():
    parser = argparse.ArgumentParser(
        description="Résoudre toutes les instances .dat du dossier MCD."
    )
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--time-limit", type=int, default=300,
                        help="Limite en secondes par instance (défaut : 300).")
    parser.add_argument("--resume", action="store_true",
                        help="Reprend le CSV existant en sautant les instances déjà listées.")
    args = parser.parse_args()

    files = sorted(args.instances.glob("*.dat"))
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
            completed = {row["instance"] for row in csv.DictReader(stream)}

    mode = "a" if args.resume and args.output.exists() else "w"
    with args.output.open(mode, newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        if mode == "w":
            writer.writeheader()
            stream.flush()
        pending = [path for path in files if path.name not in completed]
        print(f"Instances trouvées : {len(files)} ; à traiter : {len(pending)}")
        for index, path in enumerate(pending, start=1):
            row = solve_one(path, args.time_limit)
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
