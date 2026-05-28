# Forward Conversion (Vector → PMTiles)

Convert any vector dataset to [PMTiles](https://github.com/protomaps/PMTiles) format using tippecanoe.

## Supported Input Formats

| Format | Extension | Notes |
|--------|-----------|-------|
| GeoJSON | `.geojson`, `.json` | Recommended for best performance |
| Shapefile | `.shp` | Companion files (`.dbf`, `.prj`) required |
| GeoPackage | `.gpkg` | Supports multiple layers |
| KML / KMZ | `.kml`, `.kmz` | Google Earth format |
| GPX | `.gpx` | GPS Exchange Format |
| GeoParquet | `.parquet`, `.geoparquet` | Requires `pyarrow` |
| CSV | `.csv` | Must have `lat`/`lon` columns |

---

## CLI Reference

### `geoshift convert`

```
geoshift convert INPUT -o OUTPUT [OPTIONS]
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--min-zoom` | int | 0 | Minimum tile zoom level |
| `--max-zoom` | int | 14 | Maximum tile zoom level |
| `--simplification` | float | 10.0 | Douglas-Peucker factor |
| `--layer` | str | (file stem) | Output layer name |
| `--input-layer` | str | — | Layer to read from multi-layer source |
| `--filter` | str | — | SQL WHERE clause |
| `--include-attr` | str (repeatable) | — | Attributes to retain |
| `--exclude-attr` | str (repeatable) | — | Attributes to drop |
| `--limit` | int | — | Maximum feature count |
| `--tile-size` | 256\|512 | 512 | Tile pixel size |
| `--drop-densest/--no-drop-densest` | bool | True | Drop densest tiles |
| `--shared-borders/--no-shared-borders` | bool | True | Preserve shared borders |
| `--extra-arg` | str (repeatable) | — | Raw tippecanoe args |
| `-q, --quiet` | flag | — | Suppress progress output |

### Examples

```bash
# Basic conversion
geoshift convert data.geojson -o data.pmtiles

# Custom zoom range
geoshift convert roads.shp -o roads.pmtiles --min-zoom 8 --max-zoom 16

# Specific layer from GeoPackage
geoshift convert data.gpkg --input-layer buildings -o buildings.pmtiles

# Feature filtering
geoshift convert parcels.geojson -o large_parcels.pmtiles --filter "area > 10000"

# Attribute selection
geoshift convert points.geojson -o points.pmtiles \
  --include-attr name --include-attr population --include-attr type

# Limit features
geoshift convert huge.geojson -o sample.pmtiles --limit 50000

# Disable simplification for precision work
geoshift convert survey.geojson -o survey.pmtiles --simplification 0

# Pass raw tippecanoe argument
geoshift convert data.geojson -o data.pmtiles --extra-arg "--no-feature-limit"
```

### `geoshift batch`

```
geoshift batch INPUT_DIR --output OUTPUT_DIR [OPTIONS]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--pattern` | `*.{shp,geojson,gpkg}` | Glob pattern |
| `--recursive, -r` | False | Search subdirectories |
| `--parallel, -j` | 1 | Parallel workers |
| `--min-zoom` | 0 | Minimum zoom |
| `--max-zoom` | 14 | Maximum zoom |

```bash
# Batch convert all GeoJSON files
geoshift batch ./geodata/ --output ./tiles/ --pattern "*.geojson"

# Recursive with parallelism
geoshift batch ./geodata/ --output ./tiles/ --recursive --parallel 4

# All supported formats
geoshift batch ./data/ --output ./out/ --pattern "*.{shp,geojson,gpkg}"
```

---

## Python API

### `Vector2PM.convert()`

```python
from geoshift import Vector2PM, Vector2PMConfig

v = Vector2PM()

result = v.convert(
    input_path="buildings.geojson",
    output_path="buildings.pmtiles",
    min_zoom=8,
    max_zoom=16,
    simplification=5.0,
    attribute_filter="height > 10",
    layer_name="buildings",
    include_attributes=["name", "height", "type"],
    tile_size=512,
    show_progress=True,
)

print(result.success)           # True
print(result.feature_count)     # 45231
print(result.size_mb)           # 12.4
print(result.duration_seconds)  # 8.3
print(result.tippecanoe_version) # "2.52.0"
```

### `Vector2PM.batch_convert()`

```python
batch = v.batch_convert(
    input_dir="./geodata/",
    output_dir="./tiles/",
    pattern="*.{shp,geojson,gpkg}",
    recursive=True,
    parallel=4,
)

print(f"{batch.succeeded}/{batch.total} converted in {batch.duration_seconds:.1f}s")
for result in batch.results:
    if not result.success:
        print(f"  FAILED: {result.output_path.name}: {result.warnings}")
```

### `Vector2PMConfig`

Full configuration object:

```python
from geoshift import Vector2PMConfig

cfg = Vector2PMConfig(
    min_zoom=0,
    max_zoom=14,
    simplification=10.0,
    tile_size=512,
    drop_densest_as_needed=True,
    detect_shared_borders=True,
    layer_name="features",
    attribute_filter="status = 'active'",
    include_attributes=["id", "name", "type"],
    exclude_attributes=["internal_notes"],
    limit_features=500_000,
    full_detail=12,
    low_detail=12,
    minimum_detail=7,
    buffer=5,
    extra_args=["--hilbert"],
    chunk_size=100_000,
)
```

---

## Geometry Handling

- **CRS**: Automatically reprojected to EPSG:4326 if needed (warning issued)
- **Invalid geometries**: Auto-repaired with `buffer(0)` (warning issued)
- **Large files**: Streamed in chunks when > 500 MB

---

## Performance Tips

- Use GeoJSON directly (skip intermediate conversion for large files)
- Set `--max-zoom` as low as your use case allows
- Use `--parallel` > 1 for batch operations
- See [Performance Guide](performance.md) for benchmarks
