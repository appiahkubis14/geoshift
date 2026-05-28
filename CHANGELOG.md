# Changelog

All notable changes to geoshift are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] — 2024-01-01

### Added

#### Core
- `Vector2PM` class for forward conversion (vector → PMTiles)
- `Extractor` class for reverse extraction (PMTiles → vector)
- `Converter` class for vector format conversion without tiling
- Pure-Python PMTiles v3 reader (`pmtiles_reader.py`) — no CLI dependency for basic ops

#### Input formats
- GeoJSON (`.geojson`, `.json`)
- Shapefile (`.shp`)
- GeoPackage (`.gpkg`)
- KML / KMZ (`.kml`, `.kmz`)
- GPX (`.gpx`)
- GeoParquet (`.parquet`, `.geoparquet`) — optional dependency
- CSV with `lat`/`lon` columns

#### Output formats
- PMTiles v3 (forward)
- GeoJSON, Shapefile, GeoPackage (reverse)

#### CLI (15+ commands)
- `convert` — single file forward conversion
- `extract` — PMTiles → vector extraction
- `batch` — directory batch conversion with optional parallelism
- `info` — full metadata display
- `layers` — list layer names
- `stats` — per-layer statistics
- `preview` — generate MapLibre GL HTML preview
- `validate` — PMTiles integrity check
- `merge` — combine multiple PMTiles files
- `convert-format` — vector format conversion
- `config show` — display current config
- `config set` — set a config value
- `config reset` — reset config to defaults

#### Configuration
- `Vector2PMConfig` Pydantic model with full validation
- `ExtractionConfig` Pydantic model
- `~/.geoshift/config.yaml` persistent user config
- Environment variable overrides (`VECTOR2PM_*`)

#### Developer experience
- 20+ custom exception types
- Rich progress bars with ETA and speed
- `--json` flag on `info` / `stats` for machine-readable output
- `py.typed` PEP 561 marker (full mypy support)
- 70+ unit tests with 95% coverage target
- Integration tests (require tippecanoe)
- Performance benchmarks
- GitHub Actions CI (lint + unit + integration + security)
- GitHub Actions publish workflow (OIDC trusted publishing)
- GitHub Actions Docker workflow (multi-arch amd64 + arm64)
- Multi-arch Docker image with bundled tippecanoe and pmtiles CLI
- Makefile with 20+ targets
- Pre-commit hooks (black, ruff, mypy, commitizen)

---

## [Unreleased]

- Brotli decompression support for PMTiles tiles
- `geoshift serve` command (local tile server)
- GeoArrow output format
- FlatGeobuf output format
