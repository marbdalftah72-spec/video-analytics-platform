# Video Analytics Platform

A dependency-free Python platform for video analytics: camera and zone
registries, object-detection post-processing, multi-object tracking,
zone occupancy and enter/exit analytics, event generation, rule-based
alerting with cooldowns, metrics and heatmaps, reporting in four
formats, CSV/JSON export, JSON persistence, role-based access checks,
a CLI, and an API-like facade you can embed in any host application.

**Python 3.10+ · standard library only · MIT licensed**

## Why

Real video-analytics stacks are usually a detector model glued to a
pile of services. This project implements the parts *around* the
detector — the part that turns per-frame bounding boxes into tracks,
zone events, alerts, and reports — as a clean, testable, embeddable
library. Feed it detections from any model (or the built-in synthetic
scene) as dicts, JSON, JSON Lines, or CSV.

## Quick start

```bash
cd project21-video-analytics-platform
python3 -m video_analytics demo
python3 -m video_analytics demo --frames 60 --format markdown
python3 -m video_analytics health
python3 -m video_analytics metrics --frames 30
python3 -m video_analytics analyze examples/frames.json
python3 -m video_analytics analyze examples/detections.csv --export out.csv
```

No installation step is required; run from the project root. A
`pyproject.toml` is included if you prefer `pip install -e .`, which
also provides a `video-analytics` console script.

## Library usage

```python
from video_analytics import VideoAnalyticsAPI
from video_analytics.ingestion import synthetic_frames

api = VideoAnalyticsAPI()
api.create_camera("cam-01", "Main Entrance", location="Lobby")
api.create_zone("zone-lobby", "cam-01", "Lobby",
                [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
                capacity=10, labels=["person"])
api.create_rule("Lobby over capacity", "count_threshold",
                zone_id="zone-lobby", severity="warning")

api.pipeline.process_frames(synthetic_frames("cam-01", frames=60))
# ... or ingest your own detector output:
api.ingest({"camera_id": "cam-01", "frame_index": 61,
            "timestamp": "2026-01-01T09:01:01Z",
            "detections": [{"label": "person", "confidence": 0.93,
                            "bbox": [0.30, 0.50, 0.38, 0.82]}]})

print(api.get_metrics())
print(api.generate_report(fmt="markdown"))
page = api.list_detections(label="person", page=1, page_size=20)
api.save("snapshot.json")
```

## What happens to each frame

1. **Filtering** — confidence threshold and enabled-label list
   (`PlatformConfig`, overridable via `VA_*` environment variables).
2. **Non-maximum suppression** — per-label greedy NMS by IoU.
3. **Tracking** — greedy IoU association assigns stable `track_id`s;
   stale tracks retire after a configurable number of missed frames.
4. **Zones** — bottom-center point-in-polygon tests drive
   enter/exit transitions and occupancy counts.
5. **Events** — zone transitions, capacity breaches, loitering
   (dwell-time threshold), and camera status changes.
6. **Alerts** — rules match events by type/camera/zone/label with
   per-rule cooldown de-duplication; alerts support
   acknowledge / escalate / resolve.

## Project layout

```
video_analytics/
  models.py       cameras, zones, detections, tracks, events, rules, alerts
  validation.py   input validation for every public entry point
  config.py       PlatformConfig (dict / JSON / environment)
  storage.py      in-memory store + JSON snapshots + retention pruning
  ingestion.py    dict / JSON / JSONL / CSV parsing + synthetic scene
  detection.py    filtering, NMS, de-duplication, histograms
  tracking.py     IoU multi-object tracker
  zones.py        occupancy, capacity, enter/exit monitor
  events.py       event generation (capacity, loitering, status)
  alerts.py       rule evaluation, cooldowns, alert lifecycle
  metrics.py      summaries, dwell, throughput, heatmaps, time series
  aggregation.py  grouping, rolling windows, period comparison
  query.py        filtering, search, sorting, pagination
  export.py       CSV / JSON / JSONL export
  reporting.py    text / Markdown / HTML / JSON reports
  access.py       viewer / operator / admin role policy
  pipeline.py     frame processing orchestration
  api.py          API-like facade (VideoAnalyticsAPI)
  cli.py          command-line interface
tests/            unittest suite (70+ tests)
docs/             architecture, API, CLI, and user guide
examples/         sample frames.json, detections.csv, demo script
```

## Configuration

```python
from video_analytics import PlatformConfig, VideoAnalyticsAPI

config = PlatformConfig(min_confidence=0.6, loitering_seconds=90,
                        tracker_max_missed=15, retention_days=14)
api = VideoAnalyticsAPI(config=config)
```

Or from the environment: `VA_MIN_CONFIDENCE=0.6 VA_RETENTION_DAYS=14`
with `PlatformConfig.from_env()`.

## Roles

Mutating API calls take a `role` argument (`viewer` < `operator` <
`admin`). Viewers read and report; operators ingest and handle
alerts; admins manage cameras/zones/rules and prune old data.
Authentication itself belongs to the host application.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Documentation

- [Architecture](docs/architecture.md)
- [API reference](docs/api.md)
- [CLI reference](docs/cli.md)
- [User guide](docs/user_guide.md)

## License

MIT — see [LICENSE](LICENSE).


## 📸 Project Snapshot

![Video Analytics Platform project cover](https://capsule-render.vercel.app/api?type=waving&color=0:0f2027,50:203a43,100:2c5364&height=160&section=header&text=Video%20Analytics%20Platform&fontSize=38&fontColor=ffffff&animation=fadeIn)

![Video Analytics Platform repository card](https://github-readme-stats.vercel.app/api/pin/?username=marbdalftah72-spec&repo=video-analytics-platform&theme=tokyonight&hide_border=true)

[🌐 Portfolio](https://marbdalftah72-spec.github.io/portfolio/) · [🐙 GitHub Profile](https://github.com/marbdalftah72-spec)
