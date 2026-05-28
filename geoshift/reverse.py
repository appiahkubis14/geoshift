"""Reverse conversion: PMTiles → any vector format.

Decoding pipeline
-----------------
1. PMTiles file  → raw tile bytes     (pmtiles_reader.iter_tiles)
2. Raw MVT bytes → GeoJSON features   (pmtiles_reader.mvt_to_geojson_features)
3. GeoJSON       → GeoDataFrame       (geopandas)
4. GeoDataFrame  → output format      (formats.write_geodataframe)

No external CLI required for steps 1-3; tippecanoe / pmtiles CLI are optional
accelerators, not hard dependencies.
"""

from __future__ import annotations

import json
import struct
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from .exceptions import ExtractionError, InvalidInputFileError
from .formats import write_geodataframe, VECTOR_EXTENSIONS
from .models import (
    ExtractionConfig,
    ExtractionResult,
    LayerInfo,
    PMTilesMetadata,
)
from .utils import apply_attribute_filter

console = Console(stderr=True)

_PMTILES_MAGIC = b"PMTiles"


class Extractor:
    """Reverse-conversion engine: reads PMTiles and exports to any vector format.

    Supported output formats
    ------------------------
    * GeoJSON (``.geojson``, ``.json``)
    * Shapefile (``.shp``)
    * GeoPackage (``.gpkg``)
    * KML (``.kml``)
    * GeoParquet (``.parquet``, ``.geoparquet``)
    * FlatGeobuf (``.fgb``)
    * CSV (``.csv``)

    Example::

        from geoshift import Extractor
        ext = Extractor()

        # PMTiles → GeoJSON
        ext.extract("data.pmtiles", "data.geojson")

        # PMTiles → Shapefile (specific layer + bbox)
        ext.extract("data.pmtiles", "roads.shp",
                    layer="roads",
                    bbox=(-74.1, 40.6, -73.7, 40.9))

        # PMTiles → GeoDataFrame (in-memory, no output_path)
        gdf = ext.extract("data.pmtiles")
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def metadata(self, pmtiles_path: Union[str, Path]) -> PMTilesMetadata:
        """Read the metadata embedded in a PMTiles file."""
        path = _validated_path(pmtiles_path)
        raw_meta = _read_pmtiles_metadata(path)
        return _parse_metadata(raw_meta)

    def layers(self, pmtiles_path: Union[str, Path]) -> List[str]:
        """Return the layer names present in a PMTiles file."""
        from .pmtiles_reader import list_pmtiles_layers
        return list_pmtiles_layers(_validated_path(pmtiles_path))

    def extract(
        self,
        pmtiles_path: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        *,
        bbox: Optional[Tuple[float, float, float, float]] = None,
        zoom: Optional[int] = None,
        layer: Optional[str] = None,
        layers: Optional[List[str]] = None,
        attribute_filter: Optional[str] = None,
        include_attributes: Optional[List[str]] = None,
        simplification: float = 0.0,
        limit_features: Optional[int] = None,
        config: Optional[ExtractionConfig] = None,
        show_progress: bool = True,
    ) -> Any:
        """Extract vector features from a PMTiles file to any supported format.

        Args:
            pmtiles_path: Source ``.pmtiles`` file.
            output_path: Destination file.  Extension controls output format:
                ``.geojson`` | ``.json`` | ``.shp`` | ``.gpkg`` | ``.kml`` |
                ``.parquet`` | ``.geoparquet`` | ``.fgb`` | ``.csv``
                Pass ``None`` to return a :class:`~geopandas.GeoDataFrame`.
            bbox: ``(xmin, ymin, xmax, ymax)`` WGS84 filter.
            zoom: Zoom level to extract tiles from.
            layer: Single layer name to extract.
            layers: Multiple layer names to extract.
            attribute_filter: pandas ``query()`` string filter.
            include_attributes: Columns to keep (empty = all).
            simplification: Simplification tolerance in degrees (0 = off).
            limit_features: Maximum number of features.
            config: Full :class:`~geoshift.models.ExtractionConfig`.
            show_progress: Show Rich progress bar.

        Returns:
            :class:`~geopandas.GeoDataFrame` or :class:`~geoshift.models.ExtractionResult`.
        """
        import geopandas as gpd

        path = _validated_path(pmtiles_path)

        target_layers: List[str] = []
        if layers:
            target_layers = list(layers)
        elif layer:
            target_layers = [layer]

        cfg = config or ExtractionConfig(
            bbox=bbox,
            zoom=zoom,
            layers=target_layers,
            attribute_filter=attribute_filter,
            include_attributes=include_attributes or [],
            simplification=simplification,
            limit_features=limit_features,
        )

        start = time.monotonic()

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]Extracting {task.description}…"),
            TimeElapsedColumn(),
            console=console,
            disable=not show_progress,
        ) as progress:
            progress.add_task(path.name, total=None)
            features, layers_found = _extract_features(path, cfg)

        # Build GeoDataFrame
        if not features:
            gdf: gpd.GeoDataFrame = gpd.GeoDataFrame(
                geometry=gpd.GeoSeries([], crs="EPSG:4326")
            )
        else:
            gdf = gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")

        # Post-process
        if cfg.attribute_filter:
            try:
                gdf = apply_attribute_filter(gdf, cfg.attribute_filter)
            except Exception:
                pass

        if cfg.include_attributes:
            keep = list(cfg.include_attributes) + ["geometry"]
            gdf = gdf[[c for c in keep if c in gdf.columns]]

        if cfg.simplification > 0:
            gdf["geometry"] = gdf.geometry.simplify(
                cfg.simplification, preserve_topology=True
            )

        if cfg.limit_features:
            gdf = gdf.iloc[: cfg.limit_features]

        duration = time.monotonic() - start

        if output_path is None:
            return gdf

        out_path = Path(output_path)
        write_geodataframe(gdf, out_path)
        size = out_path.stat().st_size if out_path.exists() else 0

        return ExtractionResult(
            success=True,
            output_path=out_path.resolve(),
            feature_count=len(gdf),
            size_bytes=size,
            duration_seconds=round(duration, 2),
            layers_extracted=layers_found,
        )

    def extract_bbox(
        self,
        pmtiles_path: Union[str, Path],
        bbox: Tuple[float, float, float, float],
        output_path: Union[str, Path],
        **kwargs: Any,
    ) -> ExtractionResult:
        """Convenience wrapper: extract features within a bounding box."""
        result = self.extract(pmtiles_path, output_path, bbox=bbox, **kwargs)
        assert isinstance(result, ExtractionResult)
        return result

    def extract_layer(
        self,
        pmtiles_path: Union[str, Path],
        layer_name: str,
        output_path: Union[str, Path],
        **kwargs: Any,
    ) -> ExtractionResult:
        """Convenience wrapper: extract a single named layer."""
        result = self.extract(pmtiles_path, output_path, layer=layer_name, **kwargs)
        assert isinstance(result, ExtractionResult)
        return result

    def extract_all_layers(
        self,
        pmtiles_path: Union[str, Path],
        output_dir: Union[str, Path],
        output_format: str = "geojson",
        **kwargs: Any,
    ) -> Dict[str, ExtractionResult]:
        """Extract every layer into separate files.

        Args:
            pmtiles_path: Source PMTiles file.
            output_dir: Directory where per-layer files are written.
            output_format: Target extension without dot (e.g. ``"gpkg"``).

        Returns:
            ``{layer_name: ExtractionResult}`` mapping.
        """
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        layer_names = self.layers(pmtiles_path)
        results: Dict[str, ExtractionResult] = {}
        for name in layer_names:
            out_file = out_dir / f"{name}.{output_format.lstrip('.')}"
            results[name] = self.extract_layer(
                pmtiles_path, name, out_file, **kwargs
            )
        return results

    def preview(
        self,
        pmtiles_path: Union[str, Path],
        n: int = 5,
    ) -> List[Dict[str, Any]]:
        """Return the first *n* GeoJSON features for a quick sanity check."""
        path = _validated_path(pmtiles_path)
        cfg = ExtractionConfig(limit_features=n)
        features, _ = _extract_features(path, cfg)
        return features[:n]

    def statistics(self, pmtiles_path: Union[str, Path]) -> Dict[str, Any]:
        """Return per-layer statistics for a PMTiles file."""
        meta = self.metadata(pmtiles_path)
        stats: Dict[str, Any] = {
            "bounds": meta.bounds,
            "zoom_range": (meta.min_zoom, meta.max_zoom),
            "tile_count": meta.tile_count,
            "format": meta.format,
            "layers": {},
        }
        for layer in meta.layers:
            stats["layers"][layer.name] = {
                "feature_count": layer.feature_count,
                "geometry_types": layer.geometry_types,
                "fields": layer.fields,
                "zoom_range": (layer.min_zoom, layer.max_zoom),
            }
        return stats


# ===========================================================================
# Feature extraction
# ===========================================================================

def _extract_features(
    path: Path, cfg: ExtractionConfig
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Extract GeoJSON features from a PMTiles file.

    Strategy (in order):
    1. pmtiles CLI ``decode`` → GeoJSON (fastest, most complete)
    2. mapbox-vector-tile Python library (good compatibility)
    3. Built-in pure-Python MVT decoder (zero extra deps)
    """
    import shutil

    # Strategy 1: pmtiles CLI
    if shutil.which("pmtiles"):
        try:
            return _extract_via_pmtiles_cli(path, cfg)
        except Exception:
            pass

    # Strategy 2: mapbox-vector-tile library (optional)
    try:
        import mapbox_vector_tile  # type: ignore[import]  # noqa: F401
        return _extract_via_mapbox_vt(path, cfg)
    except ImportError:
        pass

    # Strategy 3: built-in MVT decoder
    return _extract_via_builtin_mvt(path, cfg)


def _extract_via_pmtiles_cli(
    path: Path, cfg: ExtractionConfig
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Use the pmtiles CLI ``decode`` subcommand."""
    import subprocess

    cmd = ["pmtiles", "decode", str(path)]

    result = subprocess.run(cmd, capture_output=True, timeout=300)
    if result.returncode != 0:
        raise ExtractionError(f"pmtiles CLI failed: {result.stderr.decode()}")

    raw = json.loads(result.stdout)
    features: List[Dict[str, Any]] = raw.get("features", [])

    # Apply bbox filter if CLI didn't do it
    if cfg.bbox:
        features = [f for f in features if _feature_in_bbox(f, cfg.bbox)]

    if cfg.layers:
        features = [
            f for f in features
            if f.get("properties", {}).get("layer") in cfg.layers
            or f.get("properties", {}).get("_layer") in cfg.layers
        ]

    layers_found = list({
        f.get("properties", {}).get("layer", f.get("properties", {}).get("_layer", ""))
        for f in features
    })

    if cfg.limit_features:
        features = features[: cfg.limit_features]

    return features, [ln for ln in layers_found if ln]


def _extract_via_mapbox_vt(
    path: Path, cfg: ExtractionConfig
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Decode MVT tiles with the mapbox-vector-tile library."""
    import mapbox_vector_tile  # type: ignore[import]
    from .pmtiles_reader import iter_tiles

    features: List[Dict[str, Any]] = []
    layers_set: set = set()

    for z, x, y, tile_data in iter_tiles(path, cfg):
        try:
            decoded = mapbox_vector_tile.decode(tile_data)
        except Exception:
            continue

        for layer_name, layer_data in decoded.items():
            if cfg.layers and layer_name not in cfg.layers:
                continue
            layers_set.add(layer_name)
            for feat in layer_data.get("features", []):
                feat.setdefault("properties", {})["_layer"] = layer_name
                features.append(feat)
                if cfg.limit_features and len(features) >= cfg.limit_features:
                    return features, list(layers_set)

    return features, list(layers_set)


def _extract_via_builtin_mvt(
    path: Path, cfg: ExtractionConfig
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Decode MVT tiles using the built-in pure-Python decoder."""
    from .pmtiles_reader import iter_tiles, mvt_to_geojson_features

    features: List[Dict[str, Any]] = []
    layers_set: set = set()
    layer_filter = list(cfg.layers) if cfg.layers else None

    for z, x, y, tile_data in iter_tiles(path, cfg):
        layer_map = mvt_to_geojson_features(tile_data, z, x, y, layer_filter)
        for layer_name, layer_feats in layer_map.items():
            layers_set.add(layer_name)
            for feat in layer_feats:
                feat.setdefault("properties", {})["_layer"] = layer_name
                features.append(feat)
                if cfg.limit_features and len(features) >= cfg.limit_features:
                    return features, list(layers_set)

    return features, list(layers_set)


# ===========================================================================
# PMTiles metadata helpers
# ===========================================================================

def _validated_path(p: Union[str, Path]) -> Path:
    path = Path(p)
    if not path.exists():
        raise InvalidInputFileError(str(path), "file does not exist")
    if path.suffix.lower() != ".pmtiles":
        raise InvalidInputFileError(str(path), "expected a .pmtiles file")
    return path


def _read_pmtiles_metadata(path: Path) -> Dict[str, Any]:
    """Parse the header + metadata section of a PMTiles v3 file."""
    from .pmtiles_reader import read_pmtiles_metadata as _reader_meta

    meta_json = _reader_meta(path)

    try:
        with open(path, "rb") as fh:
            header_bytes = fh.read(127)
            if not header_bytes.startswith(_PMTILES_MAGIC) or len(header_bytes) < 127:
                return {"meta_json": meta_json}

            spec_version = header_bytes[7]
            min_zoom = header_bytes[100] if len(header_bytes) > 100 else 0
            max_zoom = header_bytes[101] if len(header_bytes) > 101 else 22

            try:
                min_lon = struct.unpack_from("<i", header_bytes, 102)[0] / 10_000_000
                min_lat = struct.unpack_from("<i", header_bytes, 106)[0] / 10_000_000
                max_lon = struct.unpack_from("<i", header_bytes, 110)[0] / 10_000_000
                max_lat = struct.unpack_from("<i", header_bytes, 114)[0] / 10_000_000
            except Exception:
                min_lon, min_lat, max_lon, max_lat = -180.0, -90.0, 180.0, 90.0

            return {
                "spec_version": spec_version,
                "min_zoom": min_zoom,
                "max_zoom": max_zoom,
                "bounds": (min_lon, min_lat, max_lon, max_lat),
                "meta_json": meta_json,
            }
    except Exception:
        return {"meta_json": meta_json}


def _parse_metadata(raw: Dict[str, Any]) -> PMTilesMetadata:
    """Convert raw header dict to :class:`~geoshift.models.PMTilesMetadata`."""
    meta_json: Dict[str, Any] = raw.get("meta_json", {})
    bounds_raw = raw.get("bounds")
    bounds = tuple(bounds_raw) if bounds_raw else None  # type: ignore[arg-type]

    layers: List[LayerInfo] = []
    for layer_def in meta_json.get("vector_layers", []):
        fields = {k: str(v) for k, v in layer_def.get("fields", {}).items()}
        layers.append(
            LayerInfo(
                name=layer_def.get("id", ""),
                min_zoom=layer_def.get("minzoom", raw.get("min_zoom", 0)),
                max_zoom=layer_def.get("maxzoom", raw.get("max_zoom", 22)),
                fields=fields,
            )
        )

    return PMTilesMetadata(
        version=raw.get("spec_version", 3),
        bounds=bounds,  # type: ignore[arg-type]
        min_zoom=raw.get("min_zoom", 0),
        max_zoom=raw.get("max_zoom", 22),
        layers=layers,
        attribution=meta_json.get("attribution", ""),
        description=meta_json.get("description", ""),
        raw=meta_json,
    )


def _feature_in_bbox(
    feature: Dict[str, Any],
    bbox: Tuple[float, float, float, float],
) -> bool:
    """Quick point-in-bbox check for post-filtering."""
    geom = feature.get("geometry", {})
    coords = geom.get("coordinates")
    if not coords:
        return True  # keep if we can't determine
    xmin, ymin, xmax, ymax = bbox
    try:
        # For Point: [lon, lat]
        if geom["type"] == "Point":
            return xmin <= coords[0] <= xmax and ymin <= coords[1] <= ymax
        # For everything else: be permissive (keep)
        return True
    except Exception:
        return True
