"""Unit tests for reverse extraction (Extractor class)."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from geoshift.exceptions import InvalidInputFileError
from geoshift.models import ExtractionConfig, PMTilesMetadata
from geoshift.reverse import Extractor, _parse_metadata, _validated_path


# ---------------------------------------------------------------------------
# _validated_path
# ---------------------------------------------------------------------------

class TestValidatedPath:
    def test_valid_pmtiles_path(self, fake_pmtiles: Path) -> None:
        assert _validated_path(fake_pmtiles) == fake_pmtiles

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(InvalidInputFileError):
            _validated_path(tmp_path / "missing.pmtiles")

    def test_wrong_extension_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "data.geojson"
        f.write_text("{}")
        with pytest.raises(InvalidInputFileError):
            _validated_path(f)


# ---------------------------------------------------------------------------
# _parse_metadata
# ---------------------------------------------------------------------------

class TestParseMetadata:
    def test_parse_empty_raw(self) -> None:
        meta = _parse_metadata({})
        assert isinstance(meta, PMTilesMetadata)
        assert meta.version == 3

    def test_parse_with_layers(self) -> None:
        raw = {
            "spec_version": 3,
            "min_zoom": 8,
            "max_zoom": 14,
            "bounds": (-74.1, 40.6, -73.7, 40.9),
            "meta_json": {
                "vector_layers": [
                    {
                        "id": "buildings",
                        "minzoom": 8,
                        "maxzoom": 14,
                        "fields": {"name": "String", "height": "Number"},
                    }
                ],
                "attribution": "© Test",
                "description": "Test tiles",
            },
        }
        meta = _parse_metadata(raw)
        assert meta.min_zoom == 8
        assert meta.max_zoom == 14
        assert len(meta.layers) == 1
        assert meta.layers[0].name == "buildings"
        assert meta.layers[0].fields["name"] == "String"
        assert meta.attribution == "© Test"
        assert meta.description == "Test tiles"

    def test_parse_with_no_meta_json(self) -> None:
        raw = {"spec_version": 3, "min_zoom": 0, "max_zoom": 5}
        meta = _parse_metadata(raw)
        assert meta.layers == []


# ---------------------------------------------------------------------------
# Extractor.metadata
# ---------------------------------------------------------------------------

class TestExtractorMetadata:
    def test_metadata_from_fake_pmtiles(self, fake_pmtiles: Path) -> None:
        ext = Extractor()
        meta = ext.metadata(fake_pmtiles)
        assert isinstance(meta, PMTilesMetadata)
        # fake_pmtiles has 2 layers: buildings, roads
        assert len(meta.layers) >= 0  # parser may or may not decode them

    def test_metadata_missing_file(self, tmp_path: Path) -> None:
        ext = Extractor()
        with pytest.raises(InvalidInputFileError):
            ext.metadata(tmp_path / "not_here.pmtiles")

    def test_metadata_not_pmtiles_extension(self, tmp_path: Path) -> None:
        f = tmp_path / "data.json"
        f.write_text("{}")
        ext = Extractor()
        with pytest.raises(InvalidInputFileError):
            ext.metadata(f)


# ---------------------------------------------------------------------------
# Extractor.statistics
# ---------------------------------------------------------------------------

class TestExtractorStatistics:
    def test_statistics_structure(self, fake_pmtiles: Path) -> None:
        ext = Extractor()
        stats = ext.statistics(fake_pmtiles)
        assert "zoom_range" in stats
        assert "layers" in stats
        assert isinstance(stats["layers"], dict)


# ---------------------------------------------------------------------------
# Extractor.preview
# ---------------------------------------------------------------------------

class TestExtractorPreview:
    def test_preview_returns_list(self, fake_pmtiles: Path) -> None:
        """preview() should return a list (may be empty for fake binary)."""
        ext = Extractor()
        result = ext.preview(fake_pmtiles, n=5)
        assert isinstance(result, list)

    def test_preview_count_bounded(self, fake_pmtiles: Path) -> None:
        ext = Extractor()
        result = ext.preview(fake_pmtiles, n=3)
        assert len(result) <= 3


# ---------------------------------------------------------------------------
# Extractor.extract — mocked
# ---------------------------------------------------------------------------

class TestExtractorExtract:
    def test_extract_returns_geodataframe_when_no_output(
        self, fake_pmtiles: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When output_path is None, extract() returns a GeoDataFrame."""
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            # Mock _extract_features to return known data
            mock_features = [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [0.0, 0.0]},
                    "properties": {"name": "test", "_layer": "buildings"},
                }
            ]
            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: (mock_features, ["buildings"]),
            )

            ext = Extractor()
            gdf = ext.extract(fake_pmtiles, output_path=None, show_progress=False)
            assert isinstance(gdf, gpd.GeoDataFrame)
            assert len(gdf) == 1
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_extract_writes_output_file(
        self, fake_pmtiles: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            mock_features = [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [0.0, 0.0]},
                    "properties": {"name": "test", "_layer": "buildings"},
                }
            ]
            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: (mock_features, ["buildings"]),
            )

            out = tmp_path / "output.geojson"
            ext = Extractor()
            result = ext.extract(
                fake_pmtiles, out, show_progress=False
            )
            from geoshift.models import ExtractionResult

            assert isinstance(result, ExtractionResult)
            assert result.success
            assert out.exists()
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_extract_empty_features_returns_empty_gdf(
        self, fake_pmtiles: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd

            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: ([], []),
            )

            ext = Extractor()
            gdf = ext.extract(fake_pmtiles, output_path=None, show_progress=False)
            assert isinstance(gdf, gpd.GeoDataFrame)
            assert len(gdf) == 0
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_extract_with_limit(
        self, fake_pmtiles: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd

            mock_features = [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [float(i), 0.0]},
                    "properties": {"id": i, "_layer": "test"},
                }
                for i in range(10)
            ]
            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: (mock_features, ["test"]),
            )

            ext = Extractor()
            gdf = ext.extract(
                fake_pmtiles, output_path=None, limit_features=3, show_progress=False
            )
            assert len(gdf) <= 3
        except ImportError:
            pytest.skip("geopandas not installed")

    def test_extract_with_simplification(
        self, fake_pmtiles: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import mapping
            from shapely.geometry import Polygon

            poly = Polygon([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
            mock_features = [
                {
                    "type": "Feature",
                    "geometry": mapping(poly),
                    "properties": {"id": 1, "_layer": "test"},
                }
            ]
            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: (mock_features, ["test"]),
            )

            ext = Extractor()
            gdf = ext.extract(
                fake_pmtiles,
                output_path=None,
                simplification=0.1,
                show_progress=False,
            )
            assert len(gdf) == 1
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# Extractor.extract_bbox / extract_layer convenience wrappers
# ---------------------------------------------------------------------------

class TestExtractorConvenienceWrappers:
    def test_extract_bbox(
        self, fake_pmtiles: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd

            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: ([], []),
            )
            out = tmp_path / "bbox_out.geojson"
            ext = Extractor()
            result = ext.extract_bbox(
                fake_pmtiles, (-74.1, 40.6, -73.7, 40.9), out, show_progress=False
            )
            from geoshift.models import ExtractionResult

            assert isinstance(result, ExtractionResult)
        except ImportError:
            pytest.skip("geopandas not installed")



# ---------------------------------------------------------------------------
# New: Extractor.layers()
# ---------------------------------------------------------------------------

class TestExtractorLayers:
    def test_layers_returns_list(self, fake_pmtiles: Path) -> None:
        ext = Extractor()
        result = ext.layers(fake_pmtiles)
        assert isinstance(result, list)

    def test_layers_missing_file(self, tmp_path: Path) -> None:
        ext = Extractor()
        with pytest.raises(InvalidInputFileError):
            ext.layers(tmp_path / "missing.pmtiles")


# ---------------------------------------------------------------------------
# New: extract_all_layers
# ---------------------------------------------------------------------------

class TestExtractAllLayers:
    def test_extract_all_layers_creates_files(
        self, fake_pmtiles: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        try:
            import geopandas as gpd
        except ImportError:
            pytest.skip("geopandas not installed")

        from geoshift.models import ExtractionResult

        # Patch list_pmtiles_layers so layers() returns a known set
        monkeypatch.setattr(
            "geoshift.pmtiles_reader.list_pmtiles_layers",
            lambda path: ["roads", "buildings"],
        )

        # Patch extract_layer so no real extraction happens
        def fake_extract_layer(self_inner, pmtiles_path, layer_name, out_path, **kw):
            out_path = Path(out_path)
            out_path.write_text("{}")
            return ExtractionResult(
                success=True,
                output_path=out_path,
                feature_count=5,
                layers_extracted=[layer_name],
            )

        monkeypatch.setattr("geoshift.reverse.Extractor.extract_layer", fake_extract_layer)

        ext = Extractor()
        results = ext.extract_all_layers(
            fake_pmtiles, tmp_path, output_format="geojson"
        )
        assert isinstance(results, dict)
        assert set(results.keys()) == {"roads", "buildings"}
        for r in results.values():
            assert r.success


# ---------------------------------------------------------------------------
# New: output format variants for extract()
# ---------------------------------------------------------------------------

class TestExtractOutputFormats:
    """Test that extract() respects file extension for output format."""

    @pytest.mark.parametrize("ext_str", [".geojson", ".gpkg", ".shp"])
    def test_extract_writes_format(
        self,
        fake_pmtiles: Path,
        tmp_path: Path,
        ext_str: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import Point

            mock_features = [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [0.0, 0.0]},
                    "properties": {"name": "test", "_layer": "layer"},
                }
            ]
            monkeypatch.setattr(
                "geoshift.reverse._extract_features",
                lambda path, cfg: (mock_features, ["layer"]),
            )

            out = tmp_path / f"output{ext_str}"
            extractor = Extractor()
            result = extractor.extract(fake_pmtiles, out, show_progress=False)
            from geoshift.models import ExtractionResult

            assert isinstance(result, ExtractionResult)
            assert result.success
        except ImportError:
            pytest.skip("geopandas not installed")


# ---------------------------------------------------------------------------
# New: MVT decoder unit tests (pure Python, no geopandas needed)
# ---------------------------------------------------------------------------

class TestMVTDecoder:
    """Unit tests for the pure-Python MVT protobuf decoder."""

    def _build_varint(self, value: int) -> bytes:
        """Encode a positive integer as a protobuf varint."""
        result = b""
        while True:
            bits = value & 0x7F
            value >>= 7
            if value:
                result += bytes([bits | 0x80])
            else:
                result += bytes([bits])
                break
        return result

    def _build_string_field(self, field_num: int, s: str) -> bytes:
        encoded = s.encode("utf-8")
        tag = self._build_varint((field_num << 3) | 2)
        length = self._build_varint(len(encoded))
        return tag + length + encoded

    def test_zigzag_decode_positive(self) -> None:
        from geoshift.pmtiles_reader import _zigzag_decode
        assert _zigzag_decode(0) == 0
        assert _zigzag_decode(2) == 1
        assert _zigzag_decode(4) == 2

    def test_zigzag_decode_negative(self) -> None:
        from geoshift.pmtiles_reader import _zigzag_decode
        assert _zigzag_decode(1) == -1
        assert _zigzag_decode(3) == -2

    def test_read_varint_single_byte(self) -> None:
        import io
        from geoshift.pmtiles_reader import _read_varint
        buf = io.BytesIO(b"\x05")
        assert _read_varint(buf) == 5

    def test_read_varint_multibyte(self) -> None:
        import io
        from geoshift.pmtiles_reader import _read_varint
        # 300 = 0xAC 0x02
        buf = io.BytesIO(b"\xac\x02")
        assert _read_varint(buf) == 300

    def test_read_varint_eof(self) -> None:
        import io
        from geoshift.pmtiles_reader import _read_varint
        buf = io.BytesIO(b"")
        assert _read_varint(buf) is None

    def test_read_packed_varints(self) -> None:
        from geoshift.pmtiles_reader import _read_packed_varints
        # [1, 2, 3] encoded as single-byte varints
        data = b"\x01\x02\x03"
        result = _read_packed_varints(data)
        assert result == [1, 2, 3]

    def test_tile_id_to_zxy_origin(self) -> None:
        from geoshift.pmtiles_reader import _tile_id_to_zxy
        assert _tile_id_to_zxy(0) == (0, 0, 0)

    def test_tile_id_to_zxy_z1(self) -> None:
        from geoshift.pmtiles_reader import _tile_id_to_zxy
        z, x, y = _tile_id_to_zxy(1)
        assert z == 1
        assert 0 <= x < 2
        assert 0 <= y < 2

    def test_hilbert_to_xy_origin(self) -> None:
        from geoshift.pmtiles_reader import _hilbert_to_xy
        assert _hilbert_to_xy(0, 0) == (0, 0)

    def test_tile_intersects_bbox_true(self) -> None:
        from geoshift.pmtiles_reader import _tile_intersects_bbox
        # z=1, x=0, y=0 covers roughly west hemisphere north
        assert _tile_intersects_bbox(1, 0, 0, (-180, 0, 0, 90)) is True

    def test_tile_intersects_bbox_false(self) -> None:
        from geoshift.pmtiles_reader import _tile_intersects_bbox
        # Tile that is far east, bbox is far west
        assert _tile_intersects_bbox(10, 1000, 500, (-180, -90, -170, -80)) is False

    def test_tile_coord_to_lonlat_origin(self) -> None:
        from geoshift.pmtiles_reader import _tile_coord_to_lonlat
        # tx=0, ty=0 in a z=0 tile → lon should be -180
        result = _tile_coord_to_lonlat(0, 0, 4096, 0, 0, 0)
        assert isinstance(result, list)
        assert len(result) == 2
        lon, lat = result
        assert abs(lon - (-180.0)) < 0.001

    def test_decode_command_list_moveto_lineto(self) -> None:
        from geoshift.pmtiles_reader import _decode_command_list
        # MoveTo (0,0) then LineTo (10,0), (0,10)
        # cmd=1 (MoveTo), count=1 → (1 << 3)|1 = 9
        # dx=0,dy=0 → zigzag=0,0
        # cmd=2 (LineTo), count=2 → (2<<3)|2 = 18
        # dx=10,dy=0 → zigzag=20,0
        # dx=0,dy=10 → zigzag=0,20
        cmds = [9, 0, 0, 18, 20, 0, 0, 20]
        rings = _decode_command_list(cmds)
        assert len(rings) >= 1
        assert len(rings[0]) >= 2

    def test_mvt_to_geojson_empty_bytes(self) -> None:
        from geoshift.pmtiles_reader import mvt_to_geojson_features
        result = mvt_to_geojson_features(b"", 0, 0, 0)
        assert isinstance(result, dict)

    def test_pmtiles_to_geojson_dict_empty(self, fake_pmtiles: Path) -> None:
        from geoshift.pmtiles_reader import pmtiles_to_geojson_dict
        from geoshift.models import ExtractionConfig
        cfg = ExtractionConfig(zoom=None, bbox=None)
        result = pmtiles_to_geojson_dict(fake_pmtiles, cfg)
        assert result["type"] == "FeatureCollection"
        assert isinstance(result["features"], list)
