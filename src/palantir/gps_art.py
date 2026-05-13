"""GPS art route generator with REAL street map overlay.

Fetches OSM tiles for the area, scales letters to a runnable size (~1 km),
overlays the proposed route, and writes a GPX file.

You're meant to look at the rendered map and either approve the spot or tell
me where to shift the letters.
"""

from __future__ import annotations

import io
import math
from datetime import datetime, timezone
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont


# ---- letter geometry ------------------------------------------------------

def arc(cx, cy, r, t0, t1, n=20):
    return [(cx + r * math.cos(t0 + (t1 - t0) * i / n),
             cy + r * math.sin(t0 + (t1 - t0) * i / n))
            for i in range(n + 1)]


def letter_A(x0, y0, w, h):
    return [(x0, y0), (x0 + w / 2, y0 + h), (x0 + w, y0)]


def letter_n(x0, y0, w, h):
    r = w / 2
    pts = [(x0, y0), (x0, y0 + h - r)]
    pts += arc(x0 + r, y0 + h - r, r, math.pi, 0)
    pts += [(x0 + w, y0)]
    return pts


def letter_u(x0, y0, w, h):
    r = w / 2
    pts = [(x0, y0 + h), (x0, y0 + r)]
    pts += arc(x0 + r, y0 + r, r, math.pi, 2 * math.pi)
    pts += [(x0 + w, y0 + h)]
    return pts


def build_anu(scale: float = 4.0):
    """Letters in local meters. scale=1.0 gives the original tiny ~80m letters;
    scale=4.0 gives ~320m-wide A and a ~1080m total bounding box."""
    A_w, A_h = 80 * scale, 100 * scale
    n_w, n_h = 60 * scale, 70 * scale
    u_w, u_h = 60 * scale, 70 * scale
    GAP = 35 * scale

    A = letter_A(0, 0, A_w, A_h)
    nx = A_w + GAP
    n = letter_n(nx, 0, n_w, n_h)
    ux = nx + n_w + GAP
    u = letter_u(ux, 0, u_w, u_h)
    return {"A": A, "n": n, "u": u}


def path_length(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


# ---- geo conversion -------------------------------------------------------

def meters_to_latlon(x_east, y_north, anchor_lat, anchor_lon):
    mpdeg_lat = 111_000.0
    mpdeg_lon = 111_000.0 * math.cos(math.radians(anchor_lat))
    return anchor_lat + y_north / mpdeg_lat, anchor_lon + x_east / mpdeg_lon


# ---- OSM tile helpers -----------------------------------------------------

TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
USER_AGENT = "palantir-strava-gpsart/0.1 (personal use)"


def lonlat_to_tilexy(lon, lat, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    lat_rad = math.radians(lat)
    y = (1 - math.log(math.tan(lat_rad) + 1 / math.cos(lat_rad)) / math.pi) / 2 * n
    return x, y


def fetch_tile(z, x, y):
    url = TILE_URL.format(z=z, x=x, y=y)
    r = httpx.get(url, timeout=15, headers={"User-Agent": USER_AGENT})
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")


# ---- OSRM road snapping ---------------------------------------------------

OSRM_BASE = "http://router.project-osrm.org/route/v1/foot/"


def interpolate(pts, step_m: float):
    """Insert intermediate points so straight segments are ≤ step_m apart."""
    if len(pts) < 2:
        return pts[:]
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        dist = math.hypot(dx, dy)
        n = max(1, int(dist / step_m))
        for i in range(1, n + 1):
            t = i / n
            out.append((a[0] + dx * t, a[1] + dy * t))
    return out


def osrm_snap(latlon_pts):
    """Snap a list of (lat, lon) waypoints to walking routes via OSRM.
    Returns (lat, lon) list following actual roads. Falls back to input on error."""
    if len(latlon_pts) < 2:
        return latlon_pts
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in latlon_pts)
    url = OSRM_BASE + coords + "?geometries=geojson&overview=full&continue_straight=false"
    try:
        r = httpx.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  OSRM error: {e} — using raw geometry")
        return latlon_pts
    if not data.get("routes"):
        return latlon_pts
    geo = data["routes"][0]["geometry"]["coordinates"]
    return [(p[1], p[0]) for p in geo]


def render_with_basemap(letter_latlon: dict[str, list[tuple[float, float]]],
                        out_path: Path,
                        zoom: int = 17,
                        margin_tiles: int = 1) -> None:
    # bounding box of all points
    all_pts = [p for pts in letter_latlon.values() for p in pts]
    lats = [p[0] for p in all_pts]
    lons = [p[1] for p in all_pts]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)

    # compute tile range
    x0f, y1f = lonlat_to_tilexy(min_lon, min_lat, zoom)
    x1f, y0f = lonlat_to_tilexy(max_lon, max_lat, zoom)
    x0 = int(math.floor(x0f)) - margin_tiles
    x1 = int(math.floor(x1f)) + margin_tiles
    y0 = int(math.floor(y0f)) - margin_tiles
    y1 = int(math.floor(y1f)) + margin_tiles

    tw = x1 - x0 + 1
    th = y1 - y0 + 1

    print(f"  fetching {tw}×{th} = {tw*th} OSM tiles at zoom {zoom}…")
    mosaic = Image.new("RGB", (tw * 256, th * 256), "#EEE")
    for ix in range(tw):
        for iy in range(th):
            tile = fetch_tile(zoom, x0 + ix, y0 + iy)
            mosaic.paste(tile, (ix * 256, iy * 256))

    # latlon → pixel in mosaic
    def latlon_to_px(lat, lon):
        x, y = lonlat_to_tilexy(lon, lat, zoom)
        return (x - x0) * 256, (y - y0) * 256

    # overlay
    d = ImageDraw.Draw(mosaic, "RGBA")
    colors = {"A": (255, 87, 34, 255),
              "n": (0, 168, 107, 255),
              "u": (45, 70, 185, 255)}
    for ch, pts in letter_latlon.items():
        c = colors[ch]
        px = [latlon_to_px(la, lo) for la, lo in pts]
        for a, b in zip(px, px[1:]):
            d.line((a[0], a[1], b[0], b[1]), fill=c, width=8)
        sx, sy = px[0]
        d.ellipse((sx - 12, sy - 12, sx + 12, sy + 12), fill=c, outline=(255, 255, 255, 255), width=3)
        ex, ey = px[-1]
        d.ellipse((ex - 12, ey - 12, ex + 12, ey + 12), fill=(10, 10, 10, 255), outline=(255, 255, 255, 255), width=3)

    # header strip
    header_h = 110
    final = Image.new("RGB", (mosaic.width, mosaic.height + header_h), "#FAF7F1")
    final.paste(mosaic, (0, header_h))
    d2 = ImageDraw.Draw(final)
    d2.rectangle((0, 0, final.width, 8), fill="#FF5722")
    def f(sz):
        for p in ("/System/Library/Fonts/HelveticaNeue.ttc",
                  "/System/Library/Fonts/Helvetica.ttc"):
            try:
                return ImageFont.truetype(p, sz)
            except OSError:
                pass
        return ImageFont.load_default()
    d2.text((30, 26), "ANU GPS ART  ·  PBEL CITY, HYDERABAD", font=f(26), fill="#0A0A0A")
    total_m = int(sum(path_length([(*p,) for p in pts])
                       for pts in letter_latlon.values()))
    d2.text((30, 64), f"total trace ≈ {total_m} m  ·  base map © OpenStreetMap",
            font=f(20), fill="#555")

    final.save(out_path, optimize=True)


# ---- GPX writer -----------------------------------------------------------

def gpx_for_letters(letter_latlon) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    segs = []
    for ch, pts in letter_latlon.items():
        rows = "\n".join(
            f'      <trkpt lat="{lat:.7f}" lon="{lon:.7f}"></trkpt>'
            for lat, lon in pts
        )
        segs.append(f'    <trkseg>\n      <!-- letter: {ch} -->\n{rows}\n    </trkseg>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="palantir-strava" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        f'  <metadata><name>Anu — GPS art</name><time>{now}</time></metadata>\n'
        '  <trk><name>Anu</name>\n' + "\n".join(segs) + "\n  </trk>\n</gpx>\n"
    )


# ---- entry ----------------------------------------------------------------

def build(anchor_lat: float, anchor_lon: float, scale: float = 4.0,
          snap_to_roads: bool = True,
          out_dir: Path | None = None) -> dict:
    out_dir = out_dir or Path("/Users/dhruvmehra/Desktop/proj/strava")
    letters_m = build_anu(scale=scale)

    # densify so OSRM has waypoints every ~40 m along the stroke
    letters_m = {ch: interpolate(pts, step_m=40) for ch, pts in letters_m.items()}

    # convert to lat/lon
    letter_latlon = {
        ch: [meters_to_latlon(x, y, anchor_lat, anchor_lon) for x, y in pts]
        for ch, pts in letters_m.items()
    }

    if snap_to_roads:
        snapped = {}
        for ch, pts in letter_latlon.items():
            print(f"  snapping letter {ch!r} to roads via OSRM ({len(pts)} waypoints)…")
            snapped[ch] = osrm_snap(pts)
        letter_latlon = snapped

    gpx = out_dir / "anu-route.gpx"
    gpx.write_text(gpx_for_letters(letter_latlon))

    png = out_dir / "anu-on-map.png"
    print(f"rendering basemap with route overlay…")
    render_with_basemap(letter_latlon, png)

    # rough distance: sum haversine over snapped pts
    def hav_km(a, b):
        R = 6371.0
        lat1, lon1 = math.radians(a[0]), math.radians(a[1])
        lat2, lon2 = math.radians(b[0]), math.radians(b[1])
        dlat = lat2 - lat1; dlon = lon2 - lon1
        x = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
        return 2 * R * math.asin(math.sqrt(x))
    total_km = sum(
        sum(hav_km(a, b) for a, b in zip(pts, pts[1:]))
        for pts in letter_latlon.values()
    )
    return {
        "gpx": str(gpx), "png": str(png),
        "total_m": int(total_km * 1000),
        "anchor": (anchor_lat, anchor_lon),
    }


if __name__ == "__main__":
    PBEL_LAT = 17.358
    PBEL_LON = 78.3716
    # offset the anchor SW a touch so the route sits clearly on the map around PBEL
    info = build(anchor_lat=PBEL_LAT - 0.0008,
                  anchor_lon=PBEL_LON - 0.0030,
                  scale=4.0)
    print()
    print(f"  total trace:   {info['total_m']} m drawn")
    print(f"  GPX file:      {info['gpx']}")
    print(f"  map preview:   {info['png']}")
