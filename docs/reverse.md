# Reverse Extraction (PMTiles → Vector)

Extract vector features from PMTiles files back to GeoJSON, Shapefile, or GeoPackage.

## Supported Output Formats

| Format | Extension |
|--------|-----------|
| GeoJSON | `.geojson` |
| Shapefile | `.shp` |
| GeoPackage | `.gpkg` |

---

## CLI Reference

### `geoshift extract`

```
geoshift extract INPUT -o OUTPUT [OPTIONS]
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--bbox` | str | — | `"xmin,ymin,xmax,ymax"` in WGS84 |
| `--zoom` | int | — | Zoom level to extract tiles from |
| `--layer` | str | — | Single layer to extract |
| `--filter` | str | — | SQL WHERE clause |
| `--simplify` | float | 0 | Simplification tolerance |
| `--limit` | int | — | Maximum features |
| `-q, --quiet` | flag | — | Suppress progress |

### Examples

```bash
# Full extraction to GeoJSON
geoshift extract data.pmtiles -o data.geojson

# Bounding box extraction
geoshift extract data.pmtiles \
  --bbox "-74.1,40.6,-73.7,40.9" \
  -o nyc.geojson

# Specific zoom level + layer
geoshift extract data.pmtiles \
  --zoom 12 \
  --layer roads \
  -o roads_z12.gpkg

# Filter features post-extraction
geoshift extract data.pmtiles \
  --filter "population > 10000" \
  -o big_cities.geojson

# Limit extracted features
geoshift extract data.pmtiles --limit 1000 -o sample.geojson
```

### `geoshift info`

Show full metadata:

```bash
geoshift info data.pmtiles
geoshift info data.pmtiles --json | jq .
```

### `geoshift layers`

List layer names (one per line, scriptable):

```bash
geoshift layers data.pmtiles
# buildings
# roads
# boundaries
```

### `geoshift stats`

Per-layer statistics:

```bash
geoshift stats data.pmtiles
geoshift stats data.pmtiles --json
```

### `geoshift preview`

Generate interactive HTML map:

```bash
geoshift preview data.pmtiles -o preview.html
geoshift preview data.pmtiles -o preview.html --open  # auto-open browser
geoshift preview data.pmtiles --url https://cdn.example.com/data.pmtiles -o embed.html
```

---

## Python API

### `Extractor.extract()`

```python
from geoshift import Extractor

ext = Extractor()

# Returns GeoDataFrame (no output_path)
gdf = ext.extract(
    "data.pmtiles",
    bbox=(-74.1, 40.6, -73.7, 40.9),
    zoom=14,
    layer="buildings",
)
print(gdf.shape, gdf.crs)

# Write to file → returns ExtractionResult
result = ext.extract(
    "data.pmtiles",
    "output.geojson",
    layer="roads",
    attribute_filter="type == 'highway'",
    simplification=0.0001,
)
print(result.feature_count, result.size_bytes)
```

### `Extractor.extract_bbox()`

```python
result = ext.extract_bbox(
    "data.pmtiles",
    bbox=(-74.1, 40.6, -73.7, 40.9),
    output_path="subset.geojson",
)
```

### `Extractor.extract_layer()`

```python
result = ext.extract_layer(
    "data.pmtiles",
    layer_name="buildings",
    output_path="buildings.gpkg",
)
```

### `Extractor.metadata()`

```python
meta = ext.metadata("data.pmtiles")

print(meta.version)       # 3
print(meta.min_zoom)      # 8
print(meta.max_zoom)      # 14
print(meta.bounds)        # (-74.1, 40.6, -73.7, 40.9)
print(meta.format)        # "pbf"
print(meta.attribution)   # "© OpenStreetMap contributors"

for layer in meta.layers:
    print(f"  {layer.name}: zoom {layer.min_zoom}-{layer.max_zoom}")
    print(f"    fields: {layer.fields}")
```

### `Extractor.statistics()`

```python
stats = ext.statistics("data.pmtiles")

for name, info in stats["layers"].items():
    print(f"Layer: {name}")
    print(f"  features: {info['feature_count']:,}")
    print(f"  geometry types: {info['geometry_types']}")
    print(f"  fields: {info['fields']}")
```

### `Extractor.preview()`

```python
features = ext.preview("data.pmtiles", n=3)
for f in features:
    print(f["properties"])
```

---

## How Extraction Works

1. **With `pmtiles` CLI installed**: Uses `pmtiles extract` for full-fidelity extraction
2. **Pure Python fallback**: Reads the PMTiles binary directly with the built-in reader — no CLI needed for basic operations

## Notes

- Extracted features are always in EPSG:4326
- Attribute filter uses pandas query syntax
- Large PMTiles files are read tile-by-tile (streaming)
