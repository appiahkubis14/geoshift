"""Pytest configuration and shared fixtures for the geoshift test suite."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Fixtures: paths
# ---------------------------------------------------------------------------

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Return the path to the test fixtures directory."""
    return FIXTURES_DIR


@pytest.fixture(scope="session")
def sample_geojson(fixtures_dir: Path) -> Path:
    """Return the path to the sample 10-feature GeoJSON fixture."""
    return fixtures_dir / "sample.geojson"


@pytest.fixture(scope="session")
def sample_gpkg(tmp_path_factory: pytest.TempPathFactory, sample_geojson: Path) -> Path:
    """Create a GeoPackage version of the sample fixture."""
    try:
        import geopandas as gpd

        gdf = gpd.read_file(str(sample_geojson))
        out = tmp_path_factory.mktemp("gpkg") / "sample.gpkg"
        gdf.to_file(str(out), driver="GPKG", layer="sample")
        return out
    except Exception:
        pytest.skip("geopandas not available for GPKG fixture creation")


@pytest.fixture(scope="session")
def sample_shapefile(tmp_path_factory: pytest.TempPathFactory, sample_geojson: Path) -> Path:
    """Create a Shapefile version of the sample fixture."""
    try:
        import geopandas as gpd

        gdf = gpd.read_file(str(sample_geojson))
        # Shapefile has column length limits – truncate long names
        gdf.columns = [c[:10] for c in gdf.columns]
        out_dir = tmp_path_factory.mktemp("shp")
        out = out_dir / "sample.shp"
        gdf.to_file(str(out), driver="ESRI Shapefile")
        return out
    except Exception:
        pytest.skip("geopandas not available for Shapefile fixture creation")


@pytest.fixture
def tmp_output(tmp_path: Path) -> Path:
    """Return a temporary output PMTiles path."""
    return tmp_path / "output.pmtiles"


@pytest.fixture
def tmp_geojson(tmp_path: Path, sample_geojson: Path) -> Path:
    """Copy sample GeoJSON to a writable temp dir."""
    import shutil

    dst = tmp_path / "sample.geojson"
    shutil.copy(sample_geojson, dst)
    return dst


# ---------------------------------------------------------------------------
# Fixtures: GeoDataFrames
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def sample_gdf(sample_geojson: Path) -> "gpd.GeoDataFrame":  # type: ignore[name-defined]
    """Load the sample GeoJSON as a GeoDataFrame."""
    try:
        import geopandas as gpd

        return gpd.read_file(str(sample_geojson))
    except ImportError:
        pytest.skip("geopandas not installed")


@pytest.fixture(scope="session")
def point_gdf() -> "gpd.GeoDataFrame":  # type: ignore[name-defined]
    """A simple 3-point GeoDataFrame."""
    try:
        import geopandas as gpd
        from shapely.geometry import Point

        return gpd.GeoDataFrame(
            {"id": [1, 2, 3], "name": ["A", "B", "C"], "value": [10, 20, 30]},
            geometry=[Point(0, 0), Point(1, 1), Point(2, 2)],
            crs="EPSG:4326",
        )
    except ImportError:
        pytest.skip("geopandas not installed")


@pytest.fixture(scope="session")
def polygon_gdf() -> "gpd.GeoDataFrame":  # type: ignore[name-defined]
    """A 2-polygon GeoDataFrame."""
    try:
        import geopandas as gpd
        from shapely.geometry import Polygon

        return gpd.GeoDataFrame(
            {"id": [1, 2], "area": [100, 200], "name": ["poly_a", "poly_b"]},
            geometry=[
                Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
                Polygon([(2, 2), (3, 2), (3, 3), (2, 3)]),
            ],
            crs="EPSG:4326",
        )
    except ImportError:
        pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# Fixtures: mocking
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_tippecanoe(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Monkeypatch run_command to simulate a successful tippecanoe run."""
    mock = MagicMock()
    mock.return_value.returncode = 0
    mock.return_value.stdout = ""
    mock.return_value.stderr = ""
    monkeypatch.setattr("geoshift.forward.run_command", mock)
    monkeypatch.setattr("geoshift.utils.check_tippecanoe", lambda: "2.17.0")
    return mock


@pytest.fixture
def mock_tippecanoe_fail(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Monkeypatch run_command to simulate a tippecanoe failure."""
    mock = MagicMock()
    mock.return_value.returncode = 1
    mock.return_value.stdout = ""
    mock.return_value.stderr = "tippecanoe: simulated failure"
    monkeypatch.setattr("geoshift.forward.run_command", mock)
    monkeypatch.setattr("geoshift.utils.check_tippecanoe", lambda: "2.17.0")
    return mock


@pytest.fixture
def mock_tippecanoe_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate tippecanoe not installed."""
    from geoshift.exceptions import TippecanoeNotFoundError

    monkeypatch.setattr(
        "geoshift.utils.check_tippecanoe",
        lambda: (_ for _ in ()).throw(TippecanoeNotFoundError()),
    )


# ---------------------------------------------------------------------------
# Fixtures: synthetic PMTiles
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def fake_pmtiles(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create a minimal valid PMTiles v3 header file for parsing tests."""
    import struct

    out = tmp_path_factory.mktemp("pmtiles") / "fake.pmtiles"
    metadata = json.dumps({
        "vector_layers": [
            {"id": "buildings", "minzoom": 8, "maxzoom": 14, "fields": {"name": "String", "height": "Number"}},
            {"id": "roads", "minzoom": 8, "maxzoom": 14, "fields": {"name": "String", "type": "String"}},
        ],
        "attribution": "Test data",
        "description": "Fake PMTiles for testing",
    }).encode()

    import zlib
    compressed_meta = zlib.compress(metadata)

    # PMTiles v3 header layout (127 bytes)
    header = bytearray(512)
    header[0:7] = b"PMTiles"
    header[7] = 3  # spec version

    root_dir_offset = 512
    root_dir_length = 4  # just 0-entry-count placeholder
    metadata_offset = 516
    metadata_length = len(compressed_meta)

    struct.pack_into("<Q", header, 8, root_dir_offset)
    struct.pack_into("<Q", header, 16, metadata_offset)
    struct.pack_into("<Q", header, 24, metadata_length)
    struct.pack_into("<Q", header, 40, 0)  # leaf dirs
    struct.pack_into("<Q", header, 48, 0)
    struct.pack_into("<Q", header, 56, metadata_offset + metadata_length)  # tile data
    struct.pack_into("<Q", header, 64, 0)

    # Zoom / bounds
    header[100] = 8   # min_zoom
    header[101] = 14  # max_zoom
    struct.pack_into("<i", header, 102, int(-74.1 * 10_000_000))  # min_lon
    struct.pack_into("<i", header, 106, int(40.6 * 10_000_000))   # min_lat
    struct.pack_into("<i", header, 110, int(-73.7 * 10_000_000))  # max_lon
    struct.pack_into("<i", header, 114, int(40.9 * 10_000_000))   # max_lat
    header[102 - 2] = 2  # gzip compression

    # Write root directory (0 entries)
    import zlib as zl

    root_dir = zl.compress(struct.pack("<I", 0))

    with open(out, "wb") as fh:
        fh.write(bytes(header))
        fh.write(root_dir)
        fh.write(compressed_meta)

    return out
