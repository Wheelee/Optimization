"""Vérifie la planification des compartiments pleins et le contrôle du plan."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark_heuristic import Route, build_plan, compartment_capacity, validate_plan
from instance_reader import load_instance


class BenchmarkHeuristicTests(unittest.TestCase):
    def setUp(self):
        # La station 2 ne peut recevoir qu'en période 2. La station 1 peut
        # recevoir lors des deux périodes, mais le camion a un seul compartiment.
        with TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.dat"
            path.write_text("2 1 1 1 2\n0 0\n5\n1 0 0 0 4 5 0.01\n2 0 5 5 4 5 0.01\n",
                            encoding="utf-8")
            self.instance = load_instance(path)
        self.capacity = compartment_capacity(self.instance)

    def test_schedules_flexible_load_before_tightly_constrained_load(self):
        plan = build_plan(self.instance, self.capacity)
        self.assertEqual([[route.stations for route in routes] for routes in plan], [[(1,)], [(2,)]])
        metrics = validate_plan(self.instance, plan, self.capacity)
        self.assertEqual(metrics["delivered_total"], 10)
        self.assertAlmostEqual(metrics["objective"], 6.07)

    def test_independent_validation_rejects_a_delivery_before_tank_has_room(self):
        plan = [[Route((2,), ((2, 1),))], [Route((1,), ((1, 1),))]]
        with self.assertRaisesRegex(ValueError, "Stock hors limites en station 2"):
            validate_plan(self.instance, plan, self.capacity)
