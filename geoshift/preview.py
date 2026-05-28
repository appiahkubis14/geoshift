"""Preview HTML generation for PMTiles."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from .models import PMTilesMetadata

_PREVIEW_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>PMTiles Preview – {title}</title>
<link rel="stylesheet" href="https://unpkg.com/maplibre-gl@3/dist/maplibre-gl.css" />
<style>
  body {{ margin: 0; font-family: sans-serif; }}
  #map {{ position: absolute; top: 0; bottom: 0; width: 100%; }}
  #info {{
    position: absolute; top: 10px; right: 10px; z-index: 1;
    background: rgba(255,255,255,.92); padding: 12px 16px;
    border-radius: 6px; box-shadow: 0 2px 8px rgba(0,0,0,.25);
    max-width: 280px; font-size: 13px;
  }}
  #info h2 {{ margin: 0 0 8px; font-size: 15px; }}
  #info table {{ border-collapse: collapse; width: 100%; }}
  #info td {{ padding: 2px 4px; vertical-align: top; }}
  #info td:first-child {{ font-weight: 600; white-space: nowrap; }}
</style>
</head>
<body>
<div id="map"></div>
<div id="info">
  <h2>📍 {title}</h2>
  <table>
    <tr><td>Zoom</td><td>{min_zoom} – {max_zoom}</td></tr>
    <tr><td>Bounds</td><td>{bounds}</td></tr>
    <tr><td>Layers</td><td>{layers}</td></tr>
    <tr><td>Format</td><td>{fmt}</td></tr>
  </table>
</div>
<script src="https://unpkg.com/maplibre-gl@3/dist/maplibre-gl.js"></script>
<script src="https://unpkg.com/pmtiles@3/dist/pmtiles.js"></script>
<script>
const protocol = new pmtiles.Protocol();
maplibregl.addProtocol("pmtiles", protocol.tile);

const SOURCE_URL = "{pmtiles_url}";
const LAYERS = {layers_json};

const map = new maplibregl.Map({{
  container: "map",
  style: {{
    version: 8,
    sources: {{
      "basemap": {{
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png"],
        tileSize: 256,
        attribution: "© OpenStreetMap contributors"
      }}
    }},
    layers: [{{ id: "osm", type: "raster", source: "basemap" }}]
  }},
  bounds: {bounds_array},
  fitBoundsOptions: {{ padding: 40 }}
}});

map.addControl(new maplibregl.NavigationControl());

map.on("load", () => {{
  map.addSource("pmtiles-source", {{
    type: "vector",
    url: "pmtiles://" + SOURCE_URL
  }});

  const COLORS = [
    "#e41a1c", "#377eb8", "#4daf4a", "#984ea3",
    "#ff7f00", "#a65628", "#f781bf", "#999999"
  ];

  LAYERS.forEach((layer, idx) => {{
    const color = COLORS[idx % COLORS.length];
    // Polygons
    map.addLayer({{
      id: `${{layer}}-fill`,
      type: "fill",
      source: "pmtiles-source",
      "source-layer": layer,
      filter: ["==", "$type", "Polygon"],
      paint: {{ "fill-color": color, "fill-opacity": 0.35 }}
    }});
    map.addLayer({{
      id: `${{layer}}-outline`,
      type: "line",
      source: "pmtiles-source",
      "source-layer": layer,
      filter: ["==", "$type", "Polygon"],
      paint: {{ "line-color": color, "line-width": 1 }}
    }});
    // Lines
    map.addLayer({{
      id: `${{layer}}-line`,
      type: "line",
      source: "pmtiles-source",
      "source-layer": layer,
      filter: ["==", "$type", "LineString"],
      paint: {{ "line-color": color, "line-width": 2 }}
    }});
    // Points
    map.addLayer({{
      id: `${{layer}}-circle`,
      type: "circle",
      source: "pmtiles-source",
      "source-layer": layer,
      filter: ["==", "$type", "Point"],
      paint: {{ "circle-color": color, "circle-radius": 5, "circle-opacity": 0.8 }}
    }});
  }});

  // Click popup
  map.on("click", (e) => {{
    const features = map.queryRenderedFeatures(e.point);
    if (!features.length) return;
    const f = features[0];
    const props = Object.entries(f.properties || {{}})
      .map(([k, v]) => `<tr><td><b>${{k}}</b></td><td>${{v}}</td></tr>`)
      .join("");
    new maplibregl.Popup()
      .setLngLat(e.lngLat)
      .setHTML(`<table style="font-size:12px">${{props}}</table>`)
      .addTo(map);
  }});
}});
</script>
</body>
</html>
"""


def generate_preview(
    pmtiles_path: Union[str, Path],
    output_path: Union[str, Path],
    metadata: Optional[PMTilesMetadata] = None,
    title: Optional[str] = None,
    pmtiles_url: Optional[str] = None,
) -> Path:
    """Generate a self-contained HTML preview for a PMTiles file.

    The preview uses MapLibre GL JS + PMTiles JS to render tiles directly
    in the browser.  The ``.pmtiles`` file can be served locally or from
    a remote URL.

    Args:
        pmtiles_path: Path to the PMTiles file (used for default URL and metadata).
        output_path: Path to write the HTML file.
        metadata: Pre-fetched metadata; will be loaded if ``None``.
        title: Page title (defaults to file stem).
        pmtiles_url: URL the browser will use to load tiles.  Defaults to the
            filename itself (works when both files are in the same directory).

    Returns:
        :class:`Path` to the generated HTML file.

    Example:
        >>> generate_preview("data.pmtiles", "preview.html")
    """
    from .reverse import Extractor

    src_path = Path(pmtiles_path)
    out_path = Path(output_path)

    if metadata is None:
        metadata = Extractor().metadata(src_path)

    tile_title = title or src_path.stem
    tile_url = pmtiles_url or src_path.name

    layer_names = [layer.name for layer in metadata.layers]
    layers_display = ", ".join(layer_names) if layer_names else "unknown"
    import json
    layers_json = json.dumps(layer_names)

    if metadata.bounds:
        xmin, ymin, xmax, ymax = metadata.bounds
        bounds_str = f"{xmin:.4f}, {ymin:.4f}, {xmax:.4f}, {ymax:.4f}"
        bounds_array = f"[[{xmin}, {ymin}], [{xmax}, {ymax}]]"
    else:
        bounds_str = "unknown"
        bounds_array = "[[-180, -85], [180, 85]]"

    html = _PREVIEW_TEMPLATE.format(
        title=tile_title,
        min_zoom=metadata.min_zoom,
        max_zoom=metadata.max_zoom,
        bounds=bounds_str,
        bounds_array=bounds_array,
        layers=layers_display,
        layers_json=layers_json,
        fmt=metadata.format,
        pmtiles_url=tile_url,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    return out_path
