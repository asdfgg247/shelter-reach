"""QGIS plugin entry points and menu integration."""

from pathlib import Path

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .plugin_dialog import ShelterReachDialog


class ShelterReachPlugin:
    def __init__(self, iface) -> None:
        self.iface = iface
        self.action = None
        self.dialog = None
        self.menu_name = "ShelterReach"

    def initGui(self) -> None:
        icon_path = Path(__file__).resolve().parent / "icon.svg"
        self.action = QAction(QIcon(str(icon_path)), "避难可达性分析", self.iface.mainWindow())
        self.action.setObjectName("shelter_reach_run")
        self.action.setWhatsThis("计算避难场所步行可达性并识别服务盲区")
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(self.menu_name, self.action)

    def unload(self) -> None:
        if self.action is not None:
            self.iface.removePluginVectorMenu(self.menu_name, self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None
        if self.dialog is not None:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

    def run(self) -> None:
        if self.dialog is None:
            self.dialog = ShelterReachDialog(self.iface)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
