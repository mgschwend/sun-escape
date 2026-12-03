"""Bake a small Swiss heightmap for the 3D fog view (static asset, run once by hand).

Source: AWS Terrain Tiles (Mapzen terrarium encoding), zoom 9 (~210 m/px at 47°N):
  height_m = R*256 + G + B/256 - 32768
Output: site/assets/dem.png, regular lon/lat grid over sun_map.BBOX, height in metres encoded as R*256 + G
(clamped to 0..65535), B = 255 inside Switzerland (outline from site/index.html), plus site/assets/dem.json with the grid size and bbox.

Usage: .venv/bin/python -I pipeline/bake_dem.py
"""
import json, math, pathlib, re, urllib.request

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
BBOX = (5.90, 45.78, 10.55, 47.84)  # same as sun_map.BBOX
Z = 9
STEP_LON, STEP_LAT = 0.0075, 0.005  # ~570 m x 560 m
TILES = ROOT / "data/terrarium"
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def tile_xy(lon, lat):
    n = 2 ** Z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def main():
    TILES.mkdir(parents=True, exist_ok=True)
    x0, y0 = tile_xy(BBOX[0], BBOX[3])
    x1, y1 = tile_xy(BBOX[2], BBOX[1])
    tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.float32)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            p = TILES / f"{Z}-{tx}-{ty}.png"
            if not p.exists():
                urllib.request.urlretrieve(URL.format(z=Z, x=tx, y=ty), p)
            a = np.asarray(Image.open(p).convert("RGB"), np.float32)
            h = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
            mosaic[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = h
    lons = np.arange(BBOX[0], BBOX[2] + 1e-9, STEP_LON)
    lats = np.arange(BBOX[3], BBOX[1] - 1e-9, -STEP_LAT)  # north to south
    gx = np.array([(tile_xy(lo, 46.8)[0] - tx0) * 256 for lo in lons])
    gy = np.array([(tile_xy(8, la)[1] - ty0) * 256 for la in lats])
    # bilinear sample
    X, Y = np.meshgrid(gx, gy)
    xi, yi = np.floor(X).astype(int), np.floor(Y).astype(int)
    fx, fy = X - xi, Y - yi
    m = mosaic
    h = (m[yi, xi] * (1 - fx) * (1 - fy) + m[yi, xi + 1] * fx * (1 - fy)
         + m[yi + 1, xi] * (1 - fx) * fy + m[yi + 1, xi + 1] * fx * fy)
    h = np.clip(np.round(h), 0, 65535).astype(np.uint16)
    rgb = np.zeros(h.shape + (3,), np.uint8)
    rgb[..., 0], rgb[..., 1] = h >> 8, h & 255
    ch = json.loads(re.search(r"const CH=(\[\[.*?\]\]);", (ROOT / "site/index.html").read_text(), re.S).group(1))
    from PIL import ImageDraw
    mask = Image.new("L", (len(lons), len(lats)), 0)
    ImageDraw.Draw(mask).polygon([((lo - BBOX[0]) / STEP_LON, (BBOX[3] - la) / STEP_LAT) for lo, la in ch], fill=255)
    rgb[..., 2] = np.asarray(mask)
    out = ROOT / "site/assets"
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, "RGB").save(out / "dem.png", optimize=True)
    (out / "dem.json").write_text(json.dumps({
        "source": "AWS Terrain Tiles (terrarium, zoom 9), resampled", "bbox": BBOX,
        "w": int(h.shape[1]), "h": int(h.shape[0]), "step": [STEP_LON, STEP_LAT],
        "encoding": "height_m = R*256 + G; B=255 inside CH", "max_m": int(h.max())}))
    print(f"{h.shape[1]}x{h.shape[0]}, max {h.max()} m, min {h.min()} m, "
          f"{(out / 'dem.png').stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
