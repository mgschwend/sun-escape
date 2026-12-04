"""Rough Hochnebel (low stratus) top per hour and day, from the MeteoSwiss local forecast (sre000h0).

Idea: under the stratus the postal-code points get no sun, above it they do. North of the Alps, per hour,
share(band) = fraction of points in a 100 m altitude band with >= 30 sunshine minutes.
  fog top : lowest band from 400 m where this band and the next (each >= 5 points) are >= 50 % sunny
  fog hour: share below 600 m < 30 % and a fog top was found
Per day: Hochnebel only if it lasts all day: in every hour ending 10..14 UTC (11-16 local) the lowlands stay
grey (share below 600 m < 30 %; at least 3 such hours in the file), and a fog top was found in >= 2 of them.
top = median of those tops. Fog that lifts at midday does not count. (The last hour often has no top: low sun
leaves the hills under 30 sunny minutes too, so it only has to stay grey below.)
One number for all of northern Switzerland; thresholds are first guesses (spike).

Output: site/data/fogtop.json
Usage: python3 pipeline/fog_top.py
"""
import json, statistics, sys
from collections import defaultdict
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
    hours, days, grey = [], defaultdict(list), defaultdict(list)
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
        hours.append({"ts": ts, "low": round(lo, 2), "high": round(hi, 2), "fog": fog, "top_m": top})
        grey[ts[:8]].append(lo is not None and lo < 0.3)
        if top:
            days[ts[:8]].append(top)
    out = []
    for d in sorted({h["ts"][:8] for h in hours}):
        tops = days.get(d, [])
        all_day = len(grey[d]) >= 3 and all(grey[d]) and len(tops) >= 2
        out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "fog": all_day,
                    "top_m": int(statistics.median(tops)) if all_day else None,
                    "fog_hours": len(tops), "grey_hours": sum(grey[d]), "hours": len(grey[d])})
    (rf.OUT / "fogtop.json").write_text(json.dumps({"file": name, "days": out, "hours": hours}, indent=1))
    for d in out:
        print(d)


if __name__ == "__main__":
    sys.exit(main())
