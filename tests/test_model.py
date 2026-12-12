"""Tests de faisabilité pour les contraintes de model.py."""

import tempfile
import unittest
from pathlib import Path

import gurobipy as gp

from instance_reader import load_instance
from model import build_model


class ModelConstraintTests(unittest.TestCase):
    def make_model(
        self,
        station_data,
        truck_compartments=((10,),),
        periods=1,
        max_trips=1,
    ):
        """Construit un modèle à partir de petites données MCD synthétiques.

        Chaque station est un dictionnaire contenant ``initial``, ``demand``
        (une liste de périodes par produit) et ``tank``. Toutes les données
        temporaires sont chargées avant la fermeture de leur répertoire.
        """
        products = len(station_data[0]["initial"])
        compartments = len(truck_compartments[0])
        lines = [
            f"{len(station_data)} {products} {compartments} "
            f"{len(truck_compartments)} {periods}",
            "0 0",
            " ".join(str(size) for truck in truck_compartments for size in truck),
        ]
        for station_index, station in enumerate(station_data, start=1):
            values = [str(station_index * 10), "0"]
            values.extend(map(str, station["initial"]))
            for product_demands in station["demand"]:
                values.extend(map(str, product_demands))
            for product, capacity in enumerate(station["tank"]):
                values.extend((str(capacity), "0.01"))
            lines.append(" ".join(values))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "toy.dat"
            path.write_text("\n".join(lines), encoding="utf-8")
            instance = load_instance(path, max_trips=max_trips)

        model, variables = build_model(instance, time_limit=30)
        model.Params.OutputFlag = 0
        self.addCleanup(model.dispose)
        return model, variables

    @staticmethod
    def station(initial, demands, tank):
        return {"initial": [initial], "demand": [demands], "tank": [tank]}

    def test_inventory_allows_postponing_a_visit(self):
        # La cuve est pleine au début du premier jour. Au second, 5 L sont nécessaires.
        model, variables = self.make_model([self.station(10, [5, 10], 10)], periods=2)
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.OPTIMAL)
        self.assertAlmostEqual(model.ObjVal, 20)
        self.assertAlmostEqual(variables["a"][1, 1, 1].X, 0)
        self.assertAlmostEqual(variables["q"][1, 1, 1, 1, 1, 2].X, 5)

    def test_compartment_cannot_mix_products_at_one_station(self):
        station = {"initial": [0, 0], "demand": [[3], [4]], "tank": [10, 10]}
        model, _ = self.make_model([station])
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.INFEASIBLE)

    def test_solution_route_starts_and_returns_to_depot(self):
        model, variables = self.make_model([self.station(0, [5], 20)])
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.OPTIMAL)
        self.assertAlmostEqual(variables["x"][0, 1, 1, 1, 1].X, 1)
        self.assertAlmostEqual(variables["x"][1, 0, 1, 1, 1].X, 1)
        self.assertAlmostEqual(variables["q"][1, 1, 1, 1, 1, 1].X, 5)

    def test_capacity_before_consumption_is_enforced(self):
        model, variables = self.make_model([self.station(8, [5], 10)])
        model.addConstr(variables["q"][1, 1, 1, 1, 1, 1] == 5)
        model.optimize()
        # Le stock final vaudrait 8, mais le volume avant consommation serait 13.
        self.assertEqual(model.Status, gp.GRB.INFEASIBLE)

    def test_one_compartment_cannot_serve_two_stations_on_one_trip(self):
        model, _ = self.make_model([
            self.station(0, [2], 10),
            self.station(0, [2], 10),
        ], truck_compartments=((10,),))
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.INFEASIBLE)

    def test_split_delivery_between_two_trucks_is_allowed(self):
        model, variables = self.make_model(
            [self.station(0, [11], 20)],
            truck_compartments=((4,), (7,)),
        )
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.OPTIMAL)
        for vehicle in (1, 2):
            self.assertAlmostEqual(variables["a"][vehicle, 1, 1].X, 1)
        delivered = sum(value.X for value in variables["q"].values())
        self.assertAlmostEqual(delivered, 11)

    def test_same_station_can_receive_deliveries_on_two_trips(self):
        model, variables = self.make_model(
            [self.station(0, [15], 20)],
            truck_compartments=((10,),),
            max_trips=2,
        )
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.OPTIMAL)
        self.assertAlmostEqual(variables["a"][1, 1, 1].X, 1)
        self.assertAlmostEqual(variables["a"][1, 2, 1].X, 1)
        for trip in (1, 2):
            self.assertAlmostEqual(variables["y"][1, 1, trip, 1].X, 1)

    def test_mtz_rejects_disconnected_three_station_cycle(self):
        model, variables = self.make_model(
            [self.station(0, [1], 10) for _ in range(4)],
            truck_compartments=((10, 10, 10, 10),),
        )
        # Une tournée dépôt-1-dépôt plus un sous-tour 2-3-4-2.
        arcs = [(0, 1), (1, 0), (2, 3), (3, 4), (4, 2)]
        for i, j in arcs:
            model.addConstr(variables["x"][i, j, 1, 1, 1] == 1)
        model.optimize()
        self.assertEqual(model.Status, gp.GRB.INFEASIBLE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
