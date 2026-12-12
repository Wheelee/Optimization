"""Petits optima et impossibilités vérifiables à la main."""

from dataclasses import asdict, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gurobipy import GRB

from generate_instances import generate_case, load_case
from instance_reader import load_instance
from model import build_model
from model_p2 import Schedule, build_model as build_model_p2


class SchedulingTests(unittest.TestCase):
    def one_station(self, *, trucks=1, trips=1, demand=10, day=23, bays=1):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "toy.dat"
            path.write_text(f"1 1 1 {trucks} 1\n0 0\n" + "10 " * trucks +
                            f"\n2 0 0 {demand} 50 0.1\n")
            data = load_instance(path, max_trips=trips)
        clock = Schedule(bays, day, 5, 1, [[0, 2], [2, 0]], [0, 4], [0, 0], [day, day])
        return data, clock

    def solve(self, data, schedule=None, benchmark=False):
        if schedule is None:
            model, variables = build_model(data, 10, benchmark=benchmark)
        else:
            model, variables = build_model_p2(data, schedule, 10)
        self.addCleanup(model.dispose)
        model.Params.OutputFlag = 0
        model.Params.Threads = 1
        model.optimize()
        return model, variables

    def test_bay_conflict_and_exact_feasible_schedule(self):
        data, clock = self.one_station(trucks=2, demand=20)
        self.assertEqual(self.solve(data, clock)[0].Status, GRB.INFEASIBLE)
        model, v = self.solve(data, replace(clock, bays=2))
        self.assertEqual(model.Status, GRB.OPTIMAL)
        self.assertEqual(model.ObjVal, 8)
        self.assertNotIn("u", v)
        for key in v["a"]:
            self.assertAlmostEqual(v["delta"][key].X, 15)
            self.assertAlmostEqual(v["h"][(1,) + key].X, 17)
            self.assertAlmostEqual(v["omega"][key].X, 23)

    def test_next_trip_requires_return_and_reload(self):
        data, clock = self.one_station(trips=2, demand=20, day=46)
        model, v = self.solve(data, clock)
        self.assertEqual(model.Status, GRB.OPTIMAL)
        self.assertAlmostEqual(v["sigma"][1, 2, 1].X, 23)
        self.assertEqual(self.solve(data, replace(clock, day=45, closing=[45, 45]))[0].Status,
                         GRB.INFEASIBLE)

    def test_service_must_finish_by_closing(self):
        data, clock = self.one_station()
        self.assertEqual(self.solve(data, replace(clock, closing=[23, 21]))[0].Status, GRB.OPTIMAL)
        self.assertEqual(self.solve(data, replace(clock, closing=[23, 20]))[0].Status,
                         GRB.INFEASIBLE)

    def test_unused_trip_and_too_short_unused_window(self):
        data, clock = self.one_station(demand=0)
        model, v = self.solve(data, replace(clock, closing=[23, 1]))
        self.assertEqual(model.Status, GRB.OPTIMAL)
        for name in ("sigma", "delta", "omega", "h", "beta"):
            self.assertTrue(all(abs(var.X) < 1e-6 for var in v[name].values()))

    def test_benchmark_full_load_and_holding(self):
        data, _ = self.one_station(demand=3)
        ordinary, _ = self.solve(data)
        model, v = self.solve(data, benchmark=True)
        self.assertEqual(ordinary.ObjVal, 4)
        self.assertAlmostEqual(model.ObjVal, 4.7)
        self.assertAlmostEqual(v["I"][1, 1, 1].X, 7)

    def test_each_mode_requires_a_delivery_at_each_visit(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rounded_distances.dat"
            path.write_text("2 1 2 1 1\n0 0\n10 10\n1 1 5 0 5 0\n2 2 0 10 20 0.1\n",
                            encoding="utf-8")
            data = replace(load_instance(path), minimum_delivery=1)
        # L'arrondi rend le détour moins coûteux, mais la cuve 1 est pleine.
        clock = Schedule(1, 30, 0, 10, data.distances, [0, 1, 1], [0, 0, 0], [30, 30, 30])
        for mode, schedule, benchmark in (("p1", None, False), ("p2", clock, False),
                                          ("benchmark", None, True)):
            with self.subTest(mode=mode):
                model, variables = self.solve(data, schedule, benchmark=benchmark)
                self.assertEqual(model.Status, GRB.OPTIMAL)
                self.assertAlmostEqual(model.ObjVal, 6)
                self.assertAlmostEqual(variables["y"][1, 1, 1, 1].X, 0)

    def test_partial_litre_with_tight_loading_window(self):
        data, clock = self.one_station(demand=1, trucks=2, bays=2)
        # Chaque camion dispose d'une demi-minute de chargement variable.
        clock = replace(clock, day=13.5, closing=[13.5, 13.5])
        model, variables = self.solve(data, clock)
        self.assertEqual(model.Status, GRB.OPTIMAL)
        for quantity in variables["q"].values():
            self.assertAlmostEqual(quantity.X, 0.5)

    def test_distance_objective_is_independent_of_travel_time(self):
        _, clock = self.one_station()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "road.dat"
            path.write_text("1 1 1 1 1\n0 0\n10\n2 0 0 10 50 0.1\n")
            metadata = dict(max_trips=1, safety_stock=[[0, 0], [0, 0]],
                            distances=[[0, 7.5], [11, 0]], schedule=asdict(clock))
            sidecar = path.with_suffix(".json")
            sidecar.write_text(json.dumps(metadata))
            for timed in (False, True):
                data, schedule = load_case(path, with_schedule=timed)
                model, variables = self.solve(data, schedule)
                self.assertEqual(model.Status, GRB.OPTIMAL)
                self.assertAlmostEqual(model.ObjVal, 18.5)
                if timed:
                    self.assertAlmostEqual(variables["omega"][1, 1, 1].X, 23)
            metadata["distances"] = [[0, -1], [11, 0]]
            sidecar.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "distances"):
                load_case(path)

    def test_fleet_limits_depend_on_the_truck(self):
        _, clock = self.one_station(day=60, bays=2)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fleet.dat"
            path.write_text("1 1 2 2 1\n0 0\n10 10 10 10\n2 0 0 16 50 0.1\n",
                            encoding="utf-8")
            path.with_suffix(".json").write_text(json.dumps({
                "max_trips": [1, 2],
                "compartment_sizes": [[4], [3, 3]],
                "safety_stock": [[0, 0], [0, 0]],
                "schedule": asdict(clock),
            }), encoding="utf-8")
            data, clock = load_case(path)
        self.assertEqual(data.compartment_sizes[1], [0, 4])
        for schedule in (None, clock):
            with self.subTest(scheduled=schedule is not None):
                model, variables = self.solve(data, schedule)
                self.assertEqual(model.Status, GRB.OPTIMAL)
                self.assertEqual(set(variables["a"]), {(1, 1, 1), (2, 1, 1), (2, 2, 1)})
                self.assertTrue(all(active.X > 0.5 for active in variables["a"].values()))
                self.assertAlmostEqual(variables["q"].sum("*", "*", 1, "*", "*", "*").getValue(), 4)
                self.assertAlmostEqual(variables["q"].sum("*", "*", 2, "*", "*", "*").getValue(), 12)

    def test_times_eliminate_a_disconnected_cycle(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cycle.dat"
            generate_case(path, stations=4, periods=1, seed=11)
            data, clock = load_case(path)
        # Rendre demandes et fenêtres inactives pour isoler le cycle 2-3-4-2.
        for i in range(1, 5):
            for p in (1, 2):
                data.demand[i][p][1] = 0
        clock.opening = [0] * 5
        clock.closing = [clock.day] * 5
        model, v = build_model_p2(data, clock, 10)
        self.addCleanup(model.dispose)
        model.Params.OutputFlag = 0
        for i, j in [(0, 1), (1, 0), (2, 3), (3, 4), (4, 2)]:
            model.addConstr(v["x"][i, j, 1, 1, 1] == 1)
        model.optimize()
        self.assertEqual(model.Status, GRB.INFEASIBLE)

    def test_generation_is_reproducible_and_positive_safety_is_respected(self):
        with TemporaryDirectory() as tmp:
            paths = [Path(tmp) / name for name in ("a.dat", "b.dat")]
            for path in paths:
                generate_case(path, stations=2, periods=2, seed=22, margin=0)
            for ext in (".dat", ".json"):
                self.assertEqual(*(p.with_suffix(ext).read_bytes() for p in paths))
            data, clock = load_case(paths[0])
        base, _ = self.solve(data)
        timed, v = self.solve(data, clock)
        self.assertEqual((base.Status, timed.Status), (GRB.OPTIMAL, GRB.OPTIMAL))
        self.assertLessEqual(base.ObjVal, timed.ObjVal + 1e-6)
        for (i, p, _), variable in v["I"].items():
            self.assertGreaterEqual(variable.X + 1e-6, data.safety_stock[i][p])

    def test_logistics_only_case_runs_without_schedule(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "p1.dat"
            generate_case(path, stations=2, seed=22)
            sidecar = path.with_suffix(".json")
            metadata = json.loads(sidecar.read_text())
            del metadata["schedule"]
            sidecar.write_text(json.dumps(metadata))
            data, schedule = load_case(path, with_schedule=False)
            self.assertIsNone(schedule)
            self.assertEqual(self.solve(data)[0].Status, GRB.OPTIMAL)
            with self.assertRaisesRegex(ValueError, "schedule"):
                load_case(path)
