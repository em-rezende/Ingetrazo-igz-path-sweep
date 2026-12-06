# Path Sweep

**Path Sweep** is a custom IngeTrazo plugin that generates constant or tapered pipes, tubes, and polygonal ducts along continuous paths of connected edges.

- **Author:** Ezequiel M. Rezende
- **Date:** 2026-12-06
- **Version:** 1.0.0
- **License:** [GPL-3.0-or-later](https://www.gnu.org/licenses/gpl-3.0.html)
  (same as IngeTrazo — see [LICENSE](https://github.com/ingelibre/ingetrazo/blob/main/LICENSE))

![Path Sweep dialog and viewport](screenshots/igz_path_sweep.png)


## Key Features

- **Independent Start & End Diameters:** Configure separate outside and inside diameters for both the start and end of the sweep, with smooth interpolation along open paths and closed loops.
- **Optional Inner Wall & End Caps:** Toggle inner wall generation on or off (`Build inner wall`), automatically disabling inner diameter controls when turned off and generating clean annular end caps for hollow open paths or solid end caps when single-walled.
- **Polygonal Cross-Sections & Rotation:** Choose any number of segments (`3` to `360`), such as `4` for square ducts, `6` for hexagonal profiles, or `24+` for circular pipes, and rotate the cross-section profile by a custom angle (`-360°` to `360°`).
- **Path Validation & Mitered Corners:** Automatically chains connected edges into a continuous path, detects branching or disconnected paths before sweeping, rejects zero-length segments or paths with fewer than two points, and miter-intersects rings across bends.
- **Group & Layer Management:** Optionally encapsulates the generated sweep mesh in a `core.group.Group` registered with the scene (`Move path into sweep group`), removes source edges from the loose mesh when grouped, names the group after the sweep diameters (`OD=...->... ID=...->...` or `D=...->...`), and assigns a target layer to path edges.
- **Safety Limit & Undo Integration:** Estimates triangle count prior to mesh creation against a configurable safety cap (`1,000,000` triangles) and executes geometry changes through viewport scene history (`SnapshotImport`) when available.
- **Localization & Theme-Aware Icons:** Supports internationalization via `i18n/` (`pt-BR`, `en`, `es`, `de`, `it`, `fr`, `zh`) and adapts toolbar/menu icons (`_light.svg` / `.svg`) to light or dark UI palettes.


## Installation

Requires **IngeTrazo 0.6.4.2** (the version this release was tested with).

1. Download [`igz_path_sweep-v1.0.0.zip`](https://github.com/em-rezende/Ingetrazo-igz-path-sweep/releases/latest) from the **Releases** page.
2. In IngeTrazo, open **Extensions ▸ Open plugins folder**
   (Windows: `%APPDATA%\ingetrazo\plugins\`, Linux: `~/.local/share/ingetrazo/plugins/`).
3. Unzip it there, so the plugins folder holds `igz_path_sweep\__init__.py`.
4. Restart IngeTrazo: **Path Sweep** appears in the **Extensions** menu and as a toolbar.

The package ships `__init__.py`, `path_sweep.py`, `i18n/` (`pt-BR`, `en`, `es`, `de`, `it`, `fr`, `zh`) and `icons/` (SVG, theme-aware).

To work on the code, link or copy the `igz_path_sweep/` folder of a checkout into the plugins folder instead. `python build_zip.py` rebuilds the release ZIP into `dist/` and prints its SHA-256.

The entry for the IngeTrazo community catalog is prepared in
[`catalog/igz_path_sweep.toml`](catalog/igz_path_sweep.toml) — see
[`catalog/README.md`](catalog/README.md).


## Usage

1. In the viewport, select a single continuous chain of connected edges (open path or closed loop), or select a group/component instance whose world/mesh edges form such a path. Branching or disconnected edge selections are rejected with an explanatory message.
2. Click **Path Sweep** on the toolbar or plugin menu to open **Path Sweep Parameters**.
3. Configure your sweep parameters:
   - **Start Diameters:** Set **Start outside diameter** and **Start inside diameter** (`0.0` to `1000.0`).
   - **End Diameters:** Set **End outside diameter** and **End inside diameter** (`0.0` to `1000.0`).
   - **Number of segments:** Set the number of sides around the cross-section (`3`–`360`).
   - **Profile rotation angle:** Adjust the angular offset in degrees (`-360°`–`360°`) to align polygon vertices or flat sides as needed (for example, `45°` on a `4`-segment profile).
   - **Build inner wall:** Check to construct an inner bore and annular end caps; uncheck to build only the outer surface and end caps.
   - **Path layer name:** Enter a layer name to assign to the source path edges (default `XCLINE`), or leave blank (`Blank for none`) to skip layer assignment.
   - **Move path into sweep group:** Check to place the generated mesh into a named group registered on the scene and remove the path edges from the loose mesh; uncheck to sweep directly into the active loose mesh.
4. Click **OK** to generate the sweep geometry and review the completion dialog showing how many faces were created.



## Diameter Validation Rules

For each end (**Start** and **End**) when inner wall construction is enabled:

- **Both diameters zero:** Blocked with a warning (`two zero diameters are not allowed!`).
- **Equal outside and inside diameters:** Inside diameter is reset to `0.0` with an informational notice so zero-thickness coincident walls are avoided.
- **Inside diameter greater than outside diameter:** Values are automatically swapped with an informational notice.

When **Build inner wall** is unchecked, the outside diameter must be greater than zero and inner diameters are treated as `0.0`.


## Troubleshooting

- **"Sweep implementation is not loaded."**: Check that `path_sweep.py` is present in the plugin folder and has no syntax or indentation errors.
- **"The selected path either branches or is not continuous!"**: Ensure every vertex along your selection has degree `1` (endpoints of an open path) or `2` (interior vertices or a closed loop), with no T-junctions, disconnected pieces, or gaps.
- **"Path contains zero-length segments."** / **"The path must have at least two points."**: Check that selected edges have non-zero length and form a valid multi-point path.
- **Triangle limit warning**: Reduce **Number of segments** or simplify dense paths when the estimated triangle count exceeds `1,000,000`.