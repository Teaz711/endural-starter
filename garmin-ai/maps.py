"""
Web-Mercator helpers and the basemap renderer for activity routes.

The dashboard is a single self-contained page that can't load map tiles at
view time, so each GPS activity gets its own minimal basemap, built once
during the sync and cached under garmin/maps/<id>.json, in the spirit of
Strava's map: soft hillshaded relief (AWS Terrain Tiles), land cover (forest,
built-up areas), water, the main roads only, a handful of place names, and
a small locator map of the wider region. Vector layers come from
OpenFreeMap's OpenMapTiles tiles, simplified into SVG paths in the map's
pixel space; the dashboard draws them in theme colours, with the route on
top using the same projection (`fit_view` + `project`).

Tiles are fetched with an identifying User-Agent, cached across runs
(TILE_CACHE_DIR) and requested at a gentle pace; every map carries the
required attribution.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import math
import os
import time
import urllib.request
from pathlib import Path

TILE = 256
MAP_W, MAP_H = 1000, 566
STYLE = "terrain-2"  # bump when the map recipe changes: cached maps of another style get re-rendered
TILEJSON_URL = "https://tiles.openfreemap.org/planet"
TILE_MAX_ZOOM = 14  # OpenMapTiles' deepest level; deeper views overzoom it
ATTRIBUTION = "© OpenMapTiles © OpenStreetMap contributors"
DEM_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
DEM_MAX_ZOOM = 13
# place classes worth a label, by how far in the map is zoomed
PLACE_CLASSES = {"city": 0, "town": 1, "village": 2, "suburb": 3}
USER_AGENT = "Endural/1.0 (single-athlete training dashboard; builds each activity map once and caches it)"
TILE_CACHE_DIR = Path(os.environ.get("TILE_CACHE_DIR", str(Path(__file__).resolve().parent / ".tile_cache")))
TILE_CACHE_DAYS = 30
# Road classes drawn, by how far in the map is zoomed: "just the main
# roads" for a long ride, a little more texture only for short loops.
ROAD_TIERS = (
    ("major", ("motorway", "trunk")),
    ("mid", ("primary",)),
    ("minor", ("secondary", "tertiary")),
)


def world_px(lat: float, lon: float, z: int) -> tuple[float, float]:
    """Web-Mercator pixel coordinates at zoom z for TILE-sized tiles."""
    n = TILE * (2 ** z)
    lat_r = math.radians(max(-85.05, min(85.05, lat)))
    x = (lon + 180.0) / 360.0 * n
    y = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
    return x, y


def fit_view(lats, lons, w: int = MAP_W, h: int = MAP_H, pad: float = 0.13,
             zmax: int = 19, zmin: int = 3) -> dict | None:
    """Frame the whole route with `pad` margin on every side. The map is
    drawn from vectors, so any scale works: pick the zoom level just
    below the fit and a factor `s` (0.5–1) that makes the route fill the
    frame exactly."""
    pts = [(a, b) for a, b in zip(lats, lons) if a is not None and b is not None]
    if len(pts) < 2:
        return None

    def fit_scale(z):
        xs, ys = zip(*(world_px(a, b, z) for a, b in pts))
        bw, bh = max(max(xs) - min(xs), 1e-6), max(max(ys) - min(ys), 1e-6)
        return min(w * (1 - 2 * pad) / bw, h * (1 - 2 * pad) / bh), (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2

    z = zmax
    while z > zmin and fit_scale(z)[0] < 1:
        z -= 1
    if z < zmax and fit_scale(z)[0] > 1:
        z += 1  # the level where it just overflows, scaled down by s (0.5–1) to fit exactly
    s, cx, cy = fit_scale(z)
    s = max(0.5, min(s, 1.0))
    return {"z": z, "s": round(s, 4), "x0": round(cx - w / (2 * s), 2), "y0": round(cy - h / (2 * s), 2), "w": w, "h": h}


def project(view: dict, lat: float, lon: float) -> tuple[float, float]:
    """Image pixel coordinates of a point inside a `fit_view` view."""
    x, y = world_px(lat, lon, view["z"])
    s = view.get("s", 1)
    return (x - view["x0"]) * s, (y - view["y0"]) * s


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
            return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
        except Exception as e:  # network hiccup: brief backoff, then retry
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{url}: {last}")


_TILE_TEMPLATE = None


def _tile_template() -> str:
    """OpenFreeMap versions its tile URLs; the TileJSON names the current one."""
    global _TILE_TEMPLATE
    if _TILE_TEMPLATE is None:
        meta = json.loads(_http_get(TILEJSON_URL))
        _TILE_TEMPLATE = meta["tiles"][0]
    return _TILE_TEMPLATE


def _cached(kind: str, z: int, x: int, y: int, url_fn) -> bytes:
    cached = TILE_CACHE_DIR / kind / str(z) / str(x) / f"{y}"
    if cached.exists() and time.time() - cached.stat().st_mtime < TILE_CACHE_DAYS * 86400:
        return cached.read_bytes()
    body = _http_get(url_fn())
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(body)
    time.sleep(0.1)  # gentle pace
    return body


def _fetch_tile(z: int, x: int, y: int) -> bytes:
    return _cached("ofm", z, x, y, lambda: _tile_template().format(z=z, x=x, y=y))


def _fetch_dem(z: int, x: int, y: int) -> bytes:
    return _cached("dem", z, x, y, lambda: DEM_URL.format(z=z, x=x, y=y))


def _decode(data: bytes) -> dict:
    import mapbox_vector_tile  # only the sync needs it; the dashboard build doesn't

    try:
        return mapbox_vector_tile.decode(data, default_options={"y_coord_down": True})
    except TypeError:  # older library versions
        return mapbox_vector_tile.decode(data, y_coord_down=True)


def _simplify(pts: list, eps: float) -> list:
    """Ramer–Douglas–Peucker in pixel space."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        best, idx = 0.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            # closed rings start and end on the same point: measure from it
            d = abs(dy * (px - ax) - dx * (py - ay)) / norm if norm > 1e-6 else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if best > eps and idx > 0:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def _path(rings: list, close: bool) -> str:
    """Compact SVG path data: whole pixels (the map is ~1000px wide),
    repeated points dropped."""
    out = []
    for ring in rings:
        pts, last = [], None
        for x, y in ring:
            pt = f"{x:.0f},{y:.0f}"
            if pt != last:
                pts.append(pt)
                last = pt
        if len(pts) > 1:
            out.append("M" + "L".join(pts) + ("Z" if close else ""))
    return "".join(out)


def _rings(geom: dict) -> list:
    t, c = geom.get("type"), geom.get("coordinates") or []
    if t == "Polygon":
        return list(c)
    if t == "MultiPolygon":
        return [ring for poly in c for ring in poly]
    return []


def _lines(geom: dict) -> list:
    t, c = geom.get("type"), geom.get("coordinates") or []
    return [c] if t == "LineString" else list(c) if t == "MultiLineString" else []


def _ring_area(pts: list) -> float:
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))) / 2


def _vector_layers(view: dict, roads_on: bool = True, places_on: bool = True, cover_on: bool = True) -> dict:
    z, x0, y0, w, h = view["z"], view["x0"], view["y0"], view["w"], view["h"]
    s = view.get("s", 1)
    zt = min(z, TILE_MAX_ZOOM)
    k = TILE * 2 ** (z - zt)  # one source tile, in view-zoom world pixels
    cw, ch = w / s, h / s
    n = 2 ** zt
    tier_of = {cls: tier for tier, classes in ROAD_TIERS for cls in classes}
    allowed = {"major": True, "mid": z >= 10, "minor": z >= 13}
    out = {"water": [], "wood": [], "urban": [], "roads": {"major": [], "mid": [], "minor": []}, "places": []}
    margin = 8
    min_area = 60 if z < 14 else 12  # tiny patches add bytes, not clarity

    def to_px(tx, ty, u, v, extent):
        return ((tx + u / extent) * k - x0) * s, ((ty + v / extent) * k - y0) * s

    def visible(pts):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return max(xs) > -margin and min(xs) < w + margin and max(ys) > -margin and min(ys) < h + margin

    def add_rings(target, rings, tx, ty, ext, eps):
        for ring in rings:
            pts = [to_px(tx, ty, u, v, ext) for u, v in ring]
            if len(pts) > 2 and visible(pts):
                pts = _simplify(pts, eps)
                if len(pts) > 2 and _ring_area(pts) >= min_area:
                    target.append(pts)

    seen_places = set()
    for tx in range(math.floor(x0 / k), math.floor((x0 + cw) / k) + 1):
        for ty in range(math.floor(y0 / k), math.floor((y0 + ch) / k) + 1):
            if not 0 <= ty < n:
                continue
            layers = _decode(_fetch_tile(zt, tx % n, ty))
            wl = layers.get("water") or {}
            for f in wl.get("features", []):
                add_rings(out["water"], _rings(f.get("geometry") or {}), tx, ty, wl.get("extent", 4096), 0.6)
            if cover_on:
                lc = layers.get("landcover") or {}
                for f in lc.get("features", []):
                    if (f.get("properties") or {}).get("class") in ("wood", "forest"):
                        add_rings(out["wood"], _rings(f.get("geometry") or {}), tx, ty, lc.get("extent", 4096), 1.8)
                lu = layers.get("landuse") or {}
                for f in lu.get("features", []):
                    if (f.get("properties") or {}).get("class") in ("residential", "commercial", "industrial", "retail"):
                        add_rings(out["urban"], _rings(f.get("geometry") or {}), tx, ty, lu.get("extent", 4096), 1.6)
            if roads_on:
                tl = layers.get("transportation") or {}
                ext = tl.get("extent", 4096)
                for f in tl.get("features", []):
                    props = f.get("properties") or {}
                    tier = tier_of.get(props.get("class"))
                    if not tier or not allowed[tier] or props.get("ramp") in (1, True):
                        continue
                    for line in _lines(f.get("geometry") or {}):
                        pts = [to_px(tx, ty, u, v, ext) for u, v in line]
                        if len(pts) > 1 and visible(pts):
                            out["roads"][tier].append(_simplify(pts, 1.0))
            if places_on:
                pl = layers.get("place") or {}
                ext = pl.get("extent", 4096)
                for f in pl.get("features", []):
                    props = f.get("properties") or {}
                    pri = PLACE_CLASSES.get(props.get("class"))
                    geom = f.get("geometry") or {}
                    if pri is None or geom.get("type") != "Point":
                        continue
                    name = props.get("name:en") or props.get("name_en") or props.get("name:latin") or props.get("name")
                    if not name or name in seen_places:
                        continue
                    x, y = to_px(tx, ty, *geom["coordinates"], ext)
                    if 20 < x < w - 20 and 14 < y < h - 14:
                        seen_places.add(name)
                        out["places"].append({"x": round(x, 1), "y": round(y, 1), "name": name,
                                              "zh": props.get("name:zh-Hant") or props.get("name") or name,
                                              "p": pri, "rank": props.get("rank") or 99})
    return out


def _hillshade(view: dict) -> str | None:
    """Soft relief for the map, at half resolution (it's smooth): grey 128
    is flat, darker faces away from a north-west light. Returns a base64
    WebP, or None when numpy/Pillow aren't available."""
    try:
        import numpy as np
        from PIL import Image, ImageFilter
    except ImportError:
        return None
    z, x0, y0, w, h = view["z"], view["x0"], view["y0"], view["w"], view["h"]
    s = view.get("s", 1)
    zd = min(z, DEM_MAX_ZOOM)
    f = 2 ** (z - zd)  # view-zoom world px per DEM world px
    W2, H2 = w // 2, h // 2
    # DEM world-pixel coordinates of each output pixel centre
    gx = (x0 + (np.arange(W2) + 0.5) * 2 / s) / f
    gy = (y0 + (np.arange(H2) + 0.5) * 2 / s) / f
    tx0, tx1 = int(gx.min() // 256), int(gx.max() // 256)
    ty0, ty1 = int(gy.min() // 256), int(gy.max() // 256)
    n = 2 ** zd
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), dtype=np.float32)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            if not 0 <= ty < n:
                continue
            rgb = np.asarray(Image.open(io.BytesIO(_fetch_dem(zd, tx % n, ty))).convert("RGB"), dtype=np.float32)
            elev = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768
            mosaic[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = np.maximum(elev, 0)
    # bilinear sample
    lx, ly = gx - tx0 * 256, gy - ty0 * 256
    X, Y = np.meshgrid(lx, ly)
    xi = np.clip(np.floor(X).astype(int), 0, mosaic.shape[1] - 2)
    yi = np.clip(np.floor(Y).astype(int), 0, mosaic.shape[0] - 2)
    fx, fy = np.clip(X - xi, 0, 1), np.clip(Y - yi, 0, 1)
    elev = (mosaic[yi, xi] * (1 - fx) * (1 - fy) + mosaic[yi, xi + 1] * fx * (1 - fy)
            + mosaic[yi + 1, xi] * (1 - fx) * fy + mosaic[yi + 1, xi + 1] * fx * fy)
    # metres per output pixel at the map's centre latitude
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y0 + h / (2 * s)) / (TILE * 2 ** z)))))
    cell = 40075016.686 * math.cos(math.radians(lat)) / (TILE * 2 ** z) * 2 / s
    exaggerate = 2.2 if z < 13 else 1.6
    dy, dx = np.gradient(elev * exaggerate, cell)
    slope = np.arctan(np.hypot(dx, dy))
    aspect = np.arctan2(-dx, dy)
    zen, az = math.radians(50), math.radians(315)
    shade = math.cos(zen) * np.cos(slope) + math.sin(zen) * np.sin(slope) * np.cos(az - aspect)
    img = np.clip(128 * shade / math.cos(zen), 0, 255).astype(np.uint8)
    pic = Image.fromarray(img, "L").filter(ImageFilter.GaussianBlur(0.6))
    buf = io.BytesIO()
    pic.save(buf, "WEBP", quality=58, method=6)
    return base64.b64encode(buf.getvalue()).decode()


def _locator(view: dict) -> dict | None:
    """A small zoomed-out map of the region (coast + a dot), so you can see
    where in the country the activity was."""
    z = view["z"]
    lz = max(3, min(7, z - 4))
    cx = (view["x0"] + view["w"] / (2 * view.get("s", 1))) / 2 ** (z - lz)
    cy = (view["y0"] + view["h"] / (2 * view.get("s", 1))) / 2 ** (z - lz)
    size = 220
    lview = {"z": lz, "s": 1, "x0": cx - size / 2, "y0": cy - size / 2, "w": size, "h": size}
    layers = _vector_layers(lview, roads_on=False, places_on=False, cover_on=False)
    return {"size": size, "water": _path(layers["water"], True), "dot": [size / 2, size / 2]}


def render_basemap(view: dict) -> dict:
    """Build the Strava-style basemap for `view`. Raises if a tile can't be
    fetched — a half-drawn map is worse than none; the sync retries later.
    Relief and the locator are extras: if they fail the map still builds."""
    layers = _vector_layers(view)
    base = {
        "w": view["w"], "h": view["h"],
        "water": _path(layers["water"], True),
        "wood": _path(layers["wood"], True),
        "urban": _path(layers["urban"], True),
        "roads": {tier: _path(lines, False) for tier, lines in layers["roads"].items() if lines},
        "places": sorted(layers["places"], key=lambda p: (p["p"], p["rank"]))[:30],
    }
    for key, fn in (("relief", _hillshade), ("locator", _locator)):
        try:
            base[key] = fn(view)
        except Exception as exc:  # noqa: BLE001
            print(f"  ({key} skipped: {exc})", flush=True)
    return base
