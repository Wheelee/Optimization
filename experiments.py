"""Mesure les performances de Gurobi sur le benchmark et sur des cas appariés."""

import argparse
import csv
from dataclasses import replace
from datetime import datetime
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter

from gurobipy import GRB, gurobi

from generate_instances import generate_case, load_case
from instance_reader import load_instance
from model import build_model as build_p1
from model_p2 import build_model as build_p2


STATUS_NAMES = {
    GRB.OPTIMAL: "OPTIMAL",
    GRB.INFEASIBLE: "INFEASIBLE",
    GRB.INF_OR_UNBD: "INF_OR_UNBD",
    GRB.UNBOUNDED: "UNBOUNDED",
    GRB.TIME_LIMIT: "TIME_LIMIT",
    GRB.INTERRUPTED: "INTERRUPTED",
    GRB.NUMERIC: "NUMERIC",
    GRB.SUBOPTIMAL: "SUBOPTIMAL",
}


def cases(directory):
    root = Path(__file__).resolve().parent
    for path in sorted((root / "instances").glob("mcd-10-1-3-5-1-*.dat")):
        yield path.name, "MCD", load_instance(path), None
    for n in (2, 4, 6):
        for seed in (11, 22):
            path = directory / f"n{n}-s{seed}.dat"
            generate_case(path, stations=n, seed=seed)
            instance, schedule = load_case(path)
            yield path.name, "P1", instance, None
            yield path.name, "P2-1Q", instance, schedule
            yield path.name, "P2-2Q", instance, replace(schedule, bays=2)


def solve(name, variant, instance, schedule, limit):
    start = perf_counter()
    if schedule is None:
        model, _ = build_p1(instance, limit, benchmark=variant == "MCD")
    else:
        model, _ = build_p2(instance, schedule, limit)
    with model:
        model.Params.OutputFlag = 0
        model.Params.Threads = 1
        model.Params.Seed = 1
        model.update()
        build_seconds = perf_counter() - start
        model.optimize()
        incumbent = model.SolCount > 0
        return dict(
            instance=name, variant=variant, stations=instance.n,
            periods=instance.h, variables=model.NumVars, constraints=model.NumConstrs,
            limit_s=limit, build_s=round(build_seconds, 4), solve_s=round(model.Runtime, 4),
            status=STATUS_NAMES.get(model.Status, f"STATUS_{model.Status}"),
            objective=round(model.ObjVal, 5) if incumbent else "",
            bound=round(model.ObjBound, 5) if isfinite(model.ObjBound) else "",
            gap=round(model.MIPGap, 7) if incumbent else "",
            nodes=int(model.NodeCount), gurobi_version=".".join(map(str, gurobi.version())),
            threads=model.Params.Threads, solver_seed=model.Params.Seed,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--time-limit", type=int, default=5)
    parser.add_argument("--output", type=Path, help="Nouveau CSV de sortie. Par défaut, crée un fichier daté dans results/.")
    args = parser.parse_args()
    if args.time_limit < 1:
        parser.error("La limite doit être positive.")
    if args.output is None:
        directory = Path("results")
        directory.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stream = NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=directory,
            prefix=f"performance_gurobi_{stamp}_", suffix=".csv", delete=False,
        )
    else:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        try:
            stream = args.output.open("x", encoding="utf-8", newline="")
        except FileExistsError:
            parser.error(f"Le fichier {args.output} existe déjà. Indiquer un nouveau fichier.")

    with stream, TemporaryDirectory() as temp:
        writer = None
        for case in cases(Path(temp)):
            row = solve(*case, args.time_limit)
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            stream.flush()
            print(row["instance"], row["variant"], row["status"], row["objective"], flush=True)
    print(f"Résultats enregistrés dans {stream.name}")


if __name__ == "__main__":
    main()
