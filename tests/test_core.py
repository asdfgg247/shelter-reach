"""Core tests that can run without a QGIS installation."""

import json
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "shelter_accessibility"))

from core.allocation import (  # noqa: E402
    CAPACITY_SHORTAGE,
    NO_PATH,
    OVER_TIME,
    SERVED,
    UNLINKED,
    allocate_demands,
)
from core.graph import NetworkGraph  # noqa: E402


class GraphTests(unittest.TestCase):
    def test_dijkstra_and_endpoint_snapping(self):
        graph = NetworkGraph(tolerance=0.5)
        graph.add_polyline([(0, 0), (10, 0), (20, 0)], 1)
        graph.add_polyline([(20, 0), (20, 10)], 2)
        graph.add_polyline([(20.1, 10.0), (30, 10)], 3)
        self.assertEqual(len(graph.nodes), 5)
        self.assertEqual(len(graph.edges), 4)
        distances = graph.dijkstra(0)
        self.assertAlmostEqual(distances[3], 30.0)
        self.assertAlmostEqual(distances[4], 39.9)
        node, distance = graph.nearest_node((20.2, 9.8), 1.0)
        self.assertEqual(node, 3)
        self.assertLess(distance, 0.5)

    def test_disconnected_component(self):
        graph = NetworkGraph()
        graph.add_polyline([(0, 0), (1, 0)], 1)
        graph.add_polyline([(10, 0), (11, 0)], 2)
        self.assertEqual(graph.connected_components(), 2)
        self.assertNotIn(2, graph.dijkstra(0))


class AllocationTests(unittest.TestCase):
    def test_statuses_without_capacity(self):
        allocations, _ = allocate_demands(
            [0, 2, None, 3],
            [1.0, 1.0, 1.0, 1.0],
            [{0: 0.0, 1: 100.0, 2: 600.0}],
            500.0,
        )
        self.assertEqual(
            [item.status for item in allocations], [SERVED, OVER_TIME, UNLINKED, NO_PATH]
        )

    def test_capacity_fallback_and_shortage(self):
        allocations, stats = allocate_demands(
            [0, 0, 0],
            [8.0, 5.0, 6.0],
            [{0: 0.0}, {0: 100.0}],
            200.0,
            [10.0, 5.0],
        )
        self.assertEqual(allocations[0].status, SERVED)
        self.assertEqual(allocations[0].facility_index, 0)
        self.assertEqual(allocations[1].status, SERVED)
        self.assertEqual(allocations[1].facility_index, 1)
        self.assertEqual(allocations[2].status, CAPACITY_SHORTAGE)
        self.assertEqual(stats[0]["remaining"], 2.0)
        self.assertEqual(stats[1]["remaining"], 0.0)


class DemoDataTests(unittest.TestCase):
    def setUp(self):
        self.sample = PROJECT / "shelter_accessibility" / "sample_data"
        self.graph = NetworkGraph(tolerance=0.5)
        roads = self._load("roads.geojson")
        for index, feature in enumerate(roads["features"], start=1):
            self.graph.add_polyline(feature["geometry"]["coordinates"], index)
        self.shelters = self._load("shelters.geojson")["features"]
        self.demands = self._load("demands.geojson")["features"]
        self.shelter_nodes = [
            self.graph.nearest_node(tuple(item["geometry"]["coordinates"]), 100)[0]
            for item in self.shelters
        ]
        self.demand_nodes = [
            self.graph.nearest_node(tuple(item["geometry"]["coordinates"]), 100)[0]
            for item in self.demands
        ]
        self.distance_maps = [self.graph.dijkstra(node) for node in self.shelter_nodes]

    def _load(self, name):
        with (self.sample / name).open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_demo_expected_gap_types_and_weights(self):
        weights = [float(item["properties"]["population"]) for item in self.demands]
        allocations, _ = allocate_demands(
            self.demand_nodes, weights, self.distance_maps, 1200.0
        )
        statuses = [item.status for item in allocations]
        self.assertEqual(statuses.count(SERVED), 11)
        self.assertEqual(statuses[10], OVER_TIME)
        self.assertEqual(statuses[11], NO_PATH)
        self.assertEqual(statuses[12], UNLINKED)
        self.assertEqual(self.graph.connected_components(), 2)
        self.assertAlmostEqual(sum(weights), 605.0)
        served_weight = sum(
            weight for weight, item in zip(weights, allocations) if item.status == SERVED
        )
        self.assertAlmostEqual(served_weight, 475.0)

    def test_demo_capacity_mode(self):
        weights = [float(item["properties"]["population"]) for item in self.demands]
        capacities = [float(item["properties"]["capacity"]) for item in self.shelters]
        allocations, _ = allocate_demands(
            self.demand_nodes, weights, self.distance_maps, 1200.0, capacities
        )
        self.assertIn(CAPACITY_SHORTAGE, [item.status for item in allocations])


if __name__ == "__main__":
    unittest.main(verbosity=2)
