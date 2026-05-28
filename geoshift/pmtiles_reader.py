"""Pure-Python PMTiles v3 reader + MVT (Mapbox Vector Tile) decoder.

No external dependencies — uses only stdlib struct, gzip, zlib, math, json.

PMTiles v3 spec: https://github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md
MVT spec:        https://github.com/mapbox/vector-tile-spec/tree/master/2.1
Protobuf wire:   https://protobuf.dev/programming-guides/encoding/
"""

from __future__ import annotations

import gzip
import io
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

from .models import ExtractionConfig

# ── PMTiles v3 compression constants ───────────────────────────────────────
_COMPRESSION_UNKNOWN = 0
_COMPRESSION_NONE    = 1
_COMPRESSION_GZIP    = 2
_COMPRESSION_BROTLI  = 3
_COMPRESSION_ZSTD    = 4

# ── MVT geometry types ─────────────────────────────────────────────────────
_MVT_UNKNOWN    = 0
_MVT_POINT      = 1
_MVT_LINESTRING = 2
_MVT_POLYGON    = 3

# ── Protobuf wire types ────────────────────────────────────────────────────
_WIRE_VARINT   = 0
_WIRE_64BIT    = 1
_WIRE_LEN      = 2
_WIRE_32BIT    = 5


# ===========================================================================
# Public: tile iterator
# ===========================================================================

def iter_tiles(
    path: Path, cfg: ExtractionConfig
) -> Generator[Tuple[int, int, int, bytes], None, None]:
    """Iterate over decompressed MVT tile bytes from a PMTiles v3 file.

    Yields:
        ``(z, x, y, tile_bytes)`` tuples for tiles matching zoom/bbox filters.
    """
    with open(path, "rb") as fh:
        header = _read_header(fh)
        if not header:
            return

        tile_compression = header.get("tile_compression", _COMPRESSION_GZIP)
        entries = _read_directory(fh, header["root_dir_offset"], header["root_dir_length"])

        for entry in entries:
            z, x, y = _tile_id_to_zxy(entry["tile_id"])

            if cfg.zoom is not None and z != cfg.zoom:
                continue
            if cfg.bbox is not None and not _tile_intersects_bbox(z, x, y, cfg.bbox):
                continue

            fh.seek(header["tile_data_offset"] + entry["offset"])
            raw = fh.read(entry["length"])
            data = _decompress(raw, tile_compression)
            if data:
                yield z, x, y, data


# ===========================================================================
# Public: MVT → GeoJSON features (the key new capability)
# ===========================================================================

def mvt_to_geojson_features(
    tile_bytes: bytes,
    z: int,
    x: int,
    y: int,
    layer_filter: Optional[List[str]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Decode an MVT tile into GeoJSON features, keyed by layer name.

    Args:
        tile_bytes: Raw (already decompressed) MVT protobuf bytes.
        z, x, y:   Tile coordinates for geographic projection.
        layer_filter: Optional list of layer names to include (None = all).

    Returns:
        ``{"layer_name": [geojson_feature, ...], ...}``
    """
    layers: Dict[str, List[Dict[str, Any]]] = {}

    for layer_name, raw_features, keys, values, extent in _parse_mvt_layers(tile_bytes):
        if layer_filter and layer_name not in layer_filter:
            continue

        features: List[Dict[str, Any]] = []
        for geom_type, geom_cmds, tag_pairs in raw_features:
            geometry = _decode_geometry(geom_type, geom_cmds, extent, z, x, y)
            if geometry is None:
                continue
            props = _decode_properties(tag_pairs, keys, values)
            features.append({
                "type": "Feature",
                "geometry": geometry,
                "properties": props,
            })

        if features:
            if layer_name not in layers:
                layers[layer_name] = []
            layers[layer_name].extend(features)

    return layers


def pmtiles_to_geojson_dict(
    path: Path,
    cfg: ExtractionConfig,
) -> Dict[str, Any]:
    """Decode an entire PMTiles file into a GeoJSON FeatureCollection dict.

    De-duplicates features by geometry hash across tiles.
    Returns a single merged FeatureCollection (all layers merged, or per-layer
    if cfg.layers is set to a single layer).

    Args:
        path: Path to the ``.pmtiles`` file.
        cfg:  Extraction configuration.

    Returns:
        GeoJSON FeatureCollection dict.
    """
    layer_filter = list(cfg.layers) if cfg.layers else None
    seen: set[int] = set()
    features: List[Dict[str, Any]] = []

    for z, x, y, tile_bytes in iter_tiles(path, cfg):
        layer_map = mvt_to_geojson_features(tile_bytes, z, x, y, layer_filter)
        for layer_feats in layer_map.values():
            for feat in layer_feats:
                # Deduplicate by geometry + properties hash
                key = hash(json.dumps(feat, sort_keys=True, default=str))
                if key not in seen:
                    seen.add(key)
                    features.append(feat)

    return {"type": "FeatureCollection", "features": features}


def pmtiles_to_layer_geojson(
    path: Path,
    cfg: ExtractionConfig,
) -> Dict[str, Dict[str, Any]]:
    """Decode a PMTiles file into per-layer GeoJSON FeatureCollections.

    Returns:
        ``{"layer_name": {"type": "FeatureCollection", "features": [...]}, ...}``
    """
    layer_filter = list(cfg.layers) if cfg.layers else None
    layer_seen: Dict[str, set] = {}
    layer_features: Dict[str, List[Dict[str, Any]]] = {}

    for z, x, y, tile_bytes in iter_tiles(path, cfg):
        layer_map = mvt_to_geojson_features(tile_bytes, z, x, y, layer_filter)
        for layer_name, feats in layer_map.items():
            if layer_name not in layer_features:
                layer_features[layer_name] = []
                layer_seen[layer_name] = set()
            for feat in feats:
                key = hash(json.dumps(feat, sort_keys=True, default=str))
                if key not in layer_seen[layer_name]:
                    layer_seen[layer_name].add(key)
                    layer_features[layer_name].append(feat)

    return {
        name: {"type": "FeatureCollection", "features": feats}
        for name, feats in layer_features.items()
    }


def read_pmtiles_metadata(path: Path) -> Dict[str, Any]:
    """Read the JSON metadata block from a PMTiles v3 file."""
    with open(path, "rb") as fh:
        header = _read_header(fh)
        if not header:
            return {}
        fh.seek(header["metadata_offset"])
        raw = fh.read(header["metadata_length"])
        try:
            data = _decompress(raw, _COMPRESSION_GZIP)
            return json.loads(data.decode("utf-8"))
        except Exception:
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {}


def list_pmtiles_layers(path: Path) -> List[str]:
    """Return the layer names present in a PMTiles file."""
    meta = read_pmtiles_metadata(path)
    # Standard tilestats format
    tilestats = meta.get("tilestats", {})
    layers_meta = tilestats.get("layers", [])
    if layers_meta:
        return [l.get("layer", "") for l in layers_meta if l.get("layer")]

    # Fallback: scan first few tiles
    cfg = ExtractionConfig(zoom=None, bbox=None)
    names: List[str] = []
    for i, (z, x, y, tile_bytes) in enumerate(iter_tiles(path, cfg)):
        for layer_name, _, _, _, _ in _parse_mvt_layers(tile_bytes):
            if layer_name not in names:
                names.append(layer_name)
        if i >= 4:
            break
    return names


# ===========================================================================
# MVT protobuf parser
# ===========================================================================

def _parse_mvt_layers(
    data: bytes,
) -> Generator[Tuple[str, List[Any], List[str], List[Any], int], None, None]:
    """Parse MVT protobuf bytes, yielding one tuple per layer.

    Yields:
        (layer_name, raw_features, keys, values, extent)
        where raw_features = [(geom_type, geometry_cmds, tag_pairs), ...]
    """
    buf = io.BytesIO(data)
    while True:
        tag_byte = _read_varint(buf)
        if tag_byte is None:
            break
        field_number = tag_byte >> 3
        wire_type = tag_byte & 0x07

        if field_number == 3 and wire_type == _WIRE_LEN:
            # Layer message
            layer_len = _read_varint(buf)
            if layer_len is None:
                break
            layer_bytes = buf.read(layer_len)
            yield _parse_layer(layer_bytes)
        else:
            _skip_field(buf, wire_type)


def _parse_layer(
    data: bytes,
) -> Tuple[str, List[Any], List[str], List[Any], int]:
    """Parse a single MVT layer message."""
    buf = io.BytesIO(data)
    name = ""
    features: List[Any] = []
    keys: List[str] = []
    values: List[Any] = []
    extent = 4096

    while True:
        tag_byte = _read_varint(buf)
        if tag_byte is None:
            break
        field_number = tag_byte >> 3
        wire_type = tag_byte & 0x07

        if field_number == 1 and wire_type == _WIRE_LEN:
            # name
            length = _read_varint(buf)
            if length is None:
                break
            name = buf.read(length).decode("utf-8", errors="replace")

        elif field_number == 2 and wire_type == _WIRE_LEN:
            # feature
            length = _read_varint(buf)
            if length is None:
                break
            feat_bytes = buf.read(length)
            feat = _parse_feature(feat_bytes)
            if feat is not None:
                features.append(feat)

        elif field_number == 3 and wire_type == _WIRE_LEN:
            # key
            length = _read_varint(buf)
            if length is None:
                break
            keys.append(buf.read(length).decode("utf-8", errors="replace"))

        elif field_number == 4 and wire_type == _WIRE_LEN:
            # value
            length = _read_varint(buf)
            if length is None:
                break
            value_bytes = buf.read(length)
            values.append(_parse_value(value_bytes))

        elif field_number == 5 and wire_type == _WIRE_VARINT:
            # extent
            v = _read_varint(buf)
            if v is not None:
                extent = v

        else:
            _skip_field(buf, wire_type)

    return name, features, keys, values, extent


def _parse_feature(data: bytes) -> Optional[Tuple[int, List[int], List[int]]]:
    """Parse an MVT feature message.

    Returns:
        (geometry_type, geometry_commands, tag_pairs) or None.
    """
    buf = io.BytesIO(data)
    geom_type = _MVT_UNKNOWN
    geometry: List[int] = []
    tags: List[int] = []

    while True:
        tag_byte = _read_varint(buf)
        if tag_byte is None:
            break
        field_number = tag_byte >> 3
        wire_type = tag_byte & 0x07

        if field_number == 2 and wire_type == _WIRE_LEN:
            # tags (packed repeated uint32)
            length = _read_varint(buf)
            if length is None:
                break
            packed = buf.read(length)
            tags = _read_packed_varints(packed)

        elif field_number == 3 and wire_type == _WIRE_VARINT:
            # geometry type
            v = _read_varint(buf)
            if v is not None:
                geom_type = v

        elif field_number == 4 and wire_type == _WIRE_LEN:
            # geometry (packed repeated uint32)
            length = _read_varint(buf)
            if length is None:
                break
            packed = buf.read(length)
            geometry = _read_packed_varints(packed)

        else:
            _skip_field(buf, wire_type)

    if geom_type == _MVT_UNKNOWN or not geometry:
        return None

    # tags come in key/value pairs
    tag_pairs = list(zip(tags[0::2], tags[1::2]))
    return geom_type, geometry, tag_pairs  # type: ignore[return-value]


def _parse_value(data: bytes) -> Any:
    """Parse an MVT Value message."""
    buf = io.BytesIO(data)
    while True:
        tag_byte = _read_varint(buf)
        if tag_byte is None:
            break
        field_number = tag_byte >> 3
        wire_type = tag_byte & 0x07

        if field_number == 1 and wire_type == _WIRE_LEN:
            # string_value
            length = _read_varint(buf)
            if length is None:
                break
            return buf.read(length).decode("utf-8", errors="replace")

        elif field_number == 2 and wire_type == _WIRE_LEN:
            # float_value (32-bit)
            length = _read_varint(buf)
            if length is None:
                break
            raw = buf.read(length)
            return struct.unpack("<f", raw[:4])[0] if len(raw) >= 4 else None

        elif field_number == 3 and wire_type == _WIRE_64BIT:
            # double_value
            raw = buf.read(8)
            return struct.unpack("<d", raw)[0] if len(raw) == 8 else None

        elif field_number == 4 and wire_type == _WIRE_VARINT:
            # int64_value
            v = _read_varint(buf)
            return v

        elif field_number == 5 and wire_type == _WIRE_VARINT:
            # uint64_value
            v = _read_varint(buf)
            return v

        elif field_number == 6 and wire_type == _WIRE_VARINT:
            # sint64_value (zigzag)
            v = _read_varint(buf)
            return (v >> 1) ^ -(v & 1) if v is not None else None

        elif field_number == 7 and wire_type == _WIRE_VARINT:
            # bool_value
            v = _read_varint(buf)
            return bool(v)

        else:
            _skip_field(buf, wire_type)

    return None


# ===========================================================================
# MVT geometry decoder  (tile coords → WGS84 lon/lat)
# ===========================================================================

def _decode_geometry(
    geom_type: int,
    commands: List[int],
    extent: int,
    z: int,
    x: int,
    y: int,
) -> Optional[Dict[str, Any]]:
    """Decode MVT geometry commands into a GeoJSON geometry dict."""
    rings = _decode_command_list(commands)
    if not rings:
        return None

    def to_lonlat(tx: float, ty: float) -> List[float]:
        return _tile_coord_to_lonlat(tx, ty, extent, z, x, y)

    if geom_type == _MVT_POINT:
        # Each ring is one point (or multipoint)
        points = [to_lonlat(r[0][0], r[0][1]) for r in rings if r]
        if len(points) == 1:
            return {"type": "Point", "coordinates": points[0]}
        return {"type": "MultiPoint", "coordinates": points}

    if geom_type == _MVT_LINESTRING:
        lines = [[to_lonlat(p[0], p[1]) for p in ring] for ring in rings if len(ring) >= 2]
        if not lines:
            return None
        if len(lines) == 1:
            return {"type": "LineString", "coordinates": lines[0]}
        return {"type": "MultiLineString", "coordinates": lines}

    if geom_type == _MVT_POLYGON:
        # Rings: exterior CCW, holes CW (MVT uses screen coords → flip)
        polygons: List[List[List[List[float]]]] = []
        current: List[List[List[float]]] = []
        for ring in rings:
            coords = [to_lonlat(p[0], p[1]) for p in ring]
            if len(coords) < 4:
                continue
            if not current:
                current = [coords]
            else:
                area = _shoelace_area(ring)
                if area > 0:
                    # New exterior ring → push previous polygon
                    if current:
                        polygons.append(current)
                    current = [coords]
                else:
                    current.append(coords)
        if current:
            polygons.append(current)

        if not polygons:
            return None
        if len(polygons) == 1:
            return {"type": "Polygon", "coordinates": polygons[0]}
        return {"type": "MultiPolygon", "coordinates": polygons}

    return None


def _decode_command_list(commands: List[int]) -> List[List[Tuple[int, int]]]:
    """Decode MVT geometry command integer stream into rings of (x, y) pairs."""
    rings: List[List[Tuple[int, int]]] = []
    cursor_x = cursor_y = 0
    i = 0
    current_ring: List[Tuple[int, int]] = []

    while i < len(commands):
        cmd_int = commands[i]
        cmd_id = cmd_int & 0x7
        count = cmd_int >> 3
        i += 1

        if cmd_id == 1:  # MoveTo
            for _ in range(count):
                if i + 1 >= len(commands):
                    break
                dx = _zigzag_decode(commands[i])
                dy = _zigzag_decode(commands[i + 1])
                i += 2
                if current_ring:
                    rings.append(current_ring)
                    current_ring = []
                cursor_x += dx
                cursor_y += dy
                current_ring = [(cursor_x, cursor_y)]

        elif cmd_id == 2:  # LineTo
            for _ in range(count):
                if i + 1 >= len(commands):
                    break
                dx = _zigzag_decode(commands[i])
                dy = _zigzag_decode(commands[i + 1])
                i += 2
                cursor_x += dx
                cursor_y += dy
                current_ring.append((cursor_x, cursor_y))

        elif cmd_id == 7:  # ClosePath
            if current_ring:
                # Close the ring
                if current_ring[0] != current_ring[-1]:
                    current_ring.append(current_ring[0])
                rings.append(current_ring)
                current_ring = []
        else:
            break

    if current_ring:
        rings.append(current_ring)

    return rings


def _tile_coord_to_lonlat(
    tx: float, ty: float, extent: int, z: int, tile_x: int, tile_y: int
) -> List[float]:
    """Convert tile-local (tx, ty) in [0, extent) to WGS84 (lon, lat)."""
    n = 1 << z
    # Normalised tile position [0, 1] within the tile
    fx = (tile_x + tx / extent) / n
    fy = (tile_y + ty / extent) / n

    lon = fx * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * fy)))
    lat = math.degrees(lat_rad)
    return [round(lon, 7), round(lat, 7)]


def _shoelace_area(ring: List[Tuple[int, int]]) -> float:
    """Signed area of a ring (positive = CCW = exterior in screen coords)."""
    n = len(ring)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += ring[i][0] * ring[j][1]
        area -= ring[j][0] * ring[i][1]
    return area / 2.0


def _decode_properties(
    tag_pairs: List[Tuple[int, int]],
    keys: List[str],
    values: List[Any],
) -> Dict[str, Any]:
    """Build a properties dict from MVT tag index pairs."""
    props: Dict[str, Any] = {}
    for ki, vi in tag_pairs:
        if ki < len(keys) and vi < len(values):
            props[keys[ki]] = values[vi]
    return props


# ===========================================================================
# Protobuf wire-format helpers
# ===========================================================================

def _read_varint(buf: io.BytesIO) -> Optional[int]:
    """Read a varint from a BytesIO buffer. Returns None on EOF."""
    result = 0
    shift = 0
    while True:
        b = buf.read(1)
        if not b:
            return None
        byte = b[0]
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result
        shift += 7
        if shift > 63:
            return result


def _read_packed_varints(data: bytes) -> List[int]:
    """Read all varints packed into a byte string."""
    buf = io.BytesIO(data)
    result: List[int] = []
    while True:
        v = _read_varint(buf)
        if v is None:
            break
        result.append(v)
    return result


def _zigzag_decode(n: int) -> int:
    """Decode a zigzag-encoded integer."""
    return (n >> 1) ^ -(n & 1)


def _skip_field(buf: io.BytesIO, wire_type: int) -> None:
    """Skip an unknown protobuf field."""
    if wire_type == _WIRE_VARINT:
        _read_varint(buf)
    elif wire_type == _WIRE_64BIT:
        buf.read(8)
    elif wire_type == _WIRE_LEN:
        length = _read_varint(buf)
        if length is not None:
            buf.read(length)
    elif wire_type == _WIRE_32BIT:
        buf.read(4)


# ===========================================================================
# PMTiles v3 file-level helpers
# ===========================================================================

def _read_header(fh: Any) -> Optional[Dict[str, Any]]:  # type: ignore[type-arg]
    """Parse the 127-byte PMTiles v3 fixed header."""
    header_bytes = fh.read(127)
    if len(header_bytes) < 127 or not header_bytes.startswith(b"PMTiles"):
        return None

    spec_version = header_bytes[7]
    if spec_version != 3:
        return None

    root_dir_offset  = struct.unpack_from("<Q", header_bytes, 8)[0]
    root_dir_length  = struct.unpack_from("<Q", header_bytes, 16)[0]
    metadata_offset  = struct.unpack_from("<Q", header_bytes, 24)[0]
    metadata_length  = struct.unpack_from("<Q", header_bytes, 32)[0]
    tile_data_offset = struct.unpack_from("<Q", header_bytes, 56)[0]
    tile_data_length = struct.unpack_from("<Q", header_bytes, 64)[0]
    tile_compression = header_bytes[102] if len(header_bytes) > 102 else _COMPRESSION_GZIP

    return {
        "spec_version":    spec_version,
        "root_dir_offset": root_dir_offset,
        "root_dir_length": root_dir_length,
        "metadata_offset": metadata_offset,
        "metadata_length": metadata_length,
        "tile_data_offset": tile_data_offset,
        "tile_data_length": tile_data_length,
        "tile_compression": tile_compression,
    }


def _read_directory(
    fh: Any, offset: int, length: int
) -> List[Dict[str, Any]]:  # type: ignore[type-arg]
    """Read and parse a PMTiles directory block."""
    fh.seek(offset)
    raw = fh.read(length)
    try:
        data = zlib.decompress(raw)
    except Exception:
        try:
            data = gzip.decompress(raw)
        except Exception:
            data = raw

    idx = 0
    entry_count = struct.unpack_from("<I", data, 0)[0]
    idx = 4

    tile_ids   = [struct.unpack_from("<Q", data, idx + i * 8)[0] for i in range(entry_count)]
    idx += entry_count * 8
    run_lengths = [struct.unpack_from("<I", data, idx + i * 4)[0] for i in range(entry_count)]
    idx += entry_count * 4
    lengths     = [struct.unpack_from("<I", data, idx + i * 4)[0] for i in range(entry_count)]
    idx += entry_count * 4
    offsets     = [struct.unpack_from("<Q", data, idx + i * 8)[0] for i in range(entry_count)]

    return [
        {"tile_id": tile_ids[i], "offset": offsets[i],
         "length": lengths[i], "run_length": run_lengths[i]}
        for i in range(entry_count)
    ]


def _tile_id_to_zxy(tile_id: int) -> Tuple[int, int, int]:
    """Convert a PMTiles Hilbert-curve tile ID to (z, x, y)."""
    if tile_id == 0:
        return 0, 0, 0
    acc, z = 0, 0
    while True:
        num_tiles = 1 << (2 * z)
        if acc + num_tiles > tile_id:
            break
        acc += num_tiles
        z += 1
        if z > 28:
            break
    pos = tile_id - acc
    x, y = _hilbert_to_xy(z, pos)
    return z, x, y


def _hilbert_to_xy(n: int, d: int) -> Tuple[int, int]:
    """Convert Hilbert curve position d to (x, y) on a 2^n grid."""
    x = y = 0
    s = 1
    while s < (1 << n):
        rx = 1 if (d & 2) else 0
        ry = 1 if (d & 1) ^ rx else 0
        if ry == 0:
            if rx == 1:
                x = s - 1 - x
                y = s - 1 - y
            x, y = y, x
        x += s * rx
        y += s * ry
        d >>= 2
        s <<= 1
    return x, y


def _decompress(data: bytes, compression: int) -> bytes:
    """Decompress tile/directory data per PMTiles v3 compression type."""
    if compression in (_COMPRESSION_NONE, _COMPRESSION_UNKNOWN):
        return data
    if compression == _COMPRESSION_GZIP:
        try:
            return gzip.decompress(data)
        except Exception:
            try:
                return zlib.decompress(data)
            except Exception:
                return data
    if compression == _COMPRESSION_ZSTD:
        try:
            import zstandard  # type: ignore[import]
            return zstandard.ZstdDecompressor().decompress(data)
        except ImportError:
            return data
    return data


def _tile_intersects_bbox(
    z: int, x: int, y: int, bbox: Tuple[float, float, float, float]
) -> bool:
    """Return True if tile (z, x, y) intersects the given WGS84 bbox."""
    n = 1 << z
    tile_west  = x / n * 360 - 180
    tile_east  = (x + 1) / n * 360 - 180
    tile_north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    tile_south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    xmin, ymin, xmax, ymax = bbox
    return not (
        tile_east < xmin or tile_west > xmax
        or tile_north < ymin or tile_south > ymax
    )
