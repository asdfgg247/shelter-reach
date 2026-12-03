"""GeoPackage, CSV and JSON result export."""

import csv
from dataclasses import asdict
import json
from pathlib import Path

from qgis.core import QgsCoordinateTransformContext, QgsVectorFileWriter


SUMMARY_LABELS = {
    "road_nodes": "路网节点数",
    "road_edges": "路网边数",
    "shelter_total": "避难场所总数",
    "shelter_active": "参与分析的避难场所数",
    "demand_total": "需求点总数",
    "served_count": "已服务需求点数",
    "unserved_count": "未服务需求点数",
    "coverage_count_pct": "需求点覆盖率(%)",
    "demand_weight_total": "需求权重合计",
    "served_weight": "已服务需求权重",
    "coverage_weight_pct": "人口/权重覆盖率(%)",
    "average_time_min": "已服务点平均步行时间(min)",
    "maximum_time_min": "已服务点最大步行时间(min)",
    "speed_kmh": "步行速度(km/h)",
    "threshold_min": "可达时间阈值(min)",
    "max_snap_m": "最大捕捉距离(m)",
    "node_tolerance_m": "节点合并容差(m)",
    "capacity_enabled": "是否启用容量约束",
}


def export_results(layers, result, output_path: str):
    path = Path(output_path)
    if path.suffix.lower() != ".gpkg":
        path = path.with_suffix(".gpkg")
    path.parent.mkdir(parents=True, exist_ok=True)
    context = QgsCoordinateTransformContext()
    layer_names = {
        "roads": "reachable_roads",
        "demands": "demand_accessibility",
        "gaps": "service_gaps",
        "shelters": "shelter_statistics",
    }
    for index, key in enumerate(("roads", "demands", "gaps", "shelters")):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.layerName = layer_names[key]
        options.fileEncoding = "UTF-8"
        options.actionOnExistingFile = (
            QgsVectorFileWriter.CreateOrOverwriteFile
            if index == 0
            else QgsVectorFileWriter.CreateOrOverwriteLayer
        )
        outcome = QgsVectorFileWriter.writeAsVectorFormatV3(
            layers[key], str(path), context, options
        )
        if outcome[0] != QgsVectorFileWriter.NoError:
            raise RuntimeError(f"GeoPackage 图层 {layer_names[key]} 导出失败：{outcome[1]}")

    summary_path = path.with_name(f"{path.stem}_summary.csv")
    with summary_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["指标", "数值"])
        for key, label in SUMMARY_LABELS.items():
            writer.writerow([label, result.summary.get(key)])
        for status, count in result.summary.get("status_counts", {}).items():
            writer.writerow([f"{status}数量", count])

    shelter_path = path.with_name(f"{path.stem}_shelters.csv")
    with shelter_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        fields = [field.name() for field in layers["shelters"].fields()]
        writer.writerow(fields)
        for feature in layers["shelters"].getFeatures():
            writer.writerow([feature[field] for field in fields])

    parameter_path = path.with_name(f"{path.stem}_parameters.json")
    with parameter_path.open("w", encoding="utf-8") as handle:
        json.dump(
            {"config": asdict(result.config), "summary": result.summary, "warnings": result.warnings},
            handle,
            ensure_ascii=False,
            indent=2,
        )
    return [path, summary_path, shelter_path, parameter_path]
