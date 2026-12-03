"""Validate and package the installable plugin and complete source project."""

import configparser
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "shelter_accessibility"
DIST = ROOT / "dist"
INSTALL_ZIP = DIST / "shelter_accessibility_v1.0.0.zip"
SOURCE_ZIP = DIST / "ShelterReach_毕业设计完整项目.zip"


def excluded(path: Path) -> bool:
    if ".git" in path.parts or "__pycache__" in path.parts:
        return True
    return path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store"


def validate_metadata() -> None:
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    parser.read(PLUGIN / "metadata.txt", encoding="utf-8")
    required = (
        "name",
        "qgisMinimumVersion",
        "description",
        "about",
        "version",
        "author",
        "email",
        "repository",
    )
    missing = [key for key in required if not parser["general"].get(key, "").strip()]
    if missing:
        raise RuntimeError(f"Missing required metadata: {missing}")
    if parser["general"].get("category") != "Vector":
        raise RuntimeError("Plugin category must be Vector")
    if not (PLUGIN / "__init__.py").is_file():
        raise RuntimeError("Missing __init__.py")
    if (PLUGIN / "icon.png").read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("Invalid PNG icon")
    version = parser["general"].get("version", "").strip()
    if f"v{version}" not in INSTALL_ZIP.name:
        raise RuntimeError("Install ZIP name does not match the metadata version")


def write_install_zip() -> None:
    with zipfile.ZipFile(INSTALL_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(PLUGIN.rglob("*")):
            if path.is_file() and not excluded(path):
                archive.write(path, path.relative_to(ROOT))
    with zipfile.ZipFile(INSTALL_ZIP) as archive:
        names = archive.namelist()
        if not names or any(not name.startswith("shelter_accessibility/") for name in names):
            raise RuntimeError("Install ZIP must contain one plugin top-level directory")
        for mandatory in ("shelter_accessibility/__init__.py", "shelter_accessibility/metadata.txt"):
            if mandatory not in names:
                raise RuntimeError(f"Install ZIP is missing {mandatory}")
        if archive.testzip() is not None:
            raise RuntimeError("Install ZIP CRC validation failed")


def write_source_zip() -> None:
    with zipfile.ZipFile(SOURCE_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file() or excluded(path) or DIST in path.parents:
                continue
            relative = path.relative_to(ROOT)
            archive.write(path, Path(ROOT.name) / relative)
    with zipfile.ZipFile(SOURCE_ZIP) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Source ZIP CRC validation failed")


def main() -> None:
    DIST.mkdir(exist_ok=True)
    validate_metadata()
    write_install_zip()
    write_source_zip()
    with zipfile.ZipFile(INSTALL_ZIP) as archive:
        count = len(archive.namelist())
    print(f"Metadata and package structure: OK")
    print(f"Install package: {INSTALL_ZIP} ({count} files, {INSTALL_ZIP.stat().st_size} bytes)")
    print(f"Source package: {SOURCE_ZIP} ({SOURCE_ZIP.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
