"""Tests for the any-to-any vector format conversion module."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_gdf(n: int = 3):
    """Return a minimal GeoDataFrame with n point features."""
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import Point

    return gpd.GeoDataFrame(
        {
            "name":  [f"feature_{i}" for i in range(n)],
            "value": list(range(n)),
            "geometry": [Point(float(i), float(i)) for i in range(n)],
        },
        crs="EPSG:4326",
    )


def _make_line_gdf(n: int = 2):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import LineString

    return gpd.GeoDataFrame(
        {"id": list(range(n)), "geometry": [LineString([(i, 0), (i + 1, 1)]) for i in range(n)]},
        crs="EPSG:4326",
    )


# ---------------------------------------------------------------------------
# detect_format
# ---------------------------------------------------------------------------

class TestDetectFormat:
    @pytest.mark.parametrize("filename,expected", [
        ("data.geojson",   "GeoJSON"),
        ("data.json",      "GeoJSON"),
        ("data.shp",       "Shapefile"),
        ("data.gpkg",      "GeoPackage"),
        ("data.kml",       "KML"),
        ("data.kmz",       "KML"),        # KMZ is treated as KML
        ("data.gpx",       "GPX"),
        ("data.parquet",   "GeoParquet"),
        ("data.geoparquet","GeoParquet"),
        ("data.fgb",       "FlatGeobuf"),
        ("data.flatgeobuf","FlatGeobuf"),
        ("data.csv",       "CSV"),
        ("data.topojson",  "TopoJSON"),
    ])
    def test_known_extensions(self, filename: str, expected: str) -> None:
        from geoshift.formats import format_from_ext
        assert format_from_ext(filename) == expected

    def test_unknown_extension_returns_none(self) -> None:
        from geoshift.formats import format_from_ext
        assert format_from_ext("data.xyz") is None

    def test_detect_format_requires_existing_file(self, tmp_path: Path) -> None:
        from geoshift.formats import detect_format
        from geoshift.exceptions import InvalidInputFileError
        with pytest.raises(InvalidInputFileError):
            detect_format(tmp_path / "missing.geojson")

    def test_detect_format_unsupported_ext(self, tmp_path: Path) -> None:
        from geoshift.formats import detect_format
        from geoshift.exceptions import UnsupportedFormatError
        f = tmp_path / "data.xyz"
        f.write_bytes(b"dummy")
        with pytest.raises(UnsupportedFormatError):
            detect_format(f)

    def test_detect_format_real_file(self, tmp_path: Path) -> None:
        from geoshift.formats import detect_format
        f = tmp_path / "data.geojson"
        f.write_text('{"type":"FeatureCollection","features":[]}')
        assert detect_format(f) == "GeoJSON"

    def test_case_insensitive(self) -> None:
        from geoshift.formats import format_from_ext
        assert format_from_ext("data.GeoJSON") == "GeoJSON"
        assert format_from_ext("data.SHP") == "Shapefile"


# ---------------------------------------------------------------------------
# READABLE_FORMATS / WRITABLE_FORMATS completeness
# ---------------------------------------------------------------------------

class TestFormatSets:
    def test_readable_includes_core_formats(self) -> None:
        from geoshift.formats import READABLE_FORMATS
        for fmt in ("GeoJSON", "Shapefile", "GeoPackage", "KML", "GPX", "CSV"):
            assert fmt in READABLE_FORMATS, f"{fmt} not in READABLE_FORMATS"

    def test_writable_includes_new_formats(self) -> None:
        from geoshift.formats import WRITABLE_FORMATS
        for fmt in ("GeoParquet", "FlatGeobuf", "TopoJSON"):
            assert fmt in WRITABLE_FORMATS, f"{fmt} not in WRITABLE_FORMATS"

    def test_extension_map_consistent(self) -> None:
        from geoshift.formats import EXTENSION_TO_FORMAT
        assert ".geojson" in EXTENSION_TO_FORMAT
        assert ".parquet" in EXTENSION_TO_FORMAT
        assert ".fgb" in EXTENSION_TO_FORMAT
        assert ".topojson" in EXTENSION_TO_FORMAT
        assert ".shp" in EXTENSION_TO_FORMAT
        assert ".gpkg" in EXTENSION_TO_FORMAT


# ---------------------------------------------------------------------------
# list_layers
# ---------------------------------------------------------------------------

class TestListLayers:
    def test_geojson_returns_empty(self, tmp_path: Path) -> None:
        from geoshift.formats import list_layers
        f = tmp_path / "data.geojson"
        f.write_text('{"type":"FeatureCollection","features":[]}')
        layers = list_layers(f)
        assert isinstance(layers, list)

    def test_nonexistent_file_raises(self, tmp_path: Path) -> None:
        from geoshift.formats import list_layers
        with pytest.raises(Exception):
            list_layers(tmp_path / "missing.gpkg")


# ---------------------------------------------------------------------------
# read_geodataframe
# ---------------------------------------------------------------------------

class TestReadGeoDataFrame:
    def test_reads_geojson(self, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import read_geodataframe

        f = tmp_path / "data.geojson"
        gdf_in = _make_gdf(3)
        gdf_in.to_file(f, driver="GeoJSON")

        gdf_out = read_geodataframe(f)
        assert len(gdf_out) == 3

    def test_reads_gpkg(self, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import read_geodataframe

        f = tmp_path / "data.gpkg"
        gdf_in = _make_gdf(2)
        gdf_in.to_file(f, driver="GPKG", layer="test_layer")

        gdf_out = read_geodataframe(f, layer="test_layer")
        assert len(gdf_out) == 2

    def test_chunk_size_truncates(self, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import read_geodataframe

        f = tmp_path / "data.geojson"
        gdf_in = _make_gdf(10)
        gdf_in.to_file(f, driver="GeoJSON")

        gdf_out = read_geodataframe(f, chunk_size=1)
        # chunk_size=1 means only schema/first row needed (used by schema cmd)
        assert len(gdf_out) >= 1


# ---------------------------------------------------------------------------
# ConversionSummary dataclass
# ---------------------------------------------------------------------------

class TestConversionSummary:
    def test_str_repr(self, tmp_path: Path) -> None:
        from geoshift.formats import ConversionSummary
        s = ConversionSummary(
            input_path=tmp_path / "a.shp",
            output_path=tmp_path / "b.geojson",
            input_format="Shapefile",
            output_format="GeoJSON",
            input_features=100,
            output_features=100,
            size_mb=0.05,
            duration_seconds=0.3,
        )
        text = str(s)
        assert "Shapefile" in text
        assert "GeoJSON" in text
        assert "100" in text

    def test_feature_filter_reported(self, tmp_path: Path) -> None:
        from geoshift.formats import ConversionSummary
        s = ConversionSummary(
            input_path=tmp_path / "a.shp",
            output_path=tmp_path / "b.geojson",
            input_format="Shapefile",
            output_format="GeoJSON",
            input_features=200,
            output_features=50,  # filtered
            size_mb=0.02,
            duration_seconds=0.1,
        )
        assert s.output_features == 50
        assert s.input_features == 200


# ---------------------------------------------------------------------------
# convert_format — mocked write
# ---------------------------------------------------------------------------

class TestConvertFormatMocked:
    """Tests that exercise convert_format() logic with mocked I/O."""

    def _patch_io(self, gdf, monkeypatch: pytest.MonkeyPatch) -> None:
        """Patch read_geodataframe and write_geodataframe to avoid real disk ops."""
        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: gdf)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", lambda gdf, path, fmt, **kw: None)

    def test_geojson_to_shapefile(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(5)
        self._patch_io(gdf, monkeypatch)

        summary = convert_format(
            tmp_path / "a.geojson",
            tmp_path / "b.shp",
        )
        assert summary.input_format == "GeoJSON"
        assert summary.output_format == "Shapefile"
        assert summary.output_features == 5

    def test_gpkg_to_parquet(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(3)
        self._patch_io(gdf, monkeypatch)

        summary = convert_format(
            tmp_path / "a.gpkg",
            tmp_path / "b.parquet",
        )
        assert summary.input_format == "GeoPackage"
        assert summary.output_format == "GeoParquet"

    def test_shp_to_flatgeobuf(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(4)
        self._patch_io(gdf, monkeypatch)

        summary = convert_format(
            tmp_path / "a.shp",
            tmp_path / "b.fgb",
        )
        assert summary.output_format == "FlatGeobuf"

    def test_geojson_to_topojson(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(2)
        self._patch_io(gdf, monkeypatch)

        summary = convert_format(
            tmp_path / "a.geojson",
            tmp_path / "b.topojson",
        )
        assert summary.output_format == "TopoJSON"

    def test_attribute_filter_reduces_features(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(10)  # values 0..9
        self._patch_io(gdf, monkeypatch)

        summary = convert_format(
            tmp_path / "a.geojson",
            tmp_path / "b.shp",
            attribute_filter="value >= 5",
        )
        assert summary.output_features == 5

    def test_include_attributes_drops_columns(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(3)  # columns: name, value, geometry
        captured: list = []

        def fake_write(gdf_out, path, fmt, **kw):
            captured.append(list(gdf_out.columns))

        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: gdf)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", fake_write)

        convert_format(
            tmp_path / "a.geojson",
            tmp_path / "b.shp",
            include_attributes=["name"],
        )
        assert "value" not in captured[0]
        assert "name" in captured[0]

    def test_bbox_filter_forwarded_to_reader(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """bbox should be forwarded to read_geodataframe (filtering is its responsibility)."""
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format
        from shapely.geometry import Point

        gdf = gpd.GeoDataFrame(
            {"id": list(range(3)), "geometry": [Point(float(i), float(i)) for i in range(3)]},
            crs="EPSG:4326",
        )
        calls: list[dict] = []

        def fake_read(path, layer=None, bbox=None, **kw):
            calls.append({"bbox": bbox})
            return gdf

        monkeypatch.setattr("geoshift.formats.read_geodataframe", fake_read)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", lambda *a, **kw: None)

        convert_format(
            tmp_path / "a.geojson",
            tmp_path / "b.shp",
            bbox=(0.0, 0.0, 2.5, 2.5),
        )
        assert calls[0]["bbox"] == (0.0, 0.0, 2.5, 2.5)

    def test_reproject_to_wgs84(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(2).to_crs("EPSG:3857")  # projected CRS
        captured: list = []

        def fake_write(gdf_out, path, fmt, **kw):
            captured.append(gdf_out.crs)

        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: gdf)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", fake_write)

        convert_format(
            tmp_path / "a.gpkg",
            tmp_path / "b.geojson",
            reproject_to_wgs84=True,
        )
        assert captured[0].to_epsg() == 4326

    def test_no_reproject_preserves_crs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        gdf = _make_gdf(2).to_crs("EPSG:3857")
        captured: list = []

        def fake_write(gdf_out, path, fmt, **kw):
            captured.append(gdf_out.crs)

        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: gdf)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", fake_write)

        convert_format(
            tmp_path / "a.gpkg",
            tmp_path / "b.geojson",
            reproject_to_wgs84=False,
        )
        assert captured[0].to_epsg() == 3857

    def test_duration_recorded(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        self._patch_io(_make_gdf(1), monkeypatch)
        summary = convert_format(tmp_path / "a.geojson", tmp_path / "b.shp")
        assert summary.duration_seconds >= 0

    def test_unsupported_output_format_raises(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format
        from geoshift.exceptions import UnsupportedFormatError

        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: _make_gdf(1))

        with pytest.raises(UnsupportedFormatError):
            convert_format(tmp_path / "a.geojson", tmp_path / "b.xyz")

    def test_input_layer_forwarded(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        calls: list[dict] = []

        def fake_read(path, layer=None, **kw):
            calls.append({"layer": layer})
            return _make_gdf(1)

        monkeypatch.setattr("geoshift.formats.read_geodataframe", fake_read)
        monkeypatch.setattr("geoshift.formats.write_geodataframe", lambda *a, **kw: None)

        convert_format(tmp_path / "a.gpkg", tmp_path / "b.geojson", input_layer="roads")
        assert calls[0]["layer"] == "roads"

    def test_output_layer_forwarded(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        calls: list[dict] = []

        def fake_write(gdf_out, path, fmt, layer=None, **kw):
            calls.append({"layer": layer})

        monkeypatch.setattr("geoshift.formats.read_geodataframe", lambda *a, **kw: _make_gdf(1))
        monkeypatch.setattr("geoshift.formats.write_geodataframe", fake_write)

        convert_format(tmp_path / "a.geojson", tmp_path / "b.gpkg", output_layer="buildings")
        assert calls[0]["layer"] == "buildings"


# ---------------------------------------------------------------------------
# convert_format — real round-trip tests
# ---------------------------------------------------------------------------

class TestConvertFormatRealIO:
    """Integration-style tests that use real geopandas I/O.
    Skipped if geopandas or the target driver is not installed.
    """

    @pytest.fixture()
    def geojson_file(self, tmp_path: Path) -> Path:
        gpd = pytest.importorskip("geopandas")
        gdf = _make_gdf(5)
        f = tmp_path / "input.geojson"
        gdf.to_file(f, driver="GeoJSON")
        return f

    def test_geojson_roundtrip_to_gpkg(self, geojson_file: Path, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        out = tmp_path / "out.gpkg"
        summary = convert_format(geojson_file, out)
        assert out.exists()
        assert summary.output_features == 5

        restored = gpd.read_file(out)
        assert len(restored) == 5

    def test_geojson_roundtrip_to_shapefile(self, geojson_file: Path, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format

        out = tmp_path / "out.shp"
        summary = convert_format(geojson_file, out)
        assert out.exists()
        assert summary.output_features == 5

    def test_geojson_to_csv_with_lon_lat(self, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format
        import pandas as pd

        # Write a point GeoJSON
        f = tmp_path / "pts.geojson"
        gdf = _make_gdf(3)
        gdf.to_file(f, driver="GeoJSON")

        out = tmp_path / "pts.csv"
        convert_format(f, out)
        assert out.exists()
        df = pd.read_csv(out)
        # CSV output should contain latitude/longitude or x/y
        col_lower = [c.lower() for c in df.columns]
        assert any(k in col_lower for k in ("lon", "lng", "longitude", "x"))

    def test_gpkg_to_geojson(self, tmp_path: Path) -> None:
        gpd = pytest.importorskip("geopandas")
        from geoshift.formats import convert_format
        import json as _json

        gpkg = tmp_path / "data.gpkg"
        gdf = _make_gdf(4)
        gdf.to_file(gpkg, driver="GPKG", layer="pts")

        out = tmp_path / "data.geojson"
        convert_format(gpkg, out, input_layer="pts")
        assert out.exists()
        fc = _json.loads(out.read_text())
        assert fc["type"] == "FeatureCollection"
        assert len(fc["features"]) == 4
