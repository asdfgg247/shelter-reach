"""Dockable dialog-style user interface for the ShelterReach plugin."""

from pathlib import Path
import traceback

from qgis.PyQt.QtCore import QUrl, Qt
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    Qgis,
    QgsMapLayerProxyModel,
    QgsMessageLog,
    QgsCoordinateReferenceSystem,
    QgsProject,
    QgsVectorLayer,
)
from qgis.gui import QgsFieldComboBox, QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtWidgets import QDialog

from .core.analysis import AnalysisCancelled, AnalysisError, AccessibilityEngine
from .core.exporter import export_results
from .core.models import AnalysisConfig
from .core.network import NetworkBuildError
from .core.results import add_layers_to_project, create_result_layers


class ShelterReachDialog(QDialog):
    def __init__(self, iface) -> None:
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.running = False
        self.cancel_requested = False
        self.setWindowTitle("ShelterReach — 避难场所可达性与服务盲区分析")
        self.resize(790, 780)

        root_layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        root_layout.addWidget(scroll)

        intro = QLabel(
            "沿道路网计算步行可达性，识别超出时限、无路径、未接入路网及容量不足的需求点。"
            "道路图层必须使用以米为单位的投影坐标系。"
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.input_group = QGroupBox("1. 输入图层")
        input_form = QFormLayout(self.input_group)
        self.roads = self._layer_combo(QgsMapLayerProxyModel.LineLayer)
        self.shelters = self._layer_combo(QgsMapLayerProxyModel.PointLayer)
        self.demands = self._layer_combo(QgsMapLayerProxyModel.PointLayer)
        input_form.addRow("道路线层 *", self.roads)
        input_form.addRow("避难场所点层 *", self.shelters)
        input_form.addRow("居民需求点层 *", self.demands)
        self.shelter_name = QgsFieldComboBox()
        self.shelter_name.setAllowEmptyFieldName(True)
        self.capacity = QgsFieldComboBox()
        self.capacity.setAllowEmptyFieldName(True)
        self.demand_weight = QgsFieldComboBox()
        self.demand_weight.setAllowEmptyFieldName(True)
        input_form.addRow("场所名称字段", self.shelter_name)
        input_form.addRow("设施容量字段（可选）", self.capacity)
        input_form.addRow("需求人口/权重字段（可选）", self.demand_weight)
        layout.addWidget(self.input_group)

        self.parameter_group = QGroupBox("2. 分析参数")
        parameter_form = QFormLayout(self.parameter_group)
        self.speed = self._spin(0.5, 15.0, 4.8, 1, " km/h")
        self.threshold = self._spin(1.0, 120.0, 15.0, 0, " min")
        self.max_snap = self._spin(0.0, 2000.0, 100.0, 1, " m")
        self.tolerance = self._spin(0.0, 100.0, 0.5, 2, " m")
        parameter_form.addRow("步行速度", self.speed)
        parameter_form.addRow("可达时间阈值", self.threshold)
        parameter_form.addRow("点接入路网最大距离", self.max_snap)
        parameter_form.addRow("道路端点合并容差", self.tolerance)
        layout.addWidget(self.parameter_group)

        self.output_group = QGroupBox("3. 可选导出")
        output_layout = QVBoxLayout(self.output_group)
        self.export_check = QCheckBox("同时导出 GeoPackage、统计 CSV 与参数 JSON")
        self.output_file = QgsFileWidget()
        self.output_file.setStorageMode(QgsFileWidget.SaveFile)
        self.output_file.setFilter("GeoPackage (*.gpkg)")
        self.output_file.setDialogTitle("选择 GeoPackage 输出位置")
        self.output_file.setEnabled(False)
        self.export_check.toggled.connect(self.output_file.setEnabled)
        output_layout.addWidget(self.export_check)
        output_layout.addWidget(self.output_file)
        layout.addWidget(self.output_group)

        self.summary = QPlainTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setPlaceholderText("运行后在此显示覆盖率、步行时间、盲区原因与警告。")
        self.summary.setMinimumHeight(150)
        layout.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        buttons = QHBoxLayout()
        self.demo_button = QPushButton("载入示例数据")
        self.help_button = QPushButton("使用帮助")
        self.run_button = QPushButton("运行分析")
        self.run_button.setDefault(True)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.close_button = QPushButton("关闭")
        buttons.addWidget(self.demo_button)
        buttons.addWidget(self.help_button)
        buttons.addStretch(1)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.close_button)
        root_layout.addLayout(buttons)

        self.demo_button.clicked.connect(self.load_demo)
        self.help_button.clicked.connect(self.open_help)
        self.run_button.clicked.connect(self.run_analysis)
        self.cancel_button.clicked.connect(self.cancel_analysis)
        self.close_button.clicked.connect(self.reject)
        self.shelters.layerChanged.connect(self._sync_shelter_fields)
        self.demands.layerChanged.connect(self._sync_demand_fields)
        self._sync_shelter_fields(self.shelters.currentLayer())
        self._sync_demand_fields(self.demands.currentLayer())

    @staticmethod
    def _layer_combo(layer_filter):
        combo = QgsMapLayerComboBox()
        combo.setFilters(layer_filter)
        combo.setMinimumWidth(330)
        return combo

    @staticmethod
    def _spin(minimum, maximum, value, decimals, suffix):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setValue(value)
        spin.setDecimals(decimals)
        spin.setSuffix(suffix)
        return spin

    @staticmethod
    def _select_field(combo, candidates):
        names = [field.name() for field in combo.fields()]
        for candidate in candidates:
            for name in names:
                if name.lower() == candidate.lower():
                    combo.setField(name)
                    return

    def _sync_shelter_fields(self, layer):
        self.shelter_name.setLayer(layer)
        self.capacity.setLayer(layer)
        if layer:
            self._select_field(self.shelter_name, ("name", "名称", "shelter"))
            self.capacity.setField("")

    def _sync_demand_fields(self, layer):
        self.demand_weight.setLayer(layer)
        if layer:
            self._select_field(self.demand_weight, ("population", "pop", "weight", "人口"))
        else:
            self.demand_weight.setField("")

    def load_demo(self):
        sample_dir = Path(__file__).resolve().parent / "sample_data"
        loaded = {}
        try:
            for key, filename, title in (
                ("roads", "roads.geojson", "示例_道路"),
                ("shelters", "shelters.geojson", "示例_避难场所"),
                ("demands", "demands.geojson", "示例_需求点"),
            ):
                layer = QgsVectorLayer(str(sample_dir / filename), title, "ogr")
                if not layer.isValid():
                    raise AnalysisError(f"示例图层 {filename} 加载失败。")
                layer.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
                QgsProject.instance().addMapLayer(layer)
                loaded[key] = layer
        except Exception as exc:
            QMessageBox.critical(self, "示例加载失败", str(exc))
            return
        self.roads.setLayer(loaded["roads"])
        self.shelters.setLayer(loaded["shelters"])
        self.demands.setLayer(loaded["demands"])
        self.capacity.setField("")
        self.demand_weight.setField("population")
        self.summary.setPlainText(
            "示例数据已载入。默认参数为 4.8 km/h、15 分钟、最大捕捉 100 m。\n"
            "点击“运行分析”可查看已服务、超出时限、无路径和未接入路网等状态。\n"
            "如需演示容量不足，可在设施容量字段中选择 capacity。"
        )

    def open_help(self):
        help_path = Path(__file__).resolve().parent / "help" / "index.html"
        if not help_path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(help_path))):
            QMessageBox.information(self, "使用帮助", f"请打开插件目录中的帮助文件：\n{help_path}")

    def _config(self):
        output_path = self.output_file.filePath().strip()
        return AnalysisConfig(
            speed_kmh=self.speed.value(),
            threshold_min=self.threshold.value(),
            max_snap_m=self.max_snap.value(),
            node_tolerance_m=self.tolerance.value(),
            shelter_name_field=self.shelter_name.currentField(),
            capacity_field=self.capacity.currentField(),
            demand_weight_field=self.demand_weight.currentField(),
            export_gpkg=self.export_check.isChecked(),
            output_path=output_path,
        )

    def _progress(self, value, message):
        self.progress.setValue(value)
        self.progress.setFormat(f"{message} (%p%)")
        QApplication.processEvents()
        if self.cancel_requested:
            raise AnalysisCancelled()

    def _set_running(self, running):
        self.running = running
        self.input_group.setEnabled(not running)
        self.parameter_group.setEnabled(not running)
        self.output_group.setEnabled(not running)
        self.demo_button.setEnabled(not running)
        self.run_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        self.close_button.setEnabled(not running)

    def cancel_analysis(self):
        self.cancel_requested = True
        self.cancel_button.setEnabled(False)
        self.progress.setFormat("正在取消…")

    def _show_summary(self, result):
        data = result.summary
        average = f"{data['average_time_min']:.2f} min" if data["average_time_min"] is not None else "无"
        maximum = f"{data['maximum_time_min']:.2f} min" if data["maximum_time_min"] is not None else "无"
        lines = [
            "分析完成",
            f"路网：{data['road_nodes']} 个节点，{data['road_edges']} 条边",
            f"避难场所：{data['shelter_active']}/{data['shelter_total']} 个参与分析",
            f"需求点：已服务 {data['served_count']}，未服务 {data['unserved_count']}",
            f"需求点覆盖率：{data['coverage_count_pct']:.2f}%",
            f"人口/权重覆盖率：{data['coverage_weight_pct']:.2f}%",
            f"已服务点平均/最大步行时间：{average} / {maximum}",
            "状态统计：" + "；".join(
                f"{key} {value}" for key, value in data["status_counts"].items()
            ),
        ]
        if result.warnings:
            lines.extend(["", "提示："] + [f"- {item}" for item in result.warnings])
        self.summary.setPlainText("\n".join(lines))

    def run_analysis(self):
        road_layer = self.roads.currentLayer()
        shelter_layer = self.shelters.currentLayer()
        demand_layer = self.demands.currentLayer()
        if not all((road_layer, shelter_layer, demand_layer)):
            QMessageBox.warning(self, "输入不完整", "请分别选择道路、避难场所和需求点图层。")
            return
        config = self._config()
        if config.export_gpkg and not config.output_path:
            QMessageBox.warning(self, "缺少输出位置", "请选择 GeoPackage 输出位置，或取消导出。")
            return
        if config.export_gpkg and Path(config.output_path).exists():
            answer = QMessageBox.question(
                self,
                "确认覆盖",
                "输出文件已存在。继续将覆盖该 GeoPackage 及同名统计文件，是否继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return

        self.cancel_requested = False
        self._set_running(True)
        self.summary.clear()
        self.progress.setValue(0)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            engine = AccessibilityEngine(config, self._progress)
            result = engine.run(road_layer, shelter_layer, demand_layer)
            self._progress(85, "正在生成结果图层")
            layers = create_result_layers(result, road_layer.crs())
            add_layers_to_project(layers, config.threshold_min)
            self._show_summary(result)
            if config.export_gpkg:
                self.progress.setValue(95)
                self.progress.setFormat("正在导出文件 (%p%)")
                try:
                    paths = export_results(layers, result, config.output_path)
                    self.summary.appendPlainText(
                        "\n导出文件：\n" + "\n".join(str(path) for path in paths)
                    )
                except Exception as exc:
                    QgsMessageLog.logMessage(
                        traceback.format_exc(), "ShelterReach", Qgis.Critical
                    )
                    self.summary.appendPlainText(f"\n结果图层已保留，但文件导出失败：{exc}")
                    QMessageBox.warning(
                        self,
                        "导出失败",
                        f"分析结果已加载到 QGIS，但文件导出失败：{exc}\n"
                        "请检查目录权限和文件占用情况。",
                    )
            self.progress.setValue(100)
            self.progress.setFormat("分析完成 (%p%)")
            self.iface.messageBar().pushMessage(
                "ShelterReach", "分析完成，结果已添加到 QGIS 图层树。", level=Qgis.Info, duration=5
            )
        except AnalysisCancelled:
            self.summary.setPlainText("分析已取消，未保留本次生成的不完整结果。")
            self.progress.setFormat("已取消")
        except (AnalysisError, NetworkBuildError, ValueError) as exc:
            QMessageBox.warning(self, "无法完成分析", str(exc))
            self.progress.setFormat("输入校验失败")
        except Exception as exc:
            QgsMessageLog.logMessage(
                traceback.format_exc(), "ShelterReach", Qgis.Critical
            )
            QMessageBox.critical(
                self,
                "运行错误",
                f"分析未完成：{exc}\n\n详细堆栈已写入 QGIS 日志（ShelterReach）。",
            )
            self.progress.setFormat("运行错误")
        finally:
            QApplication.restoreOverrideCursor()
            self._set_running(False)
            self.cancel_requested = False

    def reject(self):
        if self.running:
            self.cancel_analysis()
            return
        super().reject()
