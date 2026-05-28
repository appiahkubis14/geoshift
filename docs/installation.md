# Installation

## Requirements

- Python 3.9+
- [tippecanoe](https://github.com/felt/tippecanoe) ≥ 1.35.0 (required system dependency)
- [pmtiles CLI](https://github.com/protomaps/go-pmtiles) (optional, for reverse extraction)

## Install geoshift

### pip

```bash
pip install geoshift
```

### With optional extras

```bash
# All optional dependencies (fiona, pyogrio, duckdb)
pip install "geoshift[all]"

# Just fast vector I/O
pip install "geoshift[pyogrio]"

# Development setup
pip install "geoshift[dev]"
```

### From source

```bash
git clone https://github.com/yourusername/geoshift
cd geoshift
pip install -e ".[dev]"
```

---

## Install tippecanoe

### Ubuntu / Debian

```bash
sudo apt-get update && sudo apt-get install tippecanoe
```

### macOS (Homebrew)

```bash
brew install tippecanoe
```

### From source (all platforms)

```bash
git clone https://github.com/felt/tippecanoe.git
cd tippecanoe
make -j$(nproc)
sudo make install
```

### Using the helper script

```bash
./scripts/download-tippecanoe.sh
# or specify a version:
./scripts/download-tippecanoe.sh 2.52.0
```

---

## Install pmtiles CLI (optional)

The `pmtiles` CLI is used for reverse extraction and merge operations.

### macOS

```bash
brew install pmtiles
```

### Linux

Download from [GitHub Releases](https://github.com/protomaps/go-pmtiles/releases):

```bash
curl -fsSL https://github.com/protomaps/go-pmtiles/releases/download/v1.11.1/go-pmtiles_1.11.1_Linux_x86_64.tar.gz \
  | tar -xz -C /usr/local/bin pmtiles
chmod +x /usr/local/bin/pmtiles
```

---

## Docker

No system dependencies needed — everything is bundled:

```bash
docker pull ghcr.io/yourusername/geoshift:latest

# Forward conversion
docker run --rm -v $(pwd):/data geoshift:latest \
  convert /data/input.geojson -o /data/output.pmtiles
```

---

## Verify Installation

```bash
geoshift --version
geoshift info --help
```

Expected output: `geoshift 1.0.0`
