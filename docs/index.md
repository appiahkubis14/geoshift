# geoshift Documentation

Welcome to the **geoshift** documentation.

geoshift is a production-grade Python package for bidirectional conversion
between vector geodata and [PMTiles](https://github.com/protomaps/PMTiles) format.

## Navigation

| Page | Description |
|------|-------------|
| [Installation](installation.md) | Install geoshift and system dependencies |
| [Quick Start](quickstart.md) | Convert your first file in 5 minutes |
| [Forward Conversion](forward.md) | Vector → PMTiles: all options and examples |
| [Reverse Extraction](reverse.md) | PMTiles → Vector: extract, inspect, preview |
| [API Reference](api.md) | Complete Python API documentation |
| [Examples](examples.md) | Real-world usage recipes |
| [Performance](performance.md) | Benchmarks and optimization tips |
| [Contributing](contributing.md) | Development guide |

## Quick Install

```bash
pip install geoshift
brew install tippecanoe  # macOS (or: sudo apt-get install tippecanoe)
```

## Quick Example

```bash
# Forward
geoshift convert data.geojson -o data.pmtiles --max-zoom 16

# Reverse
geoshift extract data.pmtiles -o extracted.geojson

# Preview
geoshift preview data.pmtiles -o map.html --open
```
