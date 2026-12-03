"""QGIS plugin factory."""


def classFactory(iface):
    from .plugin import ShelterReachPlugin

    return ShelterReachPlugin(iface)
