"""Rough Hochnebel (low stratus) top per hour and day, from the MeteoSwiss local forecast (sre000h0).

Idea: under the stratus the postal-code points get no sun, above it they do. North of the Alps, per hour,
share(band) = fraction of points in a 100 m altitude band with >= 30 sunshine minutes.
  fog top : lowest band from 400 m where this band and the next (each >= 5 points) are >= 50 % sunny
  fog hour: share below 600 m < 30 % and a fog top was found
grey hour: share below 600 m < 30 % (the lowlands stay grey)
Per day, over the hours ending 10..14 UTC (11-16 local; values are sunshine minutes of the hour ending at ts):
  all_day : every hour grey (>= 3 hours in the file) and a fog top in >= 2 of them; top = median of the tops.
            (The last hour often has no top: low sun leaves the hills under 30 sunny minutes too.)
  clears  : not all day, but the day starts grey and >= 2 of those first grey hours have a top: a fog sea
            until midday. clears = local end of the last grey hour ("13:00"); top = median of those tops.
  fog     : all_day or clears (a fog sea that day at all).
One number for all of northern Switzerland; thresholds are first guesses (spike).

Output: site/data/fogtop.json
Usage: python3 pipeline/fog_top.py
"""
import json, statistics, sys
from collections import defaultdict
from datetime import datetime, timezone
from itertools import takewhile
from zoneinfo import ZoneInfo
import reduce_forecast as rf

NORTH = lambda lat, lon: lat > 46.75 and 6.6 < lon < 9.7


def main():
    meta = rf.places()
    name, url = rf.latest_asset()
    rows = rf.stream_rows(url, meta.keys())
    by_hour = defaultdict(lambda: defaultdict(list))  # ts -> band -> [sunny?]
    for pid, r in rows.items():
        _, _, _, lat, lon, alt = meta[pid]
        if not NORTH(lat, lon):
            continue
        for ts, v in r:
            if v is not None and 10 <= int(ts[8:10]) <= 14:
                by_hour[ts][alt // 100 * 100].append(v >= 30)
    share = lambda b: sum(b) / len(b) if b else None
    hours = []
    for ts in sorted(by_hour):
        bands = by_hour[ts]
        low = [x for a, v in bands.items() if a < 600 for x in v]
        high = [x for a, v in bands.items() if a >= 1000 for x in v]
        lo, hi = share(low), share(high)
        top = None
        for a in range(400, 2000, 100):
            b1, b2 = bands.get(a, []), bands.get(a + 100, [])
            if len(b1) >= 5 and len(b2) >= 5 and share(b1) >= 0.5 and share(b2) >= 0.5:
                top = a
                break
        fog = lo is not None and lo < 0.3 and top is not None
        top = top if fog else None
        grey = lo is not None and lo < 0.3
        hours.append({"ts": ts, "low": round(lo, 2) if lo is not None else None, "high": round(hi, 2) if hi is not None else None,
                      "grey": grey, "fog": fog, "top_m": top})
    out = []
    for d in sorted({h["ts"][:8] for h in hours}):
        hs = [h for h in hours if h["ts"][:8] == d]
        tops = [h["top_m"] for h in hs if h["top_m"]]
        lead = list(takewhile(lambda h: h["grey"], hs))
        lead_tops = [h["top_m"] for h in lead if h["top_m"]]
        all_day = len(hs) >= 3 and len(lead) == len(hs) and len(tops) >= 2
        clears = None
        if not all_day and len(lead_tops) >= 2:
            end = datetime.strptime(lead[-1]["ts"], "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
            clears = end.astimezone(ZoneInfo("Europe/Zurich")).strftime("%H:%M")
        use = tops if all_day else lead_tops if clears else []
        out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "fog": bool(use), "all_day": all_day, "clears": clears,
                    "top_m": int(statistics.median(use)) if use else None,
                    "grey_hours": sum(h["grey"] for h in hs), "hours": len(hs)})
    (rf.OUT / "fogtop.json").write_text(json.dumps({"file": name, "days": out, "hours": hours}, indent=1))
    for d in out:
        print(d)


if __name__ == "__main__":
    sys.exit(main())
