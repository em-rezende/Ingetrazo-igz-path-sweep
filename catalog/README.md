# Catalog entry — `igz_path_sweep`

This folder holds the **draft entry** for the IngeTrazo community catalog
([`ingelibre/ingetrazo-extensions`](https://github.com/ingelibre/ingetrazo-extensions)),
the directory behind **Extensions ▸ Manage extensions…** and
<https://ingetrazo.com/extensiones>.

Nothing here runs: IngeTrazo installs the ZIP published in the GitHub
Release, and this file only tells the manager where it is and what its
SHA-256 is.

## Submitting it (one pull request to `ingetrazo-extensions`)

1. Check that the release exists and the asset name matches `download`:
   `https://github.com/em-rezende/Ingetrazo-igz-path-sweep/releases/download/v1.0.0/igz_path_sweep-v1.0.0.zip`
2. In the catalog repository, add **`extensions/igz_path_sweep.toml`** with
   the content of [`igz_path_sweep.toml`](igz_path_sweep.toml).
3. Add the screenshot as **`screenshots/igz_path_sweep.png`**
   (from [`../screenshots/igz_path_sweep.png`](../screenshots/igz_path_sweep.png);
   PNG, under 600 KB ✓).
4. Use the catalog's
   [pull request template](https://github.com/ingelibre/ingetrazo-extensions/blob/main/.github/pull_request_template.md)
   — `download` must point at the tag `v1.0.0`, never at `main`.
5. Do **not** touch `reviewed.toml`: only maintainers edit it, and the
   entry stays «Community» until a maintainer reads this exact file.

A bot (`tools/catalog.py check`) verifies the fields, the free licence, the
SHA-256, the ZIP shape (one folder with an `__init__.py`) and reads the
Python with `ast` — it never runs it. The same check ran locally against
this entry before it was proposed.

## Releasing a new version

```powershell
python build_zip.py          # writes dist/igz_path_sweep-v<version>.zip + SHA-256
gh release create v<version> dist/igz_path_sweep-v<version>.zip --title "..."
```

Then a new pull request changing `version`, `download` and `sha256` (and,
if you like, a fresh `screenshots/igz_path_sweep.png`).
