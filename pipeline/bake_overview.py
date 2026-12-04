"""Bake the static images for the fog preview on the main page (run once by hand; outputs are committed).

Both images use the main page's map grid: plain lon/lat over BBOX (same as sun_map), so the Swiss outline and
the home dot from index.html line up without reprojection.
  site/assets/ch-aerial.jpg  swisstopo SWISSIMAGE (WMTS, EPSG:3857, zoom 10), resampled, W x H px
  site/assets/ch-dem.png     Mapterhorn terrain (terrarium, zoom 9, 512 px tiles; swissALTI3D in CH),
                             W/2 x H/2 px, greyscale, height_m = value * 20 (20 m steps, max 5100 m)
Sources are free with attribution: © swisstopo, © Mapterhorn.

Usage: .venv/bin/python -I pipeline/bake_overview.py
"""
import io, math, pathlib, urllib.request

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
BBOX = (5.90, 45.78, 10.55, 47.84)          # lon0, lat0, lon1, lat1 (sun_map.BBOX)
W = 1400                                    # aerial width; height follows the main page's 0.684 lon factor
H = round(W * (BBOX[3] - BBOX[1]) / ((BBOX[2] - BBOX[0]) * 0.684))
CACHE = ROOT / "data/overview-tiles"
AERIAL = ("https://wmts.geo.admin.ch/1.0.0/ch.swisstopo.swissimage/default/current/3857/{z}/{x}/{y}.jpeg", 10, 256)
DEM = ("https://tiles.mapterhorn.com/{z}/{x}/{y}.webp", 9, 512)


def merc(lon, lat, z):
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n


def mosaic(src, w, h, decode=None):
    """Tiles covering BBOX -> array sampled (bilinear) on a w x h lon/lat grid. decode() runs per tile first
    (terrarium heights must be decoded before interpolating, or the R/G byte split smears up to 256 m)."""
    url, z, ts = src
    x0, y0 = merc(BBOX[0], BBOX[3], z)
    x1, y1 = merc(BBOX[2], BBOX[1], z)
    tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
    tiles = {}
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            p = CACHE / f"{z}-{tx}-{ty}-{url.split('/')[2]}.{url.rsplit('.', 1)[1]}"
            if not p.exists():
                req = urllib.request.Request(url.format(z=z, x=tx, y=ty), headers={"User-Agent": "sun-escape-bake/1"})
                p.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            a = np.asarray(Image.open(io.BytesIO(p.read_bytes())).convert("RGB"), np.float32)
            tiles[tx, ty] = decode(a) if decode else a
    big = np.zeros(((ty1 - ty0 + 1) * ts, (tx1 - tx0 + 1) * ts, 3), np.float32)
    for (tx, ty), a in tiles.items():
        big[(ty - ty0) * ts:(ty - ty0 + 1) * ts, (tx - tx0) * ts:(tx - tx0 + 1) * ts] = a
    lons = BBOX[0] + (np.arange(w) + 0.5) / w * (BBOX[2] - BBOX[0])
    lats = BBOX[3] - (np.arange(h) + 0.5) / h * (BBOX[3] - BBOX[1])
    gx = (merc(lons, 46.8, z)[0] - tx0) * ts - 0.5
    gy = (merc(8.0, lats, z)[1] - ty0) * ts - 0.5
    X, Y = np.meshgrid(gx, gy)
    xi, yi = np.clip(np.floor(X).astype(int), 0, big.shape[1] - 2), np.clip(np.floor(Y).astype(int), 0, big.shape[0] - 2)
    fx, fy = (X - xi)[..., None], (Y - yi)[..., None]
    return (big[yi, xi] * (1 - fx) * (1 - fy) + big[yi, xi + 1] * fx * (1 - fy)
            + big[yi + 1, xi] * (1 - fx) * fy + big[yi + 1, xi + 1] * fx * fy)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    out = ROOT / "site/assets"
    out.mkdir(parents=True, exist_ok=True)
    aerial = np.clip(mosaic(AERIAL, W, H), 0, 255).astype(np.uint8)
    Image.fromarray(aerial, "RGB").save(out / "ch-aerial.jpg", quality=78, optimize=True, progressive=True)
    terrarium = lambda a: np.repeat((a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768)[..., None], 3, axis=2)
    h = mosaic(DEM, W // 2, H // 2, terrarium)[..., 0]
    Image.fromarray(np.clip(np.round(h / 20), 0, 255).astype(np.uint8), "L").save(out / "ch-dem.png", optimize=True)
    kb = lambda f: (out / f).stat().st_size / 1024
    print(f"aerial {W}x{H} {kb('ch-aerial.jpg'):.0f} KB, dem {W // 2}x{H // 2} {kb('ch-dem.png'):.0f} KB, "
          f"height {h.min():.0f}..{h.max():.0f} m")


if __name__ == "__main__":
    main()
