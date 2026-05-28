# geoshift

<p align="center">
  <img src="https://img.shields.io/pypi/v/geoshift?color=blue&label=PyPI" alt="PyPI version" />
  <img src="https://img.shields.io/pypi/pyversions/geoshift" alt="Python versions" />
  <img src="https://img.shields.io/github/actions/workflow/status/yourusername/geoshift/ci.yml?branch=main&label=tests" alt="CI" />
  <img src="https://img.shields.io/codecov/c/github/yourusername/geoshift?label=coverage" alt="Coverage" />
  <img src="https://img.shields.io/pypi/l/geoshift" alt="License" />
  <img src="https://img.shields.io/docker/v/ghcr.io/yourusername/geoshift?label=Docker" alt="Docker" />
</p>

<p align="center">
  <b>Universal geo-format converter — any vector format ↔ any other, with full bidirectional PMTiles support</b>
</p>

---

## ✨ Features

### Format conversion matrix

| From \ To | GeoJSON | Shapefile | GeoPackage | KML | GPX | GeoParquet | FlatGeobuf | CSV | TopoJSON | PMTiles |
|-----------|:-------:|:---------:|:----------:|:---:|:---:|:----------:|:----------:|:---:|:--------:|:-------:|
| **GeoJSON**    | –  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Shapefile**  | ✅ | –  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **GeoPackage** | ✅ | ✅ | –  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **KML/KMZ**    | ✅ | ✅ | ✅ | –  | –  | ✅ | ✅ | ✅ | –  | ✅ |
| **GPX**        | ✅ | ✅ | ✅ | –  | –  | ✅ | ✅ | ✅ | –  | ✅ |
| **GeoParquet** | ✅ | ✅ | ✅ | ✅ | –  | –  | ✅ | ✅ | ✅ | ✅ |
| **FlatGeobuf** | ✅ | ✅ | ✅ | ✅ | –  | ✅ | –  | ✅ | ✅ | ✅ |
| **CSV**        | ✅ | ✅ | ✅ | –  | –  | ✅ | ✅ | –  | –  | ✅ |
| **PMTiles**    | ✅ | ✅ | ✅ | ✅ | –  | ✅ | ✅ | ✅ | –  | –  |

- 🔄 **Pure-Python MVT decoder** — extract PMTiles with **zero CLI dependencies** (built-in protobuf parser)
- 📦 **9 input / 9 output formats** — every combination above works out of the box
- 🗺️ **Interactive preview** — HTML map viewer via MapLibre GL + PMTiles JS
- 🔍 **Inspect** — metadata, layer listing, per-layer statistics, field schema
- 🔗 **Merge** — combine multiple PMTiles files
- ✅ **Validate** — integrity checks with actionable error messages
- 📊 **Progress bars** — Rich-powered UI with ETA and speed display
- ⚙️ **Config file** — `~/.geoshift/config.yaml` with env var overrides
- 🐳 **Docker** — multi-arch image (amd64 + arm64) with bundled tippecanoe
- 🐍 **Typed** — full mypy strict mode, PEP 561 py.typed marker

---

## 📦 Installation
```bash
docker pull ghcr.io/yourusername/geoshift:latest
docker run --rm -v $(pwd):/data geoshift convert /data/input.geojson -o /data/output.pmtiles
```

### tippecanoe (required system dependency)

```bash
# Ubuntu / Debian
sudo apt-get install tippecanoe

# macOS
brew install tippecanoe

# From source (all platforms)
git clone https://github.com/felt/tippecanoe && cd tippecanoe && make && sudo make install
```

---

## 🚀 Quick Start

### CLI

```bash
# ── Any vector → PMTiles (requires tippecanoe) ──────────────────────────────
geoshift convert buildings.geojson -o buildings.pmtiles
geoshift convert roads.shp -o roads.pmtiles --min-zoom 8 --max-zoom 16
geoshift convert data.gpkg -o filtered.pmtiles --filter "population > 10000"
geoshift batch ./geodata/ --output ./tiles/ --recursive --parallel 4

# ── PMTiles → any vector format (no CLI needed — pure Python) ───────────────
geoshift extract data.pmtiles -o data.geojson
geoshift extract data.pmtiles -o data.shp
geoshift extract data.pmtiles -o data.gpkg
geoshift extract data.pmtiles -o data.parquet
geoshift extract data.pmtiles -o data.fgb
geoshift extract data.pmtiles -o data.csv
geoshift extract data.pmtiles --layer roads -o roads.kml
geoshift extract data.pmtiles --bbox "-74.1,40.6,-73.7,40.9" -o nyc.geojson

# Extract every layer to separate files
geoshift extract-all data.pmtiles -o ./layers/ --format gpkg
geoshift extract-all data.pmtiles -o ./layers/ --format parquet

# ── Any vector → any vector ─────────────────────────────────────────────────
geoshift transform data.shp      -o data.geojson
geoshift transform data.gpkg     -o data.parquet
geoshift transform data.kml      -o data.fgb
geoshift transform data.csv      -o data.gpkg
geoshift transform data.geojson  -o data.topojson
geoshift transform data.shp      -o data.kml --filter "type == 'highway'"
geoshift transform data.gpkg     -o data.fgb --input-layer buildings

# Batch transform a whole directory
geoshift batch-transform ./shp/ -o ./geojson/ --from-format shp --to-format geojson
geoshift batch-transform ./data/ -o ./parquet/ --from-format gpkg --to-format parquet

# ── Inspection ───────────────────────────────────────────────────────────────
geoshift info data.pmtiles
geoshift info data.pmtiles --json
geoshift layers data.pmtiles
geoshift layers data.gpkg
geoshift stats data.pmtiles --json
geoshift schema data.gpkg --layer buildings
geoshift formats                # list all supported input/output formats

# ── Utilities ────────────────────────────────────────────────────────────────
geoshift preview  data.pmtiles -o preview.html --open
geoshift validate data.pmtiles
geoshift merge roads.pmtiles buildings.pmtiles -o merged.pmtiles
```

### Python API

```python
from geoshift import Vector2PM, Extractor, Converter, convert_format

# ── Any vector → PMTiles ────────────────────────────────────────────────────
v = Vector2PM()
result = v.convert("buildings.geojson", "buildings.pmtiles", max_zoom=16)
print(f"✓ {result.feature_count:,} features, {result.size_mb:.1f} MB")

# ── PMTiles → any vector (pure Python, no pmtiles CLI needed) ───────────────
ext = Extractor()

ext.extract("world.pmtiles", "world.gpkg")
ext.extract("world.pmtiles", "world.parquet")
ext.extract("world.pmtiles", "world.shp",  layer="roads")
ext.extract("world.pmtiles", "world.fgb",  bbox=(-74.1, 40.6, -73.7, 40.9))
ext.extract("world.pmtiles", "world.csv",  layer="cities", limit_features=10_000)

# Extract every layer to its own file
results = ext.extract_all_layers("world.pmtiles", "./layers/", output_format="geojson")

# In-memory GeoDataFrame (no output file)
gdf = ext.extract("data.pmtiles", bbox=(-74.1, 40.6, -73.7, 40.9))

# ── Any vector → any vector ─────────────────────────────────────────────────
# Top-level function
from geoshift import convert_format

summary = convert_format("data.shp",    "data.geojson")
summary = convert_format("data.gpkg",   "data.parquet")
summary = convert_format("data.kml",    "data.fgb")
summary = convert_format("data.csv",    "data.gpkg")
summary = convert_format("data.geojson","data.topojson")
print(summary)   # "GeoJSON → TopoJSON: 5,432 features, 0.8 MB → data.topojson"

# Converter class (typed helpers)
c = Converter()
c.to_geojson("roads.shp",    "roads.geojson")
c.to_gpkg("data.geojson",    "data.gpkg",    output_layer="features")
c.to_parquet("data.gpkg",    "data.parquet")
c.to_flatgeobuf("data.gpkg", "data.fgb")
c.to_kml("data.geojson",     "data.kml")
c.to_csv("data.geojson",     "data.csv")
c.to_topojson("data.gpkg",   "data.topojson")

# Universal .convert() — same as convert_format()
c.convert("data.shp", "data.parquet", attribute_filter="pop > 1000")

# ── Metadata & utilities ─────────────────────────────────────────────────────
meta  = ext.metadata("data.pmtiles")
stats = ext.statistics("data.pmtiles")
layer_names = ext.layers("data.pmtiles")

from geoshift import merge_pmtiles, validate_pmtiles, generate_preview
merge_pmtiles(["roads.pmtiles", "buildings.pmtiles"], "merged.pmtiles")
report = validate_pmtiles("merged.pmtiles")
generate_preview("merged.pmtiles", "preview.html")
```

---

## 📖 Documentation

Full documentation: **https://geoshift.readthedocs.io**

| Page | Description |
|------|-------------|
| [Installation](docs/installation.md) | Detailed install guide for all platforms |
| [Quick Start](docs/quickstart.md) | 5-minute tutorial |
| [Forward Conversion](docs/forward.md) | All vector → PMTiles options |
| [Reverse Extraction](docs/reverse.md) | All PMTiles → vector options |
| [API Reference](docs/api.md) | Full Python API docs |
| [Examples](docs/examples.md) | Real-world usage examples |
| [Performance](docs/performance.md) | Tips for large datasets |
| [Contributing](docs/contributing.md) | Developer guide |

---

## ⚙️ Configuration

```bash
# Set defaults
geoshift config set max_zoom 18
geoshift config set simplification 5.0
geoshift config show

# Or edit ~/.geoshift/config.yaml directly
```

Environment variable overrides:

```bash
export VECTOR2PM_MAX_ZOOM=18
export VECTOR2PM_SIMPLIFICATION=5.0
```

---

## 🐳 Docker

```bash
# Forward conversion
docker run --rm -v $(pwd):/data ghcr.io/yourusername/geoshift:latest \
  convert /data/buildings.geojson -o /data/buildings.pmtiles --max-zoom 16

# Interactive shell
docker run --rm -it -v $(pwd):/data ghcr.io/yourusername/geoshift:latest bash
```

---

## 🧪 Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run all tests
make test

# Run with coverage
make coverage

# Run integration tests (requires tippecanoe)
pytest -m integration -v

# Run performance benchmarks
pytest -m performance --no-cov -v -s

# Lint
make lint

# Format
make format

# Build package
make build
```

---

## 🤝 Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](docs/contributing.md) first.

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes with tests
4. Run `make test lint`
5. Submit a pull request

---

## 📋 Migration Guide

Coming from raw tippecanoe CLI:

```bash
# Before (tippecanoe CLI)
tippecanoe -o output.pmtiles -z 14 -Z 0 input.geojson

# After (geoshift)
geoshift convert input.geojson -o output.pmtiles --max-zoom 14 --min-zoom 0
```

Coming from ogr2ogr:

```bash
# Before
ogr2ogr -f GeoJSON output.geojson input.shp

# After
geoshift convert-format input.shp -o output.geojson
```

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

## 🙏 Acknowledgements

- [tippecanoe](https://github.com/felt/tippecanoe) by Felt / Mapbox
- [PMTiles spec](https://github.com/protomaps/PMTiles) by Protomaps
- [GeoPandas](https://geopandas.org) team
- [MapLibre GL JS](https://maplibre.org) community
