"""Conversion between QGIS vector geometries and the pure-Python graph."""

from typing import List, Sequence, Tuple

from qgis.core import QgsGeometry, QgsVectorLayer, QgsWkbTypes

from .graph import NetworkGraph


class NetworkBuildError(Exception):
    pass


def validate_vector_layer(layer: QgsVectorLayer, geometry_kind: str, label: str) -> None:
    if layer is None or not layer.isValid():
        raise NetworkBuildError(f"{label}无效，请重新选择图层。")
    if layer.featureCount() <= 0:
        raise NetworkBuildError(f"{label}没有要素。")
    actual = QgsWkbTypes.geometryType(layer.wkbType())
    expected = (
        QgsWkbTypes.LineGeometry if geometry_kind == "line" else QgsWkbTypes.PointGeometry
    )
    if actual != expected:
        expected_name = "线" if geometry_kind == "line" else "点"
        raise NetworkBuildError(f"{label}必须是{expected_name}图层。")


def _line_parts(geometry: QgsGeometry) -> List[Sequence[Tuple[float, float]]]:
    if geometry.isMultipart():
        raw_parts = geometry.asMultiPolyline()
    else:
        raw_parts = [geometry.asPolyline()]
    parts = []
    for part in raw_parts:
        if part and len(part) >= 2:
            parts.append([(point.x(), point.y()) for point in part])
    return parts


def build_graph_from_layer(
    road_layer: QgsVectorLayer,
    tolerance: float,
    progress=None,
) -> Tuple[NetworkGraph, List[str]]:
    validate_vector_layer(road_layer, "line", "道路图层")
    graph = NetworkGraph(tolerance)
    warnings = []
    invalid_count = 0
    empty_count = 0
    total = max(road_layer.featureCount(), 1)

    for index, feature in enumerate(road_layer.getFeatures()):
        if progress and index % 100 == 0:
            progress(10 + int(index / total * 20), "正在构建路网拓扑")
        geometry = feature.geometry()
        if geometry is None or geometry.isEmpty():
            empty_count += 1
            continue
        parts = _line_parts(geometry)
        if not parts:
            invalid_count += 1
            continue
        for points in parts:
            graph.add_polyline(points, feature.id())

    if not graph.edges:
        raise NetworkBuildError("道路图层未能形成有效路网，请检查几何和坐标。")
    if empty_count:
        warnings.append(f"已跳过 {empty_count} 条空道路几何。")
    if invalid_count:
        warnings.append(f"已跳过 {invalid_count} 条无法解析的道路几何，请检查是否为折线。")
    components = graph.connected_components()
    if components > 1:
        warnings.append(f"路网包含 {components} 个连通分量；跨分量需求将标记为无路径。")
    return graph, warnings
