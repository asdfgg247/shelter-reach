"""QGIS-facing accessibility analysis workflow."""

from collections import Counter
import math
from typing import Optional

from qgis.core import (
    NULL,
    QgsCoordinateTransform,
    QgsProject,
    QgsUnitTypes,
    QgsVectorLayer,
)

from .allocation import SERVED, allocate_demands
from .models import AnalysisConfig, AnalysisResult, DemandRecord, ShelterRecord
from .network import build_graph_from_layer, validate_vector_layer


class AnalysisError(Exception):
    pass


class AnalysisCancelled(Exception):
    pass


def _number(value, label: str, fid: int, allow_zero: bool = True) -> float:
    if value is None or value == NULL:
        raise AnalysisError(f"要素 {fid} 的“{label}”为空，请补全或取消使用该字段。")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AnalysisError(f"要素 {fid} 的“{label}”不是有效数值。") from exc
    lower_ok = number >= 0 if allow_zero else number > 0
    if not math.isfinite(number) or not lower_ok:
        comparison = "大于等于 0" if allow_zero else "大于 0"
        raise AnalysisError(f"要素 {fid} 的“{label}”必须为{comparison}的有限数值。")
    return number


def _feature_point(feature, transform: Optional[QgsCoordinateTransform], label: str):
    geometry = feature.geometry()
    if geometry is None or geometry.isEmpty():
        raise AnalysisError(f"{label}要素 {feature.id()} 几何为空。")
    if geometry.isMultipart():
        points = geometry.asMultiPoint()
        if not points:
            raise AnalysisError(f"{label}要素 {feature.id()} 无法解析为点。")
        point = points[0]
    else:
        point = geometry.asPoint()
    if transform:
        point = transform.transform(point)
    return point


def _transform(layer: QgsVectorLayer, target_layer: QgsVectorLayer):
    if layer.crs() == target_layer.crs():
        return None
    if not layer.crs().isValid():
        raise AnalysisError(f"图层“{layer.name()}”缺少有效坐标系。")
    return QgsCoordinateTransform(
        layer.crs(), target_layer.crs(), QgsProject.instance().transformContext()
    )


def _field_value(feature, field_name: str, default=None):
    return feature[field_name] if field_name else default


def _build_shelters(layer, road_layer, config: AnalysisConfig, graph):
    validate_vector_layer(layer, "point", "避难场所图层")
    transform = _transform(layer, road_layer)
    records = []
    unlinked = 0
    for feature in layer.getFeatures():
        point = _feature_point(feature, transform, "避难场所")
        raw_name = _field_value(feature, config.shelter_name_field)
        name = str(raw_name) if raw_name not in (None, NULL) else f"避难场所_{feature.id()}"
        capacity = None
        if config.capacity_field:
            capacity = _number(
                _field_value(feature, config.capacity_field),
                config.capacity_field,
                feature.id(),
            )
        node, snap_distance = graph.nearest_node(
            (point.x(), point.y()), config.max_snap_m
        )
        if node is None:
            unlinked += 1
        records.append(
            ShelterRecord(
                feature.id(), name, (point.x(), point.y()), node, snap_distance, capacity
            )
        )
    return records, unlinked


def _build_demands(layer, road_layer, config: AnalysisConfig, graph):
    validate_vector_layer(layer, "point", "需求点图层")
    transform = _transform(layer, road_layer)
    records = []
    unlinked = 0
    for feature in layer.getFeatures():
        point = _feature_point(feature, transform, "需求点")
        weight = 1.0
        if config.demand_weight_field:
            weight = _number(
                _field_value(feature, config.demand_weight_field),
                config.demand_weight_field,
                feature.id(),
            )
        node, snap_distance = graph.nearest_node(
            (point.x(), point.y()), config.max_snap_m
        )
        if node is None:
            unlinked += 1
        records.append(
            DemandRecord(
                feature.id(),
                f"需求点_{feature.id()}",
                (point.x(), point.y()),
                node,
                snap_distance,
                weight,
            )
        )
    return records, unlinked


class AccessibilityEngine:
    def __init__(self, config: AnalysisConfig, progress=None) -> None:
        self.config = config
        self.progress = progress or (lambda value, message: None)

    def run(
        self,
        road_layer: QgsVectorLayer,
        shelter_layer: QgsVectorLayer,
        demand_layer: QgsVectorLayer,
    ) -> AnalysisResult:
        try:
            self.config.validate()
        except ValueError as exc:
            raise AnalysisError(str(exc)) from exc
        if not road_layer.crs().isValid():
            raise AnalysisError("道路图层缺少有效坐标系。")
        if road_layer.crs().isGeographic() or road_layer.crs().mapUnits() != QgsUnitTypes.DistanceMeters:
            raise AnalysisError("道路图层必须使用以米为单位的投影坐标系，请先进行投影转换。")

        graph, warnings = build_graph_from_layer(
            road_layer, self.config.node_tolerance_m, self.progress
        )

        shelters, unlinked_shelters = _build_shelters(
            shelter_layer, road_layer, self.config, graph
        )
        demands, unlinked_demands = _build_demands(
            demand_layer, road_layer, self.config, graph
        )

        active = [shelter for shelter in shelters if shelter.node is not None]
        if not active:
            raise AnalysisError("没有避难场所能接入路网，请增大最大捕捉距离或检查数据。")
        if unlinked_shelters:
            warnings.append(f"{unlinked_shelters} 个避难场所未接入路网，未参与距离计算。")
        if unlinked_demands:
            warnings.append(f"{unlinked_demands} 个需求点未接入路网，将列入服务盲区。")
        if self.config.capacity_field:
            warnings.append("容量分配采用最短距离优先的贪心规则，结果不保证全局最优。")

        distance_maps = []
        for index, shelter in enumerate(shelters):
            if shelter.node is None:
                distance_maps.append({})
                continue
            self.progress(30 + int(index / max(len(shelters), 1) * 35), "正在计算最短路径")
            distance_maps.append(graph.dijkstra(shelter.node))

        self.progress(70, "正在分配需求并判定服务状态")
        capacities = [shelter.capacity for shelter in shelters] if self.config.capacity_field else None
        allocations, stats = allocate_demands(
            [demand.node for demand in demands],
            [demand.weight for demand in demands],
            distance_maps,
            self.config.max_distance_m,
            capacities,
        )
        if len(allocations) != len(demands):
            raise AnalysisError("需求分配结果数量不一致，分析已停止。")

        for shelter, stat in zip(shelters, stats):
            stat["capacity"] = shelter.capacity
            stat["active"] = shelter.node is not None
            capacity = shelter.capacity
            if self.config.capacity_field and capacity and capacity > 0:
                stat["utilization"] = stat["served_weight"] / capacity * 100.0
            else:
                stat["utilization"] = 0.0

        counts = Counter(item.status for item in allocations)
        total_weight = sum(demand.weight for demand in demands)
        served_weight = sum(
            demand.weight
            for demand, allocation in zip(demands, allocations)
            if allocation.status == SERVED
        )
        served_distances = [
            allocation.distance_m
            for allocation in allocations
            if allocation.status == SERVED and allocation.distance_m is not None
        ]
        to_minutes = lambda distance: distance / self.config.speed_mps / 60.0
        summary = {
            "road_nodes": len(graph.nodes),
            "road_edges": len(graph.edges),
            "shelter_total": len(shelters),
            "shelter_active": len(active),
            "demand_total": len(demands),
            "served_count": counts.get(SERVED, 0),
            "unserved_count": len(demands) - counts.get(SERVED, 0),
            "coverage_count_pct": counts.get(SERVED, 0) / max(len(demands), 1) * 100.0,
            "demand_weight_total": total_weight,
            "served_weight": served_weight,
            "coverage_weight_pct": served_weight / total_weight * 100.0 if total_weight else 0.0,
            "average_time_min": to_minutes(sum(served_distances) / len(served_distances))
            if served_distances
            else None,
            "maximum_time_min": to_minutes(max(served_distances)) if served_distances else None,
            "speed_kmh": self.config.speed_kmh,
            "threshold_min": self.config.threshold_min,
            "max_snap_m": self.config.max_snap_m,
            "node_tolerance_m": self.config.node_tolerance_m,
            "capacity_enabled": bool(self.config.capacity_field),
            "status_counts": dict(counts),
        }
        self.progress(80, "分析计算完成")
        return AnalysisResult(
            graph,
            shelters,
            demands,
            allocations,
            distance_maps,
            self.config,
            warnings,
            summary,
            stats,
        )
