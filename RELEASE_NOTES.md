# ShelterReach 1.0.0 Release Notes

## Release identity

- Tag: `v1.0.0`
- Maintainer: ZSQ
- Repository: https://github.com/asdfgg247/shelter-reach
- Release asset: `shelter_accessibility_v1.0.0.zip`
- Declared compatibility: QGIS 3.22–3.x
- Runtime validation target: QGIS 3.40.4

## Initial release

- Road-network construction with endpoint tolerance and connected-component checks.
- Dijkstra shortest-path accessibility with configurable walking speed and time threshold.
- Optional population weights and distance-priority shelter-capacity allocation.
- Service-gap classification: beyond threshold, no path, unlinked, and capacity shortage.
- Styled reachable-road, demand-accessibility, service-gap, and shelter-statistics layers.
- GeoPackage, summary CSV, shelter CSV, and parameter JSON export.
- Fictional offline demonstration data and embedded HTML help.
- Input validation, coordinate transformation, progress display, cancellation, and error logging.

## Demonstration acceptance criteria

Default settings must produce 14 demand points, 11 served points, three service gaps, 78.57% point coverage, and 78.51% population-weight coverage.

## Known limitations

This release supports QGIS 3.x only. Roads are undirected and use uniform speed; topology intersections require shared nodes. Capacity allocation is heuristic rather than globally optimal. The synchronous analyzer is intended for small and medium datasets.

## Verification results

`tests/qgis_compat_test.py` was executed against QGIS 3.40.4 (Windows, Python 3.12, offscreen platform). All 20 checks passed:

| Area | Checks |
|---|---|
| Packaging | package import, `classFactory` export and instantiation |
| GUI lifecycle | `initGui` action creation, Vector menu and toolbar registration, dialog opens, `unload` removes menu and clears references |
| Data | sample layers load, metric CRS accepted, service-gap layer created with 3 features |
| Analysis | summary produced, 11 served demands, beyond-threshold and unlinked statuses reported |
| Export | GeoPackage (4 layers, re-read successfully), summary CSV, parameter JSON |

`tests/test_core.py` (6 pure-Python tests) also passes, and all plugin sources compile under QGIS Python 3.12.

## Publication checklist

- Runtime installation, load, analysis, export, and unload checks on QGIS 3.40.4: **passed (20/20)**.
- Public source repository and issue tracker: `asdfgg247/shelter-reach` — local repository prepared, remote creation pending maintainer authentication.
- GitHub Release: pending.
- QGIS official plugin-repository submission: pending (requires OSGeo ID).
