"""Hourly sunshine forecast for every Swiss postal-code point, split for on-demand loading.

Source: MeteoSwiss OGD local forecasting, param sre000h0 (sunshine minutes per hour, UTC), ~30 MB per run,
all ~5800 points. Kept: point_type_id 2 = postal-code centres (4071 points, 3194 postal codes).
point_id alone is NOT unique (89 ids repeat across point types), so rows are filtered on (id, type).

Output (site/data/):
  places.json        run, first timestamp, hours, and [point_id, postal_code, name, lat, lon, alt] per place
  sun/<NN>.json      {run_utc, start_utc, sun: {point_id: [minutes per hour]}} for postal codes starting with NN (~85 files)
Value at timestamp t = sunshine minutes in the hour ending at t (UTC); checked on summit sunrise/sunset 2026-11-14.

Usage: python3 pipeline/reduce_forecast.py
"""
import csv, io, json, pathlib, shutil, sys, time, urllib.request
from collections import defaultdict

STAC = "https://data.geo.admin.ch/api/stac/v1/collections/ch.meteoschweiz.ogd-local-forecasting"
META_URL = "https://data.geo.admin.ch/ch.meteoschweiz.ogd-local-forecasting/ogd-local-forecasting_meta_point.csv"
PARAM = "sre000h0"
PTYPE = "2"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "site/data"


def get_json(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def latest_asset():
    """Newest sunshine file: items are one per day; pick the latest run inside the newest day that has one."""
    items = get_json(f"{STAC}/items?limit=10")["features"]
    for item in sorted(items, key=lambda f: f["id"], reverse=True):
        assets = get_json(f"{STAC}/items/{item['id']}")["assets"]
        runs = sorted(k for k in assets if k.endswith(f".{PARAM}.csv"))
        if runs:
            return runs[-1], assets[runs[-1]]["href"]
    sys.exit("no sunshine file found in the latest items")


def places():
    with urllib.request.urlopen(META_URL, timeout=60) as r:
        rows = csv.DictReader(io.StringIO(r.read().decode("latin-1")), delimiter=";")
        return {p["point_id"]: [int(p["point_id"]), p["postal_code"], p["point_name"],
                                round(float(p["point_coordinates_wgs84_lat"]), 4),
                                round(float(p["point_coordinates_wgs84_lon"]), 4),
                                round(float(p["point_height_masl"]))]
                for p in rows if p["point_type_id"] == PTYPE}


def stream_rows(url, wanted):
    """Stream the CSV line by line, keep the wanted point type. Never holds the whole file."""
    out = defaultdict(list)
    with urllib.request.urlopen(url, timeout=300) as r:
        reader = csv.reader(io.TextIOWrapper(r, encoding="latin-1", newline=""), delimiter=";")
        header = next(reader)
        assert header[:3] == ["point_id", "point_type_id", "Date"] and header[3] == PARAM, header
        for pid, ptype, date, val in reader:
            if ptype == PTYPE and pid in wanted:
                out[pid].append((date, int(val) if val else None))
    return out


def main():
    t0 = time.time()
    meta = places()
    name, url = latest_asset()
    rows = stream_rows(url, meta.keys())
    missing = meta.keys() - rows.keys()
    if len(missing) > len(meta) * 0.02:
        sys.exit(f"{len(missing)} of {len(meta)} postal-code points missing from {name}")
    starts, series = set(), {}
    for pid, r in rows.items():
        r.sort()
        dates = [d for d, _ in r]
        assert len(dates) == len(set(dates)), f"duplicate timestamps for point {pid}"
        starts.add((dates[0], len(dates)))
        series[pid] = [v for _, v in r]
    assert len(starts) == 1, f"points differ in start/length: {sorted(starts)[:5]}"
    start, hours = starts.pop()

    sun = OUT / "sun"
    shutil.rmtree(sun, ignore_errors=True)
    sun.mkdir(parents=True)
    chunks = defaultdict(dict)
    for pid, vals in series.items():
        chunks[meta[pid][1][:2]][pid] = vals
    run = name.split(".")[2]
    for key, d in chunks.items():
        (sun / f"{key}.json").write_text(json.dumps({"run_utc": run, "start_utc": start, "sun": d}, separators=(",", ":")))
    kept = sorted((meta[p] for p in series), key=lambda p: (p[1], p[2]))
    (OUT / "places.json").write_text(json.dumps({
        "source": "MeteoSwiss local forecast (OGD), sre000h0, postal-code points",
        "run_utc": run, "file": name, "start_utc": start, "hours": hours,
        "interval": "value at timestamp t = sunshine minutes in the hour ending at t (UTC)",
        "fields": ["point_id", "postal_code", "name", "lat", "lon", "alt"], "places": kept,
    }, ensure_ascii=False, separators=(",", ":")))
    size = sum(f.stat().st_size for f in sun.iterdir()) / 1024
    print(f"{name}: {len(series)} places ({len(missing)} missing), {hours} h, {len(chunks)} chunks "
          f"{size:.0f} KB, places.json {(OUT / 'places.json').stat().st_size / 1024:.0f} KB, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
