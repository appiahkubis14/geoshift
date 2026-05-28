# API Reference

Complete Python API documentation for geoshift.

---

## `geoshift.Vector2PM`

Main class for forward conversion.

```python
from geoshift import Vector2PM, Vector2PMConfig

v = Vector2PM(config=Vector2PMConfig(max_zoom=14))
```

### Methods

#### `convert(input_path, output_path, *, ...)`

Convert a single vector file to PMTiles.

| Parameter | Type | Description |
|-----------|------|-------------|
| `input_path` | str \| Path | Source vector file |
| `output_path` | str \| Path | Destination `.pmtiles` file |
| `min_zoom` | int | Override min zoom |
| `max_zoom` | int | Override max zoom |
| `simplification` | float | Simplification factor |
| `attribute_filter` | str | SQL WHERE clause |
| `layer_name` | str | Output layer name |
| `include_attributes` | list[str] | Columns to keep |
| `exclude_attributes` | list[str] | Columns to drop |
| `limit_features` | int | Max features |
| `drop_densest_as_needed` | bool | Drop dense tiles |
| `detect_shared_borders` | bool | Preserve topology |
| `tile_size` | int | 256 or 512 |
| `extra_args` | list[str] | Raw tippecanoe args |
| `config` | Vector2PMConfig | Full config object |
| `show_progress` | bool | Rich progress bar |
| `input_layer` | str | Source layer name |

Returns: `ConversionResult`

#### `batch_convert(input_dir, output_dir, *, ...)`

Convert all matching files in a directory.

| Parameter | Type | Default |
|-----------|------|---------|
| `pattern` | str | `"*.{shp,geojson,gpkg}"` |
| `recursive` | bool | False |
| `parallel` | int | 1 |
| `config` | Vector2PMConfig | default |
| `show_progress` | bool | True |

Returns: `BatchResult`

#### `validate_input(input_path)`

Check a file is readable and return basic stats.

Returns: dict with `format`, `feature_count`, `crs`, `geometry_types`, `has_invalid_geom`

---

## `geoshift.Extractor`

Reverse conversion and inspection.

```python
from geoshift import Extractor
ext = Extractor()
```

### Methods

#### `extract(pmtiles_path, output_path=None, *, ...)`

Extract features from PMTiles.

| Parameter | Type | Description |
|-----------|------|-------------|
| `pmtiles_path` | str \| Path | Source PMTiles file |
| `output_path` | str \| Path \| None | Output file (or None for GeoDataFrame) |
| `bbox` | tuple[float, float, float, float] | WGS84 bbox filter |
| `zoom` | int | Zoom level filter |
| `layer` | str | Single layer to extract |
| `layers` | list[str] | Multiple layers |
| `attribute_filter` | str | pandas query string |
| `include_attributes` | list[str] | Columns to retain |
| `simplification` | float | Post-extraction simplification |
| `limit_features` | int | Feature cap |
| `config` | ExtractionConfig | Full config |
| `show_progress` | bool | Rich progress bar |

Returns: `GeoDataFrame` (when `output_path=None`) or `ExtractionResult`

#### `extract_bbox(pmtiles_path, bbox, output_path, **kwargs)`

Convenience wrapper for bbox extraction. Returns `ExtractionResult`.

#### `extract_layer(pmtiles_path, layer_name, output_path, **kwargs)`

Convenience wrapper for single-layer extraction. Returns `ExtractionResult`.

#### `metadata(pmtiles_path)`

Parse PMTiles header. Returns `PMTilesMetadata`.

#### `statistics(pmtiles_path)`

Per-layer statistics. Returns `dict`.

#### `preview(pmtiles_path, n=5)`

Return first n features as a list of GeoJSON feature dicts.

---

## `geoshift.Converter`

Vector format conversion without tiling.

### Methods

| Method | Description |
|--------|-------------|
| `to_geojson(input, output, layer=None)` | Convert to GeoJSON |
| `to_shapefile(input, output, layer=None)` | Convert to Shapefile |
| `to_gpkg(input, output, layer=None, output_layer=None)` | Convert to GeoPackage |

---

## Module-level functions

### `merge_pmtiles(inputs, output_path, *, overwrite=True)`

Merge multiple PMTiles files. Returns `Path`.

### `validate_pmtiles(path)`

Validate PMTiles integrity. Returns `dict` with `valid`, `errors`, `warnings`, `size_bytes`.

### `generate_preview(pmtiles_path, output_path, *, metadata=None, title=None, pmtiles_url=None)`

Generate HTML map preview. Returns `Path`.

---

## Data Models

### `Vector2PMConfig`

Pydantic model for forward conversion settings.

| Field | Type | Default | Range |
|-------|------|---------|-------|
| `min_zoom` | int | 0 | 0–22 |
| `max_zoom` | int | 14 | 0–22 |
| `simplification` | float | 10.0 | 0–100 |
| `tile_size` | int | 512 | 256 or 512 |
| `drop_densest_as_needed` | bool | True | |
| `detect_shared_borders` | bool | True | |
| `no_tile_compression` | bool | False | |
| `layer_name` | str \| None | None | |
| `attribute_filter` | str \| None | None | |
| `include_attributes` | list[str] | [] | |
| `exclude_attributes` | list[str] | [] | |
| `limit_features` | int \| None | None | ≥ 1 |
| `full_detail` | int | 12 | 1–32 |
| `low_detail` | int | 12 | 1–32 |
| `minimum_detail` | int | 7 | 1–32 |
| `buffer` | int | 5 | 0–64 |
| `extra_args` | list[str] | [] | |
| `chunk_size` | int | 100_000 | ≥ 1000 |

### `ExtractionConfig`

| Field | Type | Default |
|-------|------|---------|
| `bbox` | tuple[float,float,float,float] \| None | None |
| `zoom` | int \| None | None |
| `layers` | list[str] | [] |
| `attribute_filter` | str \| None | None |
| `include_attributes` | list[str] | [] |
| `simplification` | float | 0.0 |
| `limit_features` | int \| None | None |

### `ConversionResult`

| Field | Type |
|-------|------|
| `success` | bool |
| `output_path` | Path |
| `feature_count` | int |
| `size_bytes` | int |
| `size_mb` | float |
| `duration_seconds` | float |
| `warnings` | list[str] |
| `tippecanoe_version` | str |
| `config` | Vector2PMConfig \| None |

### `PMTilesMetadata`

| Field | Type |
|-------|------|
| `version` | int |
| `bounds` | tuple \| None |
| `min_zoom` | int |
| `max_zoom` | int |
| `layers` | list[LayerInfo] |
| `tile_count` | int |
| `format` | str |
| `attribution` | str |
| `description` | str |
| `raw` | dict |

---

## Exceptions

| Exception | Raised when |
|-----------|-------------|
| `Vector2PMError` | Base exception |
| `TippecanoeNotFoundError` | tippecanoe binary not on PATH |
| `TippecanoeVersionError` | tippecanoe version too old |
| `PMTilesNotFoundError` | pmtiles CLI not on PATH |
| `InvalidInputFileError` | Input file missing / unreadable |
| `UnsupportedFormatError` | Unknown file extension |
| `InvalidGeometryError` | Geometry cannot be repaired |
| `ConversionError` | tippecanoe process failed |
| `ExtractionError` | Extraction process failed |
| `InvalidBBoxError` | Malformed bbox string |
| `MergeError` | Merge operation failed |
| `ConfigurationError` | Invalid configuration value |

## Warnings

| Warning | Issued when |
|---------|-------------|
| `FileSizeLimitWarning` | Input > 500 MB |
| `CRSReprojectionWarning` | CRS converted to EPSG:4326 |
| `GeometryRepairWarning` | Invalid geometries auto-repaired |
