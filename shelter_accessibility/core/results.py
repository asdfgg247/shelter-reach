"""Build and style in-memory QGIS result layers."""

import math
from typing import Dict, List, Tuple

from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProject,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)

from .allocation import SERVED


FIELDS = {
    "roads": [
        ("edge_id", QVariant.Int),
        ("road_fid", QVariant.Int),
        ("shelter", QVariant.String),
        ("near_min", QVariant.Double),
        ("start_min", QVariant.Double),
        ("end_min", QVariant.Double),
        ("length_m", QVariant.Double),
    ],
    "demands": [
        ("demand_id", QVariant.Int),
        ("shelter_id", QVariant.Int),
        ("shelter", QVariant.String),
        ("time_min", QVariant.Double),
        ("distance_m", QVariant.Double),
        ("weight", QVariant.Double),
        ("status", QVariant.String),
        ("detail", QVariant.String),
        ("snap_m", QVariant.Double),
    ],
    "shelters": [
        ("shelter_id", QVariant.Int),
        ("name", QVariant.String),
        ("capacity", QVariant.Double),
        ("served_n", QVariant.Int),
        ("served_w", QVariant.Double),
        ("remaining", QVariant.Double),
        ("use_pct", QVariant.Double),
        ("snap_m", QVariant.Double),
        ("status", QVariant.String),
    ],
}


def _memory_layer(geometry_type: str, name: str, crs, definitions) -> QgsVectorLayer:
    layer = QgsVectorLayer(geometry_type, name, "memory")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    provider.addAttributes([QgsField(field_name, field_type) for field_name, field_type in definitions])
    layer.updateFields()
    return layer


def _append(layer: QgsVectorLayer, rows: List[Dict], geometries: List[QgsGeometry]) -> None:
    features = []
    for row, geometry in zip(rows, geometries):
        feature = QgsFeature(layer.fields())
        feature.setGeometry(geometry)
        for key, value in row.items():
            feature.setAttribute(key, value)
        features.append(feature)
    if features and not layer.dataProvider().addFeatures(features):
        raise RuntimeError(f"写入结果图层“{layer.name()}”失败。")
    layer.updateExtents()


def _best(distances, node):
    best = (math.inf, None)
    for index, distance_map in enumerate(distances):
        distance = distance_map.get(node, math.inf)
        if distance < best[0]:
            best = (distance, index)
    return best


def _road_rows(result):
    rows, geometries = [], []
    graph = result.graph
    maximum = result.config.max_distance_m
    speed = result.config.speed_mps
    for edge in graph.edges:
        start_distance, start_facility = _best(result.distance_maps, edge.source)
        end_distance, end_facility = _best(result.distance_maps, edge.target)
        near_distance = min(start_distance, end_distance)
        if near_distance > maximum:
            continue
        start = graph.nodes[edge.source]
        end = graph.nodes[edge.target]
        if start_distance <= maximum and end_distance <= maximum:
            output_end = end
        else:
            if start_distance <= end_distance:
                near_point, far_point, owner = start, end, start_facility
            else:
                near_point, far_point, owner = end, start, end_facility
            fraction = max(0.0, min(1.0, (maximum - near_distance) / edge.length))
            if fraction <= 0:
                continue
            output_end = (
                near_point[0] + (far_point[0] - near_point[0]) * fraction,
                near_point[1] + (far_point[1] - near_point[1]) * fraction,
            )
            start = near_point
        if start_distance <= end_distance:
            owner = start_facility
        else:
            owner = end_facility
        shelter_name = result.shelters[owner].name if owner is not None else ""
        geometry = QgsGeometry.fromPolylineXY([QgsPointXY(*start), QgsPointXY(*output_end)])
        rows.append(
            {
                "edge_id": edge.edge_id,
                "road_fid": edge.road_fid,
                "shelter": shelter_name,
                "near_min": near_distance / speed / 60.0,
                "start_min": start_distance / speed / 60.0 if math.isfinite(start_distance) else None,
                "end_min": end_distance / speed / 60.0 if math.isfinite(end_distance) else None,
                "length_m": geometry.length(),
            }
        )
        geometries.append(geometry)
    return rows, geometries


def _demand_rows(result):
    rows, geometries, gap_rows, gap_geometries = [], [], [], []
    for demand, allocation in zip(result.demands, result.allocations):
        facility = (
            result.shelters[allocation.facility_index]
            if allocation.facility_index is not None
            else None
        )
        distance = allocation.distance_m
        row = {
            "demand_id": demand.fid,
            "shelter_id": facility.fid if facility else None,
            "shelter": facility.name if facility else "",
            "time_min": distance / result.config.speed_mps / 60.0 if distance is not None else None,
            "distance_m": distance,
            "weight": demand.weight,
            "status": allocation.status,
            "detail": allocation.detail,
            "snap_m": demand.snap_distance if math.isfinite(demand.snap_distance) else None,
        }
        geometry = QgsGeometry.fromPointXY(QgsPointXY(*demand.point))
        rows.append(row)
        geometries.append(geometry)
        if allocation.status != SERVED:
            gap_rows.append(dict(row))
            gap_geometries.append(geometry)
    return rows, geometries, gap_rows, gap_geometries


def _shelter_rows(result):
    rows, geometries = [], []
    for shelter, stat in zip(result.shelters, result.shelter_stats):
        active = shelter.node is not None
        rows.append(
            {
                "shelter_id": shelter.fid,
                "name": shelter.name,
                "capacity": shelter.capacity,
                "served_n": stat["served_count"],
                "served_w": stat["served_weight"],
                "remaining": stat["remaining"] if active else None,
                "use_pct": stat["utilization"],
                "snap_m": shelter.snap_distance if math.isfinite(shelter.snap_distance) else None,
                "status": "已接入路网" if active else "未接入路网",
            }
        )
        geometries.append(QgsGeometry.fromPointXY(QgsPointXY(*shelter.point)))
    return rows, geometries


def create_result_layers(result, crs) -> Dict[str, QgsVectorLayer]:
    suffix = f"{result.config.threshold_min:g}min"
    roads = _memory_layer("LineString", f"可达路段_{suffix}", crs, FIELDS["roads"])
    demands = _memory_layer("Point", f"需求点可达性_{suffix}", crs, FIELDS["demands"])
    gaps = _memory_layer("Point", f"服务盲区_{suffix}", crs, FIELDS["demands"])
    shelters = _memory_layer("Point", f"避难场所统计_{suffix}", crs, FIELDS["shelters"])

    rows, geometries = _road_rows(result)
    _append(roads, rows, geometries)
    rows, geometries, gap_rows, gap_geometries = _demand_rows(result)
    _append(demands, rows, geometries)
    _append(gaps, gap_rows, gap_geometries)
    rows, geometries = _shelter_rows(result)
    _append(shelters, rows, geometries)

    roads.renderer().setSymbol(
        QgsLineSymbol.createSimple({"color": "#2171b5", "width": "0.9", "capstyle": "round"})
    )
    demands.renderer().setSymbol(
        QgsMarkerSymbol.createSimple(
            {"name": "circle", "color": "#969696", "outline_color": "#ffffff", "size": "2.4"}
        )
    )
    gaps.renderer().setSymbol(
        QgsMarkerSymbol.createSimple(
            {"name": "circle", "color": "#d7301f", "outline_color": "#ffffff", "size": "3.4"}
        )
    )
    shelters.renderer().setSymbol(
        QgsMarkerSymbol.createSimple(
            {"name": "triangle", "color": "#238b45", "outline_color": "#ffffff", "size": "4.2"}
        )
    )
    label_settings = QgsPalLayerSettings()
    label_settings.fieldName = "name"
    text_format = QgsTextFormat()
    text_format.setSize(9)
    label_settings.setFormat(text_format)
    shelters.setLabeling(QgsVectorLayerSimpleLabeling(label_settings))
    shelters.setLabelsEnabled(True)
    return {"roads": roads, "demands": demands, "gaps": gaps, "shelters": shelters}


def add_layers_to_project(layers: Dict[str, QgsVectorLayer], threshold_min: float) -> None:
    project = QgsProject.instance()
    root = project.layerTreeRoot()
    group = root.insertGroup(0, f"避难可达性分析_{threshold_min:g}min")
    for key in ("shelters", "gaps", "demands", "roads"):
        layer = layers[key]
        project.addMapLayer(layer, False)
        group.addLayer(layer)
