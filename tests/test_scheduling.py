"""Petits optima et impossibilités vérifiables à la main."""

from dataclasses import replace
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
