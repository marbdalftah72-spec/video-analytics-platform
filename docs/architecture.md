# Architecture

## Overview

The platform is a layered, dependency-free Python package. Data flows
in one direction per frame; every layer is independently testable.

```
detector output (dict / JSON / JSONL / CSV)
        │
        ▼
  ingestion.py     parse + validate into Frame/Detection objects
        │
        ▼
  pipeline.py      filter → NMS → track → zones → events → alerts
        │                │        │        │         │         │
        │           detection  tracking  zones    events    alerts
        ▼
  storage.py       Store: cameras, zones, detections, events,
                   rules, alerts (+ JSON snapshots, pruning)
        │
        ├── metrics.py / aggregation.py   summaries, heatmaps, series
        ├── query.py                      filter/search/paginate
        ├── reporting.py / export.py      text/MD/HTML/JSON, CSV/JSONL
        └── api.py / cli.py               facades for hosts and humans
```

## Design decisions

- **Standard library only.** The package runs anywhere Python 3.10+
  runs, with no installation step. Persistence is a JSON snapshot;
  the `Store` interface is small enough to swap for a database later.
- **Normalised coordinates.** Bounding boxes and zone polygons use
  [0, 1] image coordinates, so analytics are resolution-independent.
  Zone membership uses the box's bottom-center point (where a person
  "stands"), the standard convention in video analytics.
- **Greedy IoU tracking.** Detections are matched to live tracks of
  the same label/camera by descending IoU. This is the association
  step of SORT-style trackers without motion prediction; it is
  deterministic, explainable, and sufficient for counting, dwell,
  and zone analytics. `Tracker.iou_threshold` and `max_missed` tune
  identity persistence across occlusions.
- **Alert cooldowns.** A rule fires at most once per cooldown window
  per camera/zone pair, preventing alert storms from persistent
  conditions while still re-alerting if the condition continues.
- **Validation at the boundary.** Every public entry point validates
  ids, names, confidences, boxes, polygons, and pagination before
  anything is stored (`validation.py` raises `ValidationError`).
- **Role policy, not authentication.** `access.py` maps actions to a
  minimum role (viewer/operator/admin). Who the caller is remains
  the host application's responsibility.

## Modules

| Module | Responsibility |
| --- | --- |
| `models` | Dataclasses + enums, JSON round-tripping, box geometry |
| `validation` | Input checks shared by API, store, and ingestion |
| `config` | `PlatformConfig`: thresholds, retention, env overrides |
| `storage` | `Store` repository, snapshots, retention pruning |
| `ingestion` | Payload parsing (dict/JSON/JSONL/CSV), synthetic scene |
| `detection` | Confidence/label/size filters, NMS, de-duplication |
| `tracking` | IoU multi-object tracker with retirement |
| `zones` | Occupancy, capacity, enter/exit `ZoneMonitor` |
| `events` | Capacity, loitering, zone-transition, status events |
| `alerts` | Rule evaluation, cooldowns, acknowledge/escalate/resolve |
| `metrics` | Summaries, confidence/dwell stats, heatmaps, series |
| `aggregation` | Grouping, rolling windows, period comparison |
| `query` | Filtering, text search, sorting, pagination |
| `export` | CSV / JSON / JSONL serialisation |
| `reporting` | Text / Markdown / HTML / JSON reports |
| `access` | Role hierarchy and per-action policy |
| `pipeline` | Per-frame orchestration and frame results |
| `api` | `VideoAnalyticsAPI` facade |
| `cli` | `demo`, `analyze`, `health`, `metrics` commands |

## Extending

- **New detector:** emit the documented frame dict shape (see
  `docs/api.md`) or call `api.ingest_csv` / `api.ingest_jsonl`.
- **New event type:** add it to `EventType`, generate it in
  `events.py` or the pipeline, and rules can match it immediately.
- **Database persistence:** implement the `Store` surface
  (`add_*`, dict-like collections, `counts`, `prune`) against your
  database and pass it to `VideoAnalyticsAPI(store=...)`.
- **HTTP transport:** wrap `VideoAnalyticsAPI` methods; they already
  accept/return JSON-friendly dicts and raise typed errors
  (`ValidationError`, `PermissionDenied`, `KeyError`).
