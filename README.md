# Sun Escape

Sun dashboard on MeteoSwiss open data: sunshine maps for the next 5 days, an hourly sun animation, and (optionally) the forecast for a place the visitor picks from all Swiss postal codes. The choice is stored only in the browser.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
python3 pipeline/reduce_forecast.py          # ~2 s  -> site/data/places.json (190 KB) + sun/NN.json (83 files, 1.9 MB)
.venv/bin/python pipeline/sun_map.py         # ~10 s -> site/data/sunmap-*.png + sunmap.json
.venv/bin/python pipeline/sun_frames.py      # ~30 s, ~60 MB downloads -> site/data/sunh-*.png (~55 frames, ~1.2 MB) + sunframes.json
python3 -m http.server 8766 -d site          # open http://localhost:8766
```

## Pieces

| File | What |
|---|---|
| `pipeline/reduce_forecast.py` | streams the newest ~30 MB `sre000h0` CSV, keeps all 4,071 postal-code points, splits them by the first two postal-code digits so the page loads one ≤70 KB file for the chosen place |
| `pipeline/sun_map.py` | `DURSUN` control run → PNG per day, stitched from a chain of runs: ICON-CH1 (1 km, today + tomorrow), then ICON-CH2 (2 km, up to ~day 5) |
| `pipeline/sun_frames.py` | `DURSUN` per daylight hour (difference of consecutive steps, freshest run per hour) → one PNG per hour for the animation, 5 days |
| `site/index.html` | dashboard: place picker on first visit (any postal code, or "no location"), banner + 9-day strip for the chosen place, 5 day maps, fog preview (static aerial map + fog-height slider, tap → `fog.html`), hourly sun animation; reads `data/*.json` |
| `pipeline/fog_top.py` | rough Hochnebel top per hour/day from the same local forecast: under the stratus the postal-code points get no sun, above it they do → `data/fogtop.json` (one number for northern Switzerland) |
| `pipeline/bake_overview.py` | run once by hand: SWISSIMAGE aerial photo + Mapterhorn elevation on the page's map grid → `site/assets/ch-aerial.jpg`, `ch-dem.png` (committed) |
| `site/fog.html` | zoomable fog map: swisstopo aerial imagery map (MapLibre), fog painted below the chosen height; 3D view with a flat fog sea on Mapterhorn terrain; `?top=NNN` sets the height |

## Findings (verified 2026-11-10)

- **`point_id` is not unique**: 89 ids repeat across point types (711 = Säntis POI *and* Flühli LU station). Key on `(point_id, point_type_id)`.
- **`sre000h0` at timestamp t = sunshine minutes in the hour ending at t (UTC)**: summit values on 14 Nov are 35 min in 06–07 UTC (sunrise) and 50 min in 15–16 UTC (sunset).
- **The sunshine file is ~30 MB per hourly run and is served uncompressed**, even when gzip is requested.
- **The DURSUN STAC item `datetime` is the valid time**, not the run time. Filter by `forecast:reference_datetime` client-side; the search API only accepts `title`/`created`/... in `query`.
- **A single morning run can be badly wrong on fog days**: the 03Z run gave Winterthur 0 h, but later runs gave 2.6 h. Hence the stitched chain of runs.
- **The local forecast's already-past hours didn't match measurements today**. At 6 SwissMetNet stations the mean error was 1.9 h for the local forecast vs 0.5 h for the stitched map. That's 1 day and 6 stations; the cause is unknown.

## Deploy

`.github/workflows/build.yml` runs every 3 h (minute 35), on push to `main` and on demand. It builds `site/data/` and deploys `site/` to GitHub Pages. Generated data isn't committed. If the repo has been quiet for 45 days, a scheduled run pushes an empty commit, because GitHub disables scheduled workflows after 60 days without activity.

## Not built yet

SwissMetNet "measured today" / last day with ≥ 2 h sun · OJP travel times · fog-top inference.
