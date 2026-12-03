"""Headless compatibility test for the ShelterReach plugin inside real QGIS.

Run with the QGIS Python interpreter instead of the system interpreter:

    "D:/Program Files/QGIS 3.40.4/bin/python-qgis-ltr.bat" qgis_compat_test.py

The script creates an offscreen QGIS application, loads the plugin through its
classFactory, exercises the real dialog (sample data, default analysis, export)
and then unloads the plugin. It prints a PASS/FAIL line for every check and
exits with a non-zero code when any check fails.
"""

import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

from qgis.core import Qgis, QgsApplication, QgsProject, QgsVectorLayer  # noqa: E402
from qgis.PyQt.QtWidgets import QWidget  # noqa: E402

RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append((name, bool(condition), detail))
    print(f"{'PASS' if condition else 'FAIL'} | {name}{' | ' + detail if detail else ''}")


class _MessageBar:
    def pushMessage(self, *args, **kwargs):
        return None


class _StubIface:
    """Minimal stand-in for qgis.gui.QgisInterface, enough for initGui()."""

    def __init__(self):
        self._window = QWidget()
        self.menu_calls = []

    def mainWindow(self):
        return self._window

    def addToolBarIcon(self, action):
        self.menu_calls.append(("addToolBarIcon", action.objectName()))

    def removeToolBarIcon(self, action):
        self.menu_calls.append(("removeToolBarIcon", action.objectName()))

    def addPluginToVectorMenu(self, menu, action):
        self.menu_calls.append(("addPluginToVectorMenu", menu))

    def removePluginVectorMenu(self, menu, action):
        self.menu_calls.append(("removePluginVectorMenu", menu))

    def messageBar(self):
        return _MessageBar()


def main():
    prefix = os.environ.get("QGIS_PREFIX_PATH")
    if not prefix:
        candidate = Path(sys.executable).resolve().parent.parent / "apps" / "qgis-ltr"
        prefix = str(candidate) if candidate.exists() else ""
    app = QgsApplication([], True)
    if prefix:
        app.setPrefixPath(prefix, True)
    app.initQgis()
    print(f"QGIS version: {Qgis.QGIS_VERSION}")
    print(f"Qt platform: {os.environ.get('QT_QPA_PLATFORM')}")

    workdir = Path(tempfile.mkdtemp(prefix="shelterreach_qgis_"))
    plugin = None
    try:
        import shelter_accessibility

        check("import plugin package", True, shelter_accessibility.__file__)

        iface = _StubIface()
        factory = getattr(shelter_accessibility, "classFactory", None)
        check("classFactory exported", callable(factory))
        plugin = factory(iface)
        check("classFactory returns instance", plugin is not None)

        plugin.initGui()
        check("initGui creates QAction", plugin.action is not None)
        check(
            "initGui registers menu and toolbar",
            ("addToolBarIcon", "shelter_reach_run") in iface.menu_calls
            and ("addPluginToVectorMenu", "ShelterReach") in iface.menu_calls,
            str(iface.menu_calls),
        )

        plugin.run()
        dialog = plugin.dialog
        check("run() opens dialog", dialog is not None and dialog.isVisible())

        dialog.load_demo()
        project_layers = QgsProject.instance().mapLayers()
        check("sample data loaded into project", len(project_layers) == 3, f"{len(project_layers)} layers")
        road_layer = dialog.roads.currentLayer()
        check("road layer selected", isinstance(road_layer, QgsVectorLayer) and road_layer.isValid())
        check("road layer is metric CRS", road_layer.crs().mapUnits() == 0, road_layer.crs().authid())

        output_gpkg = workdir / "result.gpkg"
        dialog.export_check.setChecked(True)
        dialog.output_file.setFilePath(str(output_gpkg))
        dialog.run_analysis()

        summary_text = dialog.summary.toPlainText()
        check("analysis produced summary", "分析完成" in summary_text, summary_text.splitlines()[0] if summary_text else "empty")
        check("served count is 11", "已服务 11" in summary_text)
        check("expected gap statuses reported", "超出时限" in summary_text and "未接入路网" in summary_text)

        added = QgsProject.instance().mapLayers()
        check("result layers added", len(added) == 7, f"{len(added)} layers")
        gaps_layer = next((l for l in added.values() if l.name().startswith("服务盲区")), None)
        check("service gap layer present", gaps_layer is not None and gaps_layer.featureCount() == 3)

        check("GeoPackage exported", output_gpkg.exists(), f"{output_gpkg.stat().st_size if output_gpkg.exists() else 0} bytes")
        summary_csv = output_gpkg.with_name("result_summary.csv")
        parameter_json = output_gpkg.with_name("result_parameters.json")
        check("summary CSV exported", summary_csv.exists())
        check("parameter JSON exported", parameter_json.exists())

        gpkg_layer = QgsVectorLayer(f"{output_gpkg}|layername=service_gaps", "gpkg_check", "ogr")
        check("GeoPackage layer readable", gpkg_layer.isValid() and gpkg_layer.featureCount() == 3)

        dialog.close()
        plugin.unload()
        check("unload removes menu", ("removePluginVectorMenu", "ShelterReach") in iface.menu_calls)
        check("unload clears action", plugin.action is None and plugin.dialog is None)
    except Exception:
        traceback.print_exc()
        check("unexpected exception", False, traceback.format_exc(limit=3))
    finally:
        try:
            QgsProject.instance().removeAllMapLayers()
        except Exception:
            pass
        shutil.rmtree(workdir, ignore_errors=True)
        app.exitQgis()

    failed = [name for name, ok, _ in RESULTS if not ok]
    print("\n" + "=" * 60)
    print(f"checks: {len(RESULTS)} | failed: {len(failed)}")
    if failed:
        print("failed checks: " + ", ".join(failed))
        _finish(1)
    print("ShelterReach QGIS compatibility test: OK")
    _finish(0)


def _finish(code):
    """Exit immediately.

    QGIS on Windows can crash while tearing down Qt objects and the
    QgsApplication during normal interpreter shutdown, which would mask a
    successful run as a segmentation fault. Leaving the process right after
    flushing keeps the exit code meaningful.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
