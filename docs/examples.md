# Examples

Real-world usage examples for geoshift.

---

## 1. City Buildings → PMTiles

Convert a city building footprints dataset:

```bash
geoshift convert city_buildings.geojson \
  -o buildings.pmtiles \
  --min-zoom 10 \
  --max-zoom 18 \
  --simplification 2 \
  --include-attr id \
  --include-attr height \
  --include-attr building_use \
  --filter "area > 50"
```

```python
from geoshift import Vector2PM, Vector2PMConfig

result = Vector2PM().convert(
    "city_buildings.geojson",
    "buildings.pmtiles",
    config=Vector2PMConfig(
        min_zoom=10,
        max_zoom=18,
        simplification=2.0,
        include_attributes=["id", "height", "building_use"],
        attribute_filter="area > 50",
        detect_shared_borders=True,
    ),
)
print(f"✓ {result.feature_count:,} buildings → {result.size_mb:.1f} MB")
```

---

## 2. Road Network from Shapefile

```bash
geoshift convert roads.shp \
  -o roads.pmtiles \
  --min-zoom 8 \
  --max-zoom 16 \
  --layer roads \
  --include-attr name \
  --include-attr highway \
  --include-attr surface
```

---

## 3. Multi-layer GeoPackage

```bash
# Convert a single layer
geoshift convert citydata.gpkg \
  --input-layer parcels \
  -o parcels.pmtiles \
  --max-zoom 17

# List layers first
python -c "
from geoshift.formats import list_layers
from pathlib import Path
print(list_layers(Path('citydata.gpkg')))
"
```

---

## 4. Batch Convert a Whole Directory

```bash
geoshift batch ./shapefiles/ \
  --output ./pmtiles/ \
  --recursive \
  --parallel 6 \
  --max-zoom 16
```

Python equivalent with custom progress reporting:

```python
from geoshift import Vector2PM, Vector2PMConfig

batch = Vector2PM().batch_convert(
    "./shapefiles/",
    "./pmtiles/",
    recursive=True,
    parallel=6,
    config=Vector2PMConfig(max_zoom=16),
)

for r in batch.results:
    status = "✓" if r.success else "✗"
    print(f"{status} {r.output_path.name}: {r.feature_count:,} features, {r.size_mb:.1f} MB")
```

---

## 5. Extract a Neighbourhood Subset

```bash
# Manhattan bounding box
geoshift extract nyc.pmtiles \
  --bbox "-74.02,40.70,-73.93,40.80" \
  --layer buildings \
  -o manhattan_buildings.geojson
```

```python
from geoshift import Extractor

gdf = Extractor().extract(
    "nyc.pmtiles",
    bbox=(-74.02, 40.70, -73.93, 40.80),
    layer="buildings",
    attribute_filter="height > 30",
)
print(f"Found {len(gdf)} tall buildings in Manhattan")
gdf.to_file("manhattan_tall_buildings.geojson", driver="GeoJSON")
```

---

## 6. Inspect Metadata, then Extract Specific Layers

```python
from geoshift import Extractor
from pathlib import Path

ext = Extractor()
meta = ext.metadata("world.pmtiles")

print(f"Zoom range: {meta.min_zoom}–{meta.max_zoom}")
print(f"Bounds: {meta.bounds}")
print(f"Layers ({len(meta.layers)}):")
for layer in meta.layers:
    field_list = ", ".join(layer.fields.keys())
    print(f"  {layer.name}: [{field_list}]")

# Extract the two layers we care about
for layer_name in ["countries", "capitals"]:
    out = Path(f"{layer_name}.geojson")
    ext.extract_layer("world.pmtiles", layer_name, out)
    print(f"Extracted {layer_name} → {out}")
```

---

## 7. Merge Multiple PMTiles

```bash
geoshift merge \
  roads.pmtiles \
  buildings.pmtiles \
  parks.pmtiles \
  -o city_merged.pmtiles
```

```python
from geoshift import merge_pmtiles

merge_pmtiles(
    ["roads.pmtiles", "buildings.pmtiles", "parks.pmtiles"],
    "city_merged.pmtiles",
)
```

---

## 8. Generate Interactive Preview

```bash
geoshift preview city_merged.pmtiles -o map.html --open
```

```python
from geoshift import generate_preview

generate_preview(
    "city_merged.pmtiles",
    "map.html",
    title="City Data Preview",
    pmtiles_url="https://cdn.example.com/city_merged.pmtiles",
)
```

---

## 9. Format Conversion (No Tiling)

```bash
# Shapefile → GeoJSON
geoshift convert-format parcels.shp -o parcels.geojson

# GeoJSON → GeoPackage
geoshift convert-format data.geojson -o data.gpkg
```

```python
from geoshift import Converter

conv = Converter()
conv.to_geojson("parcels.shp", "parcels.geojson")
conv.to_gpkg("roads.geojson", "roads.gpkg", output_layer="roads")
conv.to_shapefile("data.geojson", "data.shp")
```

---

## 10. Validate Before Serving

```bash
# Validate and exit non-zero if invalid
geoshift validate data.pmtiles || echo "INVALID - skipping upload"
```

```python
from geoshift import validate_pmtiles

report = validate_pmtiles("data.pmtiles")
if not report["valid"]:
    for err in report["errors"]:
        print(f"ERROR: {err}")
    raise SystemExit(1)
print(f"Valid PMTiles: {report['size_bytes'] // 1024} KB")
```

---

## 11. Django Management Command Integration

```python
# myapp/management/commands/generate_tiles.py
from django.core.management.base import BaseCommand
from geoshift import Vector2PM, Vector2PMConfig
import tempfile, json

class Command(BaseCommand):
    help = "Export model data to PMTiles"

    def handle(self, *args, **options):
        from myapp.models import Property
        import geopandas as gpd

        # Export queryset → GeoDataFrame → PMTiles
        qs = Property.objects.filter(active=True).select_related()
        # ... build GeoDataFrame from queryset ...

        with tempfile.NamedTemporaryFile(suffix=".geojson", delete=False) as f:
            # gdf.to_file(f.name, driver="GeoJSON")
            pass

        result = Vector2PM().convert(
            f.name,
            "static/tiles/properties.pmtiles",
            config=Vector2PMConfig(min_zoom=5, max_zoom=16),
            show_progress=True,
        )
        self.stdout.write(
            self.style.SUCCESS(f"Generated {result.feature_count:,} features → {result.size_mb:.1f} MB")
        )
```
