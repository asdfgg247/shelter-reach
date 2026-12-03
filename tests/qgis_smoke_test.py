"""Run this file inside the QGIS Python console after installing the plugin."""

from pathlib import Path

from qgis.core import QgsCoordinateReferenceSystem, QgsVectorLayer

import shelter_accessibility
from shelter_accessibility.core.analysis import AccessibilityEngine
from shelter_accessibility.core.models import AnalysisConfig
from shelter_accessibility.core.results import create_result_layers

plugin_dir = Path(shelter_accessibility.__file__).resolve().parent
sample_dir = plugin_dir / "sample_data"
layers = {}
for key, filename in (
    ("roads", "roads.geojson"),
    ("shelters", "shelters.geojson"),
    ("demands", "demands.geojson"),
):
    layer = QgsVectorLayer(str(sample_dir / filename), key, "ogr")
    assert layer.isValid(), f"Cannot load {filename}"
    layer.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    layers[key] = layer

config = AnalysisConfig(demand_weight_field="population")
result = AccessibilityEngine(config).run(layers["roads"], layers["shelters"], layers["demands"])
assert result.summary["demand_total"] == 14
assert result.summary["served_count"] == 11
assert result.summary["unserved_count"] == 3
assert result.summary["road_nodes"] == 73
assert result.summary["road_edges"] == 119
outputs = create_result_layers(result, layers["roads"].crs())
assert outputs["demands"].featureCount() == 14
assert outputs["gaps"].featureCount() == 3
assert outputs["shelters"].featureCount() == 3
assert outputs["roads"].featureCount() > 0
print("ShelterReach QGIS smoke test: OK")
