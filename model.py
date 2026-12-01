"""MILP du problème 1 : réapprovisionnement multi-période et tournées."""

import gurobipy as gp
from gurobipy import GRB


def build_model(instance, time_limit: int = 300, *, benchmark: bool = False):
    """Construit le MILP en reprenant les variables du modèle LaTeX.

    Le mode benchmark applique la variante à compartiments pleins et cuves
    fractionnables. Retourne le modèle et les variables indexées comme suit :
    I[i,p,t], a[k,r,t], y[i,k,r,t], x[i,j,k,r,t], z[i,p,k,l,r,t],
    q[i,p,k,l,r,t] et u[i,k,r,t].
    """
    n, m, k_count, horizon = instance.n, instance.m, instance.k, instance.h
    stations = range(1, n + 1)
    products = range(1, m + 1)
    vehicles = range(1, k_count + 1)
    periods = range(1, horizon + 1)
    locations = range(n + 1)
    trips = {k: range(1, instance.trip_limit(k) + 1) for k in vehicles}
    compartments = {k: instance.compartments(k) for k in vehicles}
    if benchmark and (
        any(len(trips[k]) != 1 for k in vehicles)
        or any(instance.safety_stock[i][p] != 0 for i in stations for p in products)
    ):
        raise ValueError("Le benchmark exige une tournée par camion et un stock de sécurité nul")
    model = gp.Model("MultiPeriodPetrolStationIRP")
    model.Params.TimeLimit = time_limit
    model.Params.MIPGap = 0.0

    # I[i,p,t] : stock à la fin de la période.
    I = model.addVars(
        [(i, p, t) for i in stations for p in products for t in periods],
        lb=0.0, vtype=GRB.CONTINUOUS, name="I",
    )

    # a[k,r,t] : tournée active.
    a = model.addVars(
        [(k, r, t) for k in vehicles for r in trips[k] for t in periods],
        vtype=GRB.BINARY, name="a",
    )

    # y[i,k,r,t] : visite de la station par ce camion et cette tournée.
    y = model.addVars(
        [(i, k, r, t) for i in stations for k in vehicles
         for r in trips[k] for t in periods],
        vtype=GRB.BINARY, name="y",
    )

    # x[i,j,k,r,t] : déplacement direct.
    x = model.addVars(
        [(i, j, k, r, t) for i in locations for j in locations if i != j
         for k in vehicles for r in trips[k] for t in periods],
        vtype=GRB.BINARY, name="x",
    )

    # z[i,p,k,l,r,t] : compartiment affecté à un couple station-produit.
    z = model.addVars(
        [(i, p, k, l, r, t) for i in stations for p in products
         for k in vehicles for l in compartments[k] for r in trips[k]
         for t in periods],
        vtype=GRB.BINARY, name="z",
    )

    # q[i,p,k,l,r,t] : quantité livrée depuis ce compartiment.
    q = model.addVars(
        [(i, p, k, l, r, t) for i in stations for p in products
         for k in vehicles for l in compartments[k] for r in trips[k]
         for t in periods],
        lb=0.0, vtype=GRB.CONTINUOUS, name="q",
    )

    # u[i,k,r,t] : ordre de passage MTZ.
    u = model.addVars(
        [(i, k, r, t) for i in stations for k in vehicles
         for r in trips[k] for t in periods],
        lb=0.0, vtype=GRB.CONTINUOUS, name="u",
    )

    # Objectif (1) : distance totale sur l'horizon.
    objective = gp.quicksum(
        instance.distances[i][j] * variable
        for (i, j, k, r, t), variable in x.items()
    )
    if benchmark:
        objective += gp.quicksum(
            instance.holding_cost[i][p] * variable
            for (i, p, t), variable in I.items()
        )
    model.setObjective(objective, GRB.MINIMIZE)

    # (2)-(4) : bilan de stock, bornes de fin de période et capacité avant
    # consommation. Les livraisons de la période sont q[i,p,k,l,r,t].
    for i in stations:
        for p in products:
            for t in periods:
                previous_stock = (
                    instance.initial_inventory[i][p]
                    if t == 1 else I[i, p, t - 1]
                )
                delivered = gp.quicksum(
                    q[i, p, k, l, r, t]
                    for k in vehicles for l in compartments[k] for r in trips[k]
                )
                model.addConstr(
                    I[i, p, t] == previous_stock + delivered
                    - instance.demand[i][p][t],
                    name=f"inventory_balance[{i},{p},{t}]",
                )
                model.addConstr(
                    I[i, p, t] >= instance.safety_stock[i][p],
                    name=f"safety_stock[{i},{p},{t}]",
                )
                model.addConstr(
                    I[i, p, t] <= instance.tank_capacity[i][p],
                    name=f"tank_capacity_end[{i},{p},{t}]",
                )
                model.addConstr(
                    previous_stock + delivered <= instance.tank_capacity[i][p],
                    name=f"capacity_before_consumption[{i},{p},{t}]",
                )

    # (5)-(7) : chaque compartiment sert au plus un couple station-produit ;
    # une livraison est bornée par l'affectation et exige la visite associée.
    for k in vehicles:
        for l in compartments[k]:
            for r in trips[k]:
                for t in periods:
                    model.addConstr(
                        gp.quicksum(
                            z[i, p, k, l, r, t]
                            for i in stations for p in products
                        ) <= a[k, r, t],
                        name=f"compartment_assignment[{k},{l},{r},{t}]",
                    )

    for key, quantity in q.items():
        i, p, k, l, r, t = key
        assigned_capacity = instance.compartment_sizes[k][l] * z[key]
        capacity_constraint = (
            quantity == assigned_capacity if benchmark else quantity <= assigned_capacity
        )
        model.addConstr(capacity_constraint, name=f"delivery_capacity[{i},{p},{k},{l},{r},{t}]")
        model.addConstr(
            z[key] <= y[i, k, r, t],
            name=f"assignment_visit[{i},{p},{k},{l},{r},{t}]",
        )

    # (8)-(12) : tournées actives partent et reviennent au dépôt ; les degrés
    # des stations correspondent exactement aux visites de chaque tournée.
    for k in vehicles:
        for r in trips[k]:
            for t in periods:
                model.addConstr(
                    gp.quicksum(x[0, j, k, r, t] for j in stations) == a[k, r, t],
                    name=f"depot_departure[{k},{r},{t}]",
                )
                model.addConstr(
                    gp.quicksum(x[i, 0, k, r, t] for i in stations) == a[k, r, t],
                    name=f"depot_return[{k},{r},{t}]",
                )
                for i in stations:
                    if benchmark:
                        model.addConstr(
                            gp.quicksum(z[i, p, k, l, r, t]
                                        for p in products for l in compartments[k])
                            >= y[i, k, r, t],
                            name=f"visit_delivers[{i},{k},{r},{t}]",
                        )
                    model.addConstr(
                        gp.quicksum(x[j, i, k, r, t] for j in locations if j != i)
                        == y[i, k, r, t],
                        name=f"station_incoming[{i},{k},{r},{t}]",
                    )
                    model.addConstr(
                        gp.quicksum(x[i, j, k, r, t] for j in locations if j != i)
                        == y[i, k, r, t],
                        name=f"station_outgoing[{i},{k},{r},{t}]",
                    )
                    model.addConstr(
                        y[i, k, r, t] <= a[k, r, t],
                        name=f"visit_active[{i},{k},{r},{t}]",
                    )

    # (13)-(14) : bornes d'ordre et MTZ, qui interdisent les cycles de stations
    # déconnectés du dépôt, y compris les cycles de trois stations ou plus.
    for k in vehicles:
        for r in trips[k]:
            for t in periods:
                for i in stations:
                    model.addConstr(
                        u[i, k, r, t] >= y[i, k, r, t],
                        name=f"order_lower[{i},{k},{r},{t}]",
                    )
                    model.addConstr(
                        u[i, k, r, t] <= n * y[i, k, r, t],
                        name=f"order_upper[{i},{k},{r},{t}]",
                    )
                    for j in stations:
                        if i != j:
                            model.addConstr(
                                u[i, k, r, t] - u[j, k, r, t]
                                + n * x[i, j, k, r, t]
                                <= n - y[j, k, r, t],
                                name=f"mtz[{i},{j},{k},{r},{t}]",
                            )

    return model, {"I": I, "a": a, "y": y, "x": x, "z": z, "q": q, "u": u}
