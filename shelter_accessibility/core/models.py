"""Shared data models for accessibility analysis."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class AnalysisConfig:
    speed_kmh: float = 4.8
    threshold_min: float = 15.0
    max_snap_m: float = 100.0
    node_tolerance_m: float = 0.5
    shelter_name_field: str = ""
    capacity_field: str = ""
    demand_weight_field: str = ""
    export_gpkg: bool = False
    output_path: str = ""

    @property
    def speed_mps(self) -> float:
        return self.speed_kmh / 3.6

    @property
    def max_distance_m(self) -> float:
        return self.threshold_min * 60.0 * self.speed_mps

    def validate(self) -> None:
        if self.speed_kmh <= 0:
            raise ValueError("Walking speed must be greater than zero")
        if self.threshold_min <= 0:
            raise ValueError("Time threshold must be greater than zero")
        if self.max_snap_m < 0 or self.node_tolerance_m < 0:
            raise ValueError("Snap distances cannot be negative")


@dataclass
class ShelterRecord:
    fid: int
    name: str
    point: Tuple[float, float]
    node: Optional[int]
    snap_distance: float
    capacity: Optional[float]


@dataclass
class DemandRecord:
    fid: int
    name: str
    point: Tuple[float, float]
    node: Optional[int]
    snap_distance: float
    weight: float


@dataclass
class Allocation:
    facility_index: Optional[int]
    distance_m: Optional[float]
    status: str
    detail: str = ""


@dataclass
class AnalysisResult:
    graph: Any
    shelters: List[ShelterRecord]
    demands: List[DemandRecord]
    allocations: List[Allocation]
    distance_maps: List[Dict[int, float]]
    config: AnalysisConfig
    warnings: List[str] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    shelter_stats: List[Dict[str, Any]] = field(default_factory=list)
