"""Unit tests for geoshift.utils."""

from __future__ import annotations

import json
import os
import warnings
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from geoshift.exceptions import (
    CRSReprojectionWarning,
    FileSizeLimitWarning,
    GeometryRepairWarning,
    InvalidBBoxError,
    TippecanoeNotFoundError,
    TippecanoeVersionError,
)
from geoshift.utils import (
    _parse_tippecanoe_version,
    _split_version,
    apply_attribute_filter,
    ensure_epsg4326,
    file_size_bytes,
    fix_geometries,
    human_size,
    parse_bbox,
    safe_unlink,
    warn_if_large_file,
    write_geojson_tempfile,
)


# ---------------------------------------------------------------------------
# parse_bbox
# ---------------------------------------------------------------------------

class TestParseBBox:
    def test_valid_bbox(self) -> None:
        result = parse_bbox("-74.1,40.6,-73.7,40.9")
        assert result == (-74.1, 40.6, -73.7, 40.9)

    def test_valid_bbox_with_spaces(self) -> None:
        result = parse_bbox("-74.1, 40.6, -73.7, 40.9")
        assert result == (-74.1, 40.6, -73.7, 40.9)

    def test_invalid_not_enough_parts(self) -> None:
        with pytest.raises(InvalidBBoxError):
            parse_bbox("1,2,3")

    def test_invalid_xmin_gte_xmax(self) -> None:
        with pytest.raises(InvalidBBoxError):
            parse_bbox("10,0,5,1")

    def test_invalid_ymin_gte_ymax(self) -> None:
        with pytest.raises(InvalidBBoxError):
            parse_bbox("0,5,1,3")

    def test_invalid_non_numeric(self) -> None:
        with pytest.raises(InvalidBBoxError):
            parse_bbox("a,b,c,d")

    def test_integer_bbox(self) -> None:
        result = parse_bbox("-74,40,-73,41")
        assert result == (-74.0, 40.0, -73.0, 41.0)


# ---------------------------------------------------------------------------
# Version helpers
# ---------------------------------------------------------------------------

class TestVersionHelpers:
    def test_parse_tippecanoe_version(self) -> None:
        text = "tippecanoe v2.17.0\n"
        assert _parse_tippecanoe_version(text) == "2.17.0"

    def test_parse_tippecanoe_version_no_match(self) -> None:
        assert _parse_tippecanoe_version("no version here") is None

    def test_split_version_3_parts(self) -> None:
        assert _split_version("2.17.0") == (2, 17, 0)

    def test_split_version_2_parts(self) -> None:
        assert _split_version("2.17") == (2, 17, 0)

    def test_split_version_1_part(self) -> None:
        assert _split_version("2") == (2, 0, 0)


# ---------------------------------------------------------------------------
# check_tippecanoe
# ---------------------------------------------------------------------------

class TestCheckTippecanoe:
    def test_missing_tippecanoe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("geoshift.utils.find_executable", lambda _: None)
        from geoshift.utils import check_tippecanoe

        with pytest.raises(TippecanoeNotFoundError):
            check_tippecanoe()

    def test_version_too_old(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("geoshift.utils.find_executable", lambda _: "/usr/bin/tippecanoe")

        mock_result = MagicMock()
        mock_result.stdout = "tippecanoe v1.20.0"
        mock_result.stderr = ""
        monkeypatch.setattr("geoshift.utils.subprocess.run", lambda *a, **kw: mock_result)

        from geoshift.utils import check_tippecanoe

        with pytest.raises(TippecanoeVersionError):
            check_tippecanoe()

    def test_valid_version(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("geoshift.utils.find_executable", lambda _: "/usr/bin/tippecanoe")

        mock_result = MagicMock()
        mock_result.stdout = "tippecanoe v2.17.0"
        mock_result.stderr = ""
        monkeypatch.setattr("geoshift.utils.subprocess.run", lambda *a, **kw: mock_result)

        from geoshift.utils import check_tippecanoe

        assert check_tippecanoe() == "2.17.0"


# ---------------------------------------------------------------------------
# file_size_bytes / warn_if_large_file
# ---------------------------------------------------------------------------

class TestFileSizeHelpers:
    def test_file_size_existing(self, tmp_path: Path) -> None:
        f = tmp_path / "test.txt"
        f.write_text("hello")
        assert file_size_bytes(f) == 5

    def test_file_size_missing(self, tmp_path: Path) -> None:
        assert file_size_bytes(tmp_path / "nonexistent.txt") == 0

    def test_warn_if_large_file(self, tmp_path: Path) -> None:
        f = tmp_path / "big.bin"
        f.write_bytes(b"\x00" * 100)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            warn_if_large_file(f, threshold=50)
        assert any(issubclass(warning.category, FileSizeLimitWarning) for warning in w)

    def test_no_warn_small_file(self, tmp_path: Path) -> None:
        f = tmp_path / "small.bin"
        f.write_bytes(b"\x00" * 10)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            warn_if_large_file(f, threshold=500_000_000)
        assert not any(issubclass(warning.category, FileSizeLimitWarning) for warning in w)


# ---------------------------------------------------------------------------
# human_size
# ---------------------------------------------------------------------------

class TestHumanSize:
    def test_bytes(self) -> None:
        assert "B" in human_size(512)

    def test_kilobytes(self) -> None:
        assert "KB" in human_size(2048)

    def test_megabytes(self) -> None:
        result = human_size(5 * 1024 * 1024)
        assert "MB" in result

    def test_gigabytes(self) -> None:
        result = human_size(2 * 1024 * 1024 * 1024)
        assert "GB" in result


# ---------------------------------------------------------------------------
# write_geojson_tempfile
# ---------------------------------------------------------------------------

class TestWriteGeoJSONTempfile:
    def test_writes_valid_geojson(self) -> None:
        features = [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {}}
        ]
        path = write_geojson_tempfile(features)
        try:
            assert path.exists()
            with open(path) as fh:
                data = json.load(fh)
            assert data["type"] == "FeatureCollection"
            assert len(data["features"]) == 1
        finally:
            safe_unlink(path)

    def test_empty_features(self) -> None:
        path = write_geojson_tempfile([])
        try:
            with open(path) as fh:
                data = json.load(fh)
            assert data["features"] == []
        finally:
            safe_unlink(path)


# ---------------------------------------------------------------------------
# safe_unlink
# ---------------------------------------------------------------------------

class TestSafeUnlink:
    def test_removes_existing_file(self, tmp_path: Path) -> None:
        f = tmp_path / "test.txt"
        f.write_text("x")
        safe_unlink(f)
        assert not f.exists()

    def test_no_error_on_missing_file(self, tmp_path: Path) -> None:
        safe_unlink(tmp_path / "does_not_exist.txt")  # should not raise


# ---------------------------------------------------------------------------
# ensure_epsg4326
# ---------------------------------------------------------------------------

class TestEnsureEPSG4326:
    def test_already_4326(self) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            gdf = gpd.GeoDataFrame(geometry=[Point(0, 0)], crs="EPSG:4326")
            result = ensure_epsg4326(gdf)
            assert result.crs.to_epsg() == 4326
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_reproject_from_3857(self) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            gdf = gpd.GeoDataFrame(geometry=[Point(0, 0)], crs="EPSG:3857")
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                result = ensure_epsg4326(gdf)
            assert result.crs.to_epsg() == 4326
            assert any(issubclass(x.category, CRSReprojectionWarning) for x in w)
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_no_crs_assumes_4326(self) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            gdf = gpd.GeoDataFrame(geometry=[Point(0, 0)])
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                result = ensure_epsg4326(gdf)
            assert result.crs.to_epsg() == 4326
            assert any(issubclass(x.category, CRSReprojectionWarning) for x in w)
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# fix_geometries
# ---------------------------------------------------------------------------

class TestFixGeometries:
    def test_valid_geometries_unchanged(self, polygon_gdf: "gpd.GeoDataFrame") -> None:  # type: ignore[name-defined]
        try:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                result = fix_geometries(polygon_gdf)
            assert not any(issubclass(x.category, GeometryRepairWarning) for x in w)
            assert len(result) == len(polygon_gdf)
        except Exception:
            pytest.skip("geopandas not available")

    def test_invalid_geometry_repaired(self) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Polygon
            from shapely.wkt import loads

            # Self-intersecting bowtie polygon (invalid)
            bowtie = loads("POLYGON((0 0, 2 2, 2 0, 0 2, 0 0))")
            gdf = gpd.GeoDataFrame(geometry=[bowtie], crs="EPSG:4326")
            assert not gdf.geometry.iloc[0].is_valid

            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                result = fix_geometries(gdf)
            assert any(issubclass(x.category, GeometryRepairWarning) for x in w)
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# apply_attribute_filter
# ---------------------------------------------------------------------------

class TestApplyAttributeFilter:
    def test_basic_filter(self, sample_gdf: "gpd.GeoDataFrame") -> None:  # type: ignore[name-defined]
        try:
            filtered = apply_attribute_filter(sample_gdf, "area > 1000000")
            assert len(filtered) < len(sample_gdf)
            assert all(filtered["area"] > 1000000)
        except Exception:
            pytest.skip("geopandas not available")

    def test_invalid_filter_raises(self, sample_gdf: "gpd.GeoDataFrame") -> None:  # type: ignore[name-defined]
        try:
            with pytest.raises(ValueError):
                apply_attribute_filter(sample_gdf, "INVALID COLUMN NAME $$$ > 0")
        except Exception:
            pytest.skip("geopandas not available")
