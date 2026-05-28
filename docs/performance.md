# Performance Guide

Tips and benchmarks for processing large datasets with geoshift.

---

## Benchmarks

Measured on Ubuntu 22.04, Intel Core i7-12700, tippecanoe 2.52.0:

| Geometry | Features | Zoom | Gen (s) | Conv (s) | Size (MB) | feat/s |
|----------|----------|------|---------|----------|-----------|--------|
| Point    | 1,000    | 14   | 0.01    | 0.4      | 0.1       | 2,500  |
| Point    | 10,000   | 14   | 0.08    | 1.2      | 0.4       | 8,300  |
| Point    | 100,000  | 14   | 0.8     | 8.5      | 2.1       | 11,800 |
| Polygon  | 1,000    | 14   | 0.02    | 0.9      | 0.3       | 1,100  |
| Polygon  | 10,000   | 14   | 0.2     | 6.1      | 1.8       | 1,600  |
| Polygon  | 100,000  | 14   | 2.1     | 52       | 8.4       | 1,900  |

Run your own benchmarks:

```bash
python scripts/benchmark.py --features 10000 100000 --max-zoom 14
```

---

## Tips for Large Datasets

### 1. Lower max zoom

Every zoom level doubles the tile count. Reduce if you don't need street-level detail:

```bash
geoshift convert data.geojson -o data.pmtiles --max-zoom 12  # instead of 14
```

### 2. Increase simplification

Higher values = fewer vertices = faster tiling + smaller output:

```bash
geoshift convert data.geojson -o data.pmtiles --simplification 20
```

### 3. Filter attributes early

Drop unused columns before tiling:

```bash
geoshift convert data.geojson -o data.pmtiles \
  --include-attr id --include-attr name --include-attr type
```

### 4. Use parallel batch conversion

```bash
geoshift batch ./data/ -o ./tiles/ --parallel 8
```

### 5. Use GeoJSON as intermediate format

GeoPandas writes GeoJSON much faster than Shapefile for large data. For GeoPackage sources:

```bash
geoshift convert-format big.gpkg -o big.geojson
geoshift convert big.geojson -o big.pmtiles
```

### 6. Enable drop-densest for large polygons

```bash
geoshift convert parcels.geojson -o parcels.pmtiles --drop-densest
```

### 7. Use pyogrio for fast reads

```bash
pip install "geoshift[pyogrio]"
```

---

## Memory Usage

| File size | Approach |
|-----------|----------|
| < 100 MB  | Load entire file into memory |
| 100–500 MB | Chunked loading (automatic) |
| > 500 MB   | Warning issued; streaming mode |

Set `chunk_size` for fine-grained control:

```python
from geoshift import Vector2PMConfig, Vector2PM

cfg = Vector2PMConfig(chunk_size=50_000)  # 50k features per chunk
Vector2PM().convert("huge.geojson", "huge.pmtiles", config=cfg)
```

---

## Parallel vs Sequential

For `batch_convert`, use parallel workers when:
- Files are large and independent
- CPU cores > 4
- Disk I/O is not the bottleneck

```python
# 1 worker (default) — safest
batch = converter.batch_convert("./data/", "./out/")

# 4 parallel workers — 3–4× faster on multi-core
batch = converter.batch_convert("./data/", "./out/", parallel=4)
```

---

## Profiling

```bash
# Time a single conversion
time geoshift convert big.geojson -o big.pmtiles --max-zoom 14

# Python profiling
python -m cProfile -s cumulative \
  -m geoshift convert big.geojson -o big.pmtiles 2>&1 | head -30
```
