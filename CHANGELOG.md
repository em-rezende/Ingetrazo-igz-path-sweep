# Changelog

All notable changes to this extension are documented here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-12-06

First published release, tested with **IngeTrazo 0.6.4.2** on Windows.

### Added

- **Path Sweep** toolbar and **Extensions** menu entry, plus its own
  submenu, registered through `setup(app)`.
- Sweep of circular pipes and polygonal ducts along a single continuous
  chain of edges (open path or closed loop), including groups and
  component instances whose edges form such a path.
- Independent **start** and **end** diameters (outside and inside), with
  smooth interpolation along the path and mitered rings across bends.
- Adjustable cross-section (`3`–`360` segments) and profile rotation
  (`-360°`–`360°`), so square ducts, hex profiles and round pipes share one
  tool.
- Optional inner wall and end caps: annular caps for hollow open paths,
  solid caps for single-walled sweeps.
- Path validation before any geometry is created: branching, disconnected,
  zero-length and single-point selections are rejected with an explanation.
- Group management (`Move path into sweep group`), layer assignment for the
  source edges, and group naming from the sweep diameters
  (`OD=…->… ID=…->…` or `D=…->…`).
- Triangle-count safety cap (`1,000,000`) checked before the mesh is built,
  and one undo step per sweep through `SnapshotImport`.
- Translations in `pt-BR`, `en`, `es`, `de`, `it`, `fr` and `zh`, plus
  theme-aware SVG icons for light and dark palettes.

### Distribution

- `build_zip.py` writes `dist/igz_path_sweep-v1.0.0.zip` (one package
  folder with `__init__.py`) and prints its SHA-256 for the community
  catalog entry in [`catalog/igz_path_sweep.toml`](catalog/igz_path_sweep.toml).
