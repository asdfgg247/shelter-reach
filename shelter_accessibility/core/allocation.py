"""Demand allocation logic independent of QGIS APIs."""

import math
from typing import Dict, List, Optional, Sequence, Tuple

from .models import Allocation

SERVED = "已服务"
OVER_TIME = "超出时限"
NO_PATH = "无路径"
UNLINKED = "未接入路网"
CAPACITY_SHORTAGE = "容量不足"


def allocate_demands(
    demand_nodes: Sequence[Optional[int]],
    demand_weights: Sequence[float],
    distance_maps: Sequence[Dict[int, float]],
    max_distance: float,
    capacities: Optional[Sequence[Optional[float]]] = None,
) -> Tuple[List[Allocation], List[Dict[str, float]]]:
    """Allocate demands, optionally using a distance-priority capacity heuristic."""
    if not distance_maps:
        raise ValueError("At least one active shelter is required")
    if len(demand_nodes) != len(demand_weights):
        raise ValueError("Demand nodes and weights must have equal lengths")

    capacity_enabled = capacities is not None
    remaining = list(capacities) if capacity_enabled else [None] * len(distance_maps)
    allocations: List[Optional[Allocation]] = [None] * len(demand_nodes)
    eligible: List[Tuple[float, int, int]] = []

    for demand_index, (node, weight) in enumerate(zip(demand_nodes, demand_weights)):
        if weight < 0 or not math.isfinite(weight):
            raise ValueError("Demand weights must be finite and non-negative")
        if node is None:
            allocations[demand_index] = Allocation(
                None, None, UNLINKED, "在最大捕捉距离内没有可用路网节点"
            )
            continue

        candidates = []
        for facility_index, distances in enumerate(distance_maps):
            if node in distances:
                candidates.append((distances[node], facility_index))
        in_range = [item for item in candidates if item[0] <= max_distance + 1e-9]

        if not in_range:
            if candidates:
                distance, facility_index = min(candidates)
                allocations[demand_index] = Allocation(
                    facility_index, distance, OVER_TIME, "最近避难场所超过可达时间阈值"
                )
            else:
                allocations[demand_index] = Allocation(
                    None, None, NO_PATH, "所在连通分量内没有可用避难场所"
                )
            continue

        if not capacity_enabled:
            distance, facility_index = min(in_range)
            allocations[demand_index] = Allocation(facility_index, distance, SERVED)
        else:
            for distance, facility_index in in_range:
                eligible.append((distance, demand_index, facility_index))

    if capacity_enabled:
        for distance, demand_index, facility_index in sorted(eligible):
            if allocations[demand_index] is not None:
                continue
            needed = demand_weights[demand_index]
            available = remaining[facility_index]
            if available is not None and available + 1e-9 >= needed:
                allocations[demand_index] = Allocation(facility_index, distance, SERVED)
                remaining[facility_index] = max(0.0, available - needed)

        for distance, demand_index, facility_index in sorted(eligible):
            if allocations[demand_index] is None:
                allocations[demand_index] = Allocation(
                    facility_index,
                    distance,
                    CAPACITY_SHORTAGE,
                    "时限内可达设施的剩余容量不足",
                )

    stats = []
    for facility_index in range(len(distance_maps)):
        assigned = [
            (index, allocation)
            for index, allocation in enumerate(allocations)
            if allocation
            and allocation.status == SERVED
            and allocation.facility_index == facility_index
        ]
        served_weight = sum(demand_weights[index] for index, _ in assigned)
        capacity = remaining[facility_index] if capacity_enabled else None
        stats.append(
            {
                "served_count": len(assigned),
                "served_weight": served_weight,
                "remaining": capacity,
            }
        )

    return [item for item in allocations if item is not None], stats
