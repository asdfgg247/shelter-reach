"""Pure-Python weighted graph and shortest-path algorithms."""

from dataclasses import dataclass
import heapq
import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]


@dataclass(frozen=True)
class GraphEdge:
    edge_id: int
    source: int
    target: int
    length: float
    road_fid: int


class NetworkGraph:
    """Undirected graph with endpoint snapping in a projected coordinate system."""

    def __init__(self, tolerance: float = 0.5) -> None:
        if tolerance < 0:
            raise ValueError("Node tolerance cannot be negative")
        self.tolerance = max(float(tolerance), 1e-9)
        self.nodes: List[Point] = []
        self.edges: List[GraphEdge] = []
        self.adjacency: List[List[Tuple[int, float, int]]] = []
        self._buckets: Dict[Tuple[int, int], List[int]] = {}

    def _bucket_key(self, x: float, y: float) -> Tuple[int, int]:
        return math.floor(x / self.tolerance), math.floor(y / self.tolerance)

    def _node_for_endpoint(self, x: float, y: float) -> int:
        bx, by = self._bucket_key(x, y)
        nearest = None
        nearest_distance = self.tolerance
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for node_id in self._buckets.get((bx + dx, by + dy), []):
                    nx, ny = self.nodes[node_id]
                    distance = math.hypot(x - nx, y - ny)
                    if distance <= nearest_distance:
                        nearest = node_id
                        nearest_distance = distance
        if nearest is not None:
            return nearest

        node_id = len(self.nodes)
        self.nodes.append((x, y))
        self.adjacency.append([])
        self._buckets.setdefault((bx, by), []).append(node_id)
        return node_id

    def add_polyline(self, points: Sequence[Point], road_fid: int) -> int:
        """Add consecutive line segments and return the number of new edges."""
        added = 0
        for start, end in zip(points, points[1:]):
            x1, y1 = float(start[0]), float(start[1])
            x2, y2 = float(end[0]), float(end[1])
            length = math.hypot(x2 - x1, y2 - y1)
            if not math.isfinite(length) or length <= 1e-9:
                continue
            source = self._node_for_endpoint(x1, y1)
            target = self._node_for_endpoint(x2, y2)
            if source == target:
                continue
            edge_id = len(self.edges)
            self.edges.append(GraphEdge(edge_id, source, target, length, road_fid))
            self.adjacency[source].append((target, length, edge_id))
            self.adjacency[target].append((source, length, edge_id))
            added += 1
        return added

    def nearest_node(self, point: Point, max_distance: float) -> Tuple[Optional[int], float]:
        """Return the nearest node and planar distance, or (None, inf)."""
        if not self.nodes or max_distance < 0:
            return None, math.inf
        x, y = point
        nearest = None
        nearest_distance = float(max_distance)
        for node_id, (nx, ny) in enumerate(self.nodes):
            distance = math.hypot(x - nx, y - ny)
            if distance <= nearest_distance:
                nearest = node_id
                nearest_distance = distance
        if nearest is None:
            return None, math.inf
        return nearest, nearest_distance

    def dijkstra(self, source: int, max_distance: Optional[float] = None) -> Dict[int, float]:
        """Compute shortest distances from one source using a min-heap."""
        if source < 0 or source >= len(self.nodes):
            raise IndexError("Source node is outside the graph")
        cutoff = math.inf if max_distance is None else float(max_distance)
        distances: Dict[int, float] = {source: 0.0}
        queue: List[Tuple[float, int]] = [(0.0, source)]
        while queue:
            distance, node = heapq.heappop(queue)
            if distance > distances.get(node, math.inf) + 1e-9:
                continue
            if distance > cutoff:
                continue
            for target, weight, _ in self.adjacency[node]:
                candidate = distance + weight
                if candidate > cutoff:
                    continue
                if candidate + 1e-9 < distances.get(target, math.inf):
                    distances[target] = candidate
                    heapq.heappush(queue, (candidate, target))
        return distances

    def connected_components(self) -> int:
        unseen = set(range(len(self.nodes)))
        components = 0
        while unseen:
            components += 1
            stack = [unseen.pop()]
            while stack:
                node = stack.pop()
                for target, _, _ in self.adjacency[node]:
                    if target in unseen:
                        unseen.remove(target)
                        stack.append(target)
        return components
