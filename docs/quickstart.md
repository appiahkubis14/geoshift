# Quick Start

Get up and running in 5 minutes.

## 1. Install

```bash
pip install geoshift
# Install tippecanoe: brew install tippecanoe (macOS) or sudo apt-get install tippecanoe (Ubuntu)
```

## 2. Convert your first file

```bash
geoshift convert my_data.geojson -o my_data.pmtiles
```

Output:
```
✓ Conversion complete
  Features  : 12,543
  Output    : /data/my_data.pmtiles
  Size      : 4.23 MB
  Time      : 3.14s
  tippecanoe: 2.52.0
```

## 3. Inspect the result

```bash
geoshift info my_data.pmtiles
geoshift layers my_data.pmtiles
```

## 4. Preview in browser

```bash
geoshift preview my_data.pmtiles -o preview.html --open
```

## 5. Extract back to GeoJSON

```bash
geoshift extract my_data.pmtiles -o extracted.geojson
```

---

## Python Quick Start

```python
from geoshift import Vector2PM, Extractor

# Convert
result = Vector2PM().convert("data.geojson", "data.pmtiles", max_zoom=16)
print(f"{result.feature_count:,} features, {result.size_mb:.1f} MB")

# Inspect
meta = Extractor().metadata("data.pmtiles")
for layer in meta.layers:
    print(f"  Layer: {layer.name}")

# Extract
gdf = Extractor().extract("data.pmtiles", bbox=(-74.1, 40.6, -73.7, 40.9))
print(gdf.head())
```

## Next steps

- [Forward Conversion](forward.md) — all conversion options
- [Reverse Extraction](reverse.md) — extract from PMTiles
- [API Reference](api.md) — full Python API
- [Examples](examples.md) — real-world recipes
