"""Performance benchmarks for geoshift.

Run with: pytest -m performance --no-cov -v
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Generator

import pytest

pytestmark = pytest.mark.performance


# ---------------------------------------------------------------------------
# Fixtures: large synthetic datasets
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def large_geojson(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate a 10,000-feature GeoJSON for benchmark tests."""
    import random

    features = []
    for i in range(10_000):
        lon = random.uniform(-74.5, -73.5)
        lat = random.uniform(40.4, 41.0)
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [lon, lat],
            },
            "properties": {
                "id": i,
                "name": f"Feature {i}",
                "value": random.random() * 1000,
                "category": ["A", "B", "C"][i % 3],
            },
        })

    data = {"type": "FeatureCollection", "features": features}
    out = tmp_path_factory.mktemp("perf") / "large.geojson"
    with open(out, "w") as fh:
        json.dump(data, fh)
    return out


@pytest.fixture(scope="module")
def polygon_geojson(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate a 1,000-polygon GeoJSON for benchmark tests."""
    import random

    features = []
    for i in range(1_000):
        cx = random.uniform(-74.5, -73.5)
        cy = random.uniform(40.4, 41.0)
        size = random.uniform(0.001, 0.005)
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [cx - size, cy - size],
                    [cx + size, cy - size],
                    [cx + size, cy + size],
                    [cx - size, cy + size],
                    [cx - size, cy - size],
                ]],
            },
            "properties": {
                "id": i,
                "area": size * size * 1e8,
                "name": f"Block {i}",
            },
        })

    data = {"type": "FeatureCollection", "features": features}
    out = tmp_path_factory.mktemp("perf") / "polygons.geojson"
    with open(out, "w") as fh:
        json.dump(data, fh)
    return out


# ---------------------------------------------------------------------------
# Benchmark helpers
# ---------------------------------------------------------------------------

class Timer:
    """Context manager for timing code blocks."""

    elapsed: float = 0.0

    def __enter__(self) -> "Timer":
        self._start = time.monotonic()
        return self

    def __exit__(self, *args: object) -> None:
        self.elapsed = time.monotonic() - self._start


# ---------------------------------------------------------------------------
# Benchmarks: GeoJSON reading and preparation
# ---------------------------------------------------------------------------

class TestReadPerformance:
    def test_read_10k_points(self, large_geojson: Path) -> None:
        try:
            import geopandas as gpd

            with Timer() as t:
                gdf = gpd.read_file(str(large_geojson))
            assert len(gdf) == 10_000
            print(f"\n  Read 10k points: {t.elapsed:.3f}s")
            assert t.elapsed < 30.0, f"Reading 10k features took too long: {t.elapsed:.1f}s"
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_read_1k_polygons(self, polygon_geojson: Path) -> None:
        try:
            import geopandas as gpd

            with Timer() as t:
                gdf = gpd.read_file(str(polygon_geojson))
            assert len(gdf) == 1_000
            print(f"\n  Read 1k polygons: {t.elapsed:.3f}s")
            assert t.elapsed < 15.0
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# Benchmarks: attribute filtering
# ---------------------------------------------------------------------------

class TestFilterPerformance:
    def test_filter_10k_features(self, large_geojson: Path) -> None:
        try:
            import geopandas as gpd
            from geoshift.utils import apply_attribute_filter

            gdf = gpd.read_file(str(large_geojson))
            with Timer() as t:
                filtered = apply_attribute_filter(gdf, "value > 500")
            print(f"\n  Filter 10k features: {t.elapsed:.3f}s → {len(filtered)} results")
            assert t.elapsed < 5.0
            assert len(filtered) < len(gdf)
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# Benchmarks: geometry repair
# ---------------------------------------------------------------------------

class TestGeometryRepairPerformance:
    def test_fix_geometries_1k_polygons(self, polygon_geojson: Path) -> None:
        try:
            import geopandas as gpd
            from geoshift.utils import fix_geometries

            gdf = gpd.read_file(str(polygon_geojson))
            with Timer() as t:
                fixed = fix_geometries(gdf)
            print(f"\n  fix_geometries 1k polygons: {t.elapsed:.3f}s")
            assert t.elapsed < 10.0
            assert len(fixed) == len(gdf)
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# Benchmarks: tempfile writing
# ---------------------------------------------------------------------------

class TestTempfilePerformance:
    def test_write_10k_features_to_tempfile(self, large_geojson: Path) -> None:
        import json as _json
        from geoshift.utils import write_geojson_tempfile, safe_unlink

        with open(large_geojson) as fh:
            data = _json.load(fh)
        features = data["features"]

        with Timer() as t:
            path = write_geojson_tempfile(features)
        try:
            assert path.exists()
            print(f"\n  Write 10k features tempfile: {t.elapsed:.3f}s ({path.stat().st_size // 1024} KB)")
            assert t.elapsed < 10.0
        finally:
            safe_unlink(path)


# ---------------------------------------------------------------------------
# Benchmarks: end-to-end conversion (if tippecanoe available)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tippecanoe_available_perf() -> None:
    import shutil
    if not shutil.which("tippecanoe"):
        pytest.skip("tippecanoe not installed")


class TestEndToEndPerformance:
    def test_convert_10k_points_speed(
        self,
        tippecanoe_available_perf: None,
        large_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Vector2PM

        out = tmp_path / "perf_10k.pmtiles"
        with Timer() as t:
            result = Vector2PM().convert(
                large_geojson, out, max_zoom=10, show_progress=False
            )
        print(f"\n  Convert 10k points → PMTiles: {t.elapsed:.1f}s ({result.size_mb:.1f} MB)")
        assert result.success
        assert t.elapsed < 120.0, f"Conversion too slow: {t.elapsed:.0f}s"

    def test_convert_1k_polygons_speed(
        self,
        tippecanoe_available_perf: None,
        polygon_geojson: Path,
        tmp_path: Path,
    ) -> None:
        from geoshift import Vector2PM

        out = tmp_path / "perf_polys.pmtiles"
        with Timer() as t:
            result = Vector2PM().convert(
                polygon_geojson, out, max_zoom=14, show_progress=False
            )
        print(f"\n  Convert 1k polygons → PMTiles: {t.elapsed:.1f}s ({result.size_mb:.1f} MB)")
        assert result.success
        assert t.elapsed < 60.0
