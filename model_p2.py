"""Problème 2 : réapprovisionnement, horaires et quais de chargement."""

from dataclasses import dataclass
from itertools import combinations
from math import isfinite

from gurobipy import GRB

from model import build_inventory_routing


@dataclass
class Schedule:
    bays: int
    day: float
    setup: float
    rate: float
    travel: list
    service: list
    opening: list
    closing: list

    def validate(self, n):
        if not isinstance(self.bays, int) or self.bays < 1:
            raise ValueError("Il faut au moins un quai.")
        if not all(map(isfinite, (self.day, self.setup, self.rate))) or (
                self.day <= 0 or self.setup < 0 or self.rate <= 0):
            raise ValueError("Durée de journée, préparation ou débit incorrect.")
        if len(self.travel) != n + 1 or any(len(row) != n + 1 for row in self.travel):
            raise ValueError("La matrice des temps doit inclure le dépôt et chaque station.")
        if any(not isfinite(v) or v < 0 for row in self.travel for v in row):
            raise ValueError("Temps de trajet incorrect.")
        if any(len(values) != n + 1 for values in (self.service, self.opening, self.closing)):
            raise ValueError("Les horaires doivent utiliser les indices 0 à n.")
        for i in range(1, n + 1):
            if not (isfinite(self.service[i]) and self.service[i] > 0
                    and 0 <= self.opening[i] <= self.closing[i] <= self.day):
                raise ValueError(f"Service ou fenêtre incorrecte à la station {i}.")


def build_model(instance, data, time_limit: int = 300):
    """Construit le Problème 2. La propagation des horaires élimine les sous-tours."""
    data.validate(instance.n)
    model, variables = build_inventory_routing(instance, time_limit)

    a, y, x, q = (variables[name] for name in ("a", "y", "x", "q"))
    stations = range(1, instance.n + 1)
    bays = range(1, data.bays + 1)
    D = data.day
    sigma, delta, omega = [model.addVars(a.keys(), ub=D, name=name)
                           for name in ("sigma", "delta", "omega")]
    h = model.addVars(y.keys(), ub=D, name="h")
    beta = model.addVars(bays, a.keys(), vtype=GRB.BINARY, name="beta")
    theta = {}
    duration = {}
    for key in a:
        k, r, t = key
        duration[key] = data.setup * a[key] + q.sum('*', '*', k, '*', r, t) / data.rate
        model.addConstr(beta.sum('*', k, r, t) == a[key], name=f"bay{key}")
        model.addConstr(delta[key] >= sigma[key] + duration[key], name=f"loaded{key}")
        for clock in (sigma, delta, omega):
            model.addConstr(clock[key] <= D * a[key])
        if r > 1:
            model.addConstr(a[key] <= a[k, r - 1, t])
            model.addConstr(sigma[key] >= omega[k, r - 1, t] - D * (1 - a[key]))
        for i in stations:
            visit = y[i, k, r, t]
            start = h[i, k, r, t]
            latest = data.closing[i] - data.service[i]
            model.addConstr(start >= data.opening[i] * visit)
            model.addConstr(start <= latest * visit)
            outward = data.travel[0][i]
            model.addConstr(start >= delta[key] + outward
                            - (D + outward) * (1 - x[0, i, k, r, t]))
            # Même une fenêtre trop courte doit permettre une visite inactive (h=0).
            upper = max(0, latest)
            back = data.service[i] + data.travel[i][0]
            model.addConstr(omega[key] >= start + back
                            - (upper + back) * (1 - x[i, 0, k, r, t]))
            for j in stations:
                if i != j:
                    elapsed = data.service[i] + data.travel[i][j]
                    model.addConstr(h[j, k, r, t] >= start + elapsed
                                    - (upper + elapsed) * (1 - x[i, j, k, r, t]))

    for k, other in combinations(range(1, instance.k + 1), 2):
        for r in range(1, instance.max_trips + 1):
            for s in range(1, instance.max_trips + 1):
                for t in range(1, instance.h + 1):
                    first, second = (k, r, t), (other, s, t)
                    order = model.addVar(vtype=GRB.BINARY, name=f"theta[{k},{r},{other},{s},{t}]")
                    theta[k, r, other, s, t] = order
                    for b in bays:
                        off = 2 - beta[(b,) + first] - beta[(b,) + second]
                        model.addConstr(sigma[second] >= sigma[first] + duration[first]
                                        - D * (off + 1 - order))
                        model.addConstr(sigma[first] >= sigma[second] + duration[second]
                                        - D * (off + order))
    variables.update(sigma=sigma, delta=delta, omega=omega, h=h, beta=beta, theta=theta)
    return model, variables
