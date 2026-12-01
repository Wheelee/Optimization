"""Résout le même MILP avec Gurobi ou HiGHS et normalise les résultats."""

from dataclasses import dataclass
from math import isfinite
from time import perf_counter
from typing import Optional, Sequence

from gurobipy import GRB


@dataclass
class Solution:
    status: str
    seconds: float
    values: Optional[Sequence[float]]
    objective: Optional[float]
    best_bound: Optional[float]
    gap: Optional[float]


def _finite(value):
    if value is not None and isfinite(value) and abs(value) < GRB.INFINITY:
        return float(value)
    return None


def solve_model(model, solver="gurobi", *, verbose=False):
    """Renvoie les valeurs dans l'ordre des indices des variables du modèle."""
    if solver == "highs":
        return _solve_highs(model, verbose)
    if solver != "gurobi":
        raise ValueError(f"Solveur inconnu : {solver}")

    model.Params.OutputFlag = int(verbose)
    model.optimize()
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
    return Solution(
        status=names.get(model.Status, f"STATUS_{model.Status}"),
        seconds=model.Runtime,
        values=model.getAttr("X") if model.SolCount else None,
        objective=model.ObjVal if model.SolCount else None,
        best_bound=_finite(model.ObjBound),
        gap=_finite(model.MIPGap) if model.SolCount else None,
    )


def _solve_highs(model, verbose):
    """Transmet la matrice linéaire et les domaines à scipy.optimize.milp."""
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    model.update()
    sense = np.array(model.getAttr("Sense"))
    rhs = np.array(model.getAttr("RHS"))
    constraints = LinearConstraint(
        model.getA().tocsc(),
        np.where(sense == GRB.LESS_EQUAL, -np.inf, rhs),
        np.where(sense == GRB.GREATER_EQUAL, np.inf, rhs),
    )
    lower = np.array(model.getAttr("LB"))
    upper = np.array(model.getAttr("UB"))
    bounds = Bounds(np.where(lower <= -GRB.INFINITY, -np.inf, lower),
                    np.where(upper >= GRB.INFINITY, np.inf, upper))
    integrality = np.isin(model.getAttr("VType"), (GRB.BINARY, GRB.INTEGER))
    start = perf_counter()
    result = milp(
        model.getAttr("Obj"), integrality=integrality, bounds=bounds,
        constraints=constraints,
        options={"time_limit": model.Params.TimeLimit,
                 "mip_rel_gap": model.Params.MIPGap, "disp": verbose},
    )
    seconds = perf_counter() - start
    names = {0: "OPTIMAL", 1: "TIME_LIMIT", 2: "INFEASIBLE",
             3: "UNBOUNDED", 4: "SOLVER_ERROR"}
    return Solution(
        status=names[result.status],
        seconds=seconds,
        values=result.x,
        objective=_finite(result.fun),
        best_bound=_finite(getattr(result, "mip_dual_bound", None)),
        gap=_finite(getattr(result, "mip_gap", None)),
    )
