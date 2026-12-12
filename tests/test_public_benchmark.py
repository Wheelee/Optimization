"""Vérification indépendante des cinq cas publics mono-produit à une période."""

from functools import lru_cache
from itertools import permutations, pairwise
from math import hypot
from pathlib import Path
import unittest

from gurobipy import GRB

from instance_reader import load_instance
from model import build_model


class PublicBenchmarkTests(unittest.TestCase):
    def test_five_optima_by_route_enumeration(self):
        directory = Path(__file__).resolve().parents[1] / "instances"
        files = sorted(directory.glob("mcd-10-1-3-5-1-*.dat"))
        self.assertEqual(len(files), 5)
        for path in files:
            with self.subTest(instance=path.name):
                rows = [line.split() for line in path.read_text().splitlines() if line.strip()]
                self.assertEqual(list(map(int, rows[0])), [10, 1, 3, 5, 1])
                self.assertEqual(list(map(int, rows[1][2:])), [20000] * 15)
                coords = [tuple(map(int, rows[1][:2]))]
                required = []
                storage = 0.0
                for i, (x, y, initial, demand, capacity, rate) in enumerate(rows[2:], 1):
                    coords.append((int(x), int(y)))
                    stock = int(initial) - int(demand)
                    if stock < 0:
                        self.assertLessEqual(int(initial) + 20000, int(capacity))
                        stock += 20000
                        required.append(i)
                    self.assertGreaterEqual(stock, 0)
                    # Supprimer une visite superflue économise un compartiment.
                    # Raccourcir ses deux arcs arrondis coûte au plus une unité.
                    self.assertGreater(float(rate) * 20000, 1)
                    storage += stock * float(rate)

                def distance(i, j):
                    return int(hypot(coords[i][0] - coords[j][0],
                                     coords[i][1] - coords[j][1]) + 0.5)

                @lru_cache(None)
                def best(stops, trucks):
                    if not stops:
                        return 0
                    if not trucks:
                        return float("inf")
                    options = []
                    for length in range(1, min(3, len(stops)) + 1):
                        for seq in permutations(stops, length):
                            if stops[0] not in seq:
                                continue
                            cost = sum(distance(i, j) for i, j in pairwise((0, *seq, 0)))
                            remaining = tuple(i for i in stops if i not in seq)
                            options.append(cost + best(remaining, trucks - 1))
                    return min(options)

                expected = storage + best(tuple(required), 5)
                model, _ = build_model(load_instance(path), 60, benchmark=True)
                with model:
                    model.Params.OutputFlag = 0
                    model.Params.Threads = 1
                    model.optimize()
                    self.assertEqual(model.Status, GRB.OPTIMAL)
                    self.assertAlmostEqual(model.ObjVal, expected, places=5)
