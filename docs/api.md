# API Reference

`VideoAnalyticsAPI` is the single entry point. All return values are
JSON-friendly dicts/lists/strings. Mutating methods accept a `role`
keyword (`"viewer"`, `"operator"`, `"admin"`; defaults are chosen so
local/library use works without ceremony).

## Construction

```python
from video_analytics import VideoAnalyticsAPI, PlatformConfig

api = VideoAnalyticsAPI()                                   # defaults
api = VideoAnalyticsAPI(config=PlatformConfig(min_confidence=0.6))
api = VideoAnalyticsAPI.load("snapshot.json")               # restore
```

## Registry

| Method | Role | Description |
| --- | --- | --- |
| `create_camera(camera_id, name, location="", stream_url="", fps=15.0, tags=None)` | admin | Register a camera |
| `list_cameras()` | — | All cameras |
| `set_camera_status(camera_id, status)` | admin | `online`/`offline`/`maintenance`; emits a status event |
| `create_zone(zone_id, camera_id, name, polygon, capacity=None, labels=None)` | admin | Polygon of `[x, y]` pairs in [0, 1] |
| `list_zones(camera_id=None)` | — | Zones, optionally per camera |
| `create_rule(name, event_type, severity="warning", camera_id=None, zone_id=None, label=None, threshold=None, cooldown_seconds=None)` | admin | Alert rule |
| `list_rules()` | — | All rules |

Event types: `object_detected`, `zone_enter`, `zone_exit`,
`count_threshold`, `loitering`, `camera_offline`, `camera_online`,
`motion`. Severities: `info`, `warning`, `critical`.
Labels: `person`, `vehicle`, `bicycle`, `animal`, `bag`, `package`,
`unknown` (unrecognised labels coerce to `unknown`).

## Ingestion

```python
api.ingest(payload)        # frame dict, detection dict, or list of either
api.ingest_jsonl(text)     # one frame/detection JSON object per line
api.ingest_csv(text)       # header: camera_id,frame_index,timestamp,
                           # label,confidence,x_min,y_min,x_max,y_max
```

Frame payload shape:

```json
{
  "camera_id": "cam-01",
  "frame_index": 42,
  "timestamp": "2026-01-01T09:00:42Z",
  "detections": [
    {"label": "person", "confidence": 0.93, "bbox": [0.30, 0.50, 0.38, 0.82]},
    {"label": "vehicle", "confidence": 0.88,
     "bbox": {"x_min": 0.6, "y_min": 0.3, "x_max": 0.8, "y_max": 0.5}}
  ]
}
```

Each ingest call returns counts: frames processed, detections kept
vs dropped (filtering + NMS), events, and alerts created.
Ingestion requires the `operator` role or above.

## Queries

```python
api.list_detections(camera_id=None, label=None, min_confidence=None,
                    page=1, page_size=None)
api.list_events(camera_id=None, event_type=None, zone_id=None,
                search=None, page=1, page_size=None)
api.list_alerts(open_only=False, severity=None, page=1, page_size=None)
api.list_tracks(camera_id=None)
```

List methods return `{"items": [...], "page": n, "page_size": n,
"total": n, "pages": n}`.

## Alerts

```python
api.acknowledge_alert(alert_id, by="operator")   # operator+
api.resolve_alert(alert_id)                      # operator+
```

## Metrics, reports, export

```python
api.health()                  # status, counts, pipeline stats
api.get_metrics()             # platform summary dict
api.camera_metrics("cam-01")  # per-camera summary
api.heatmap(cols=8, rows=6)   # grid of detection-center counts
api.generate_report(fmt="text")      # text | markdown | html | json
api.export_detections(fmt="csv")     # csv | json | jsonl
api.export_events(fmt="csv")         # csv | json
```

## Persistence and maintenance

```python
api.save("snapshot.json")
api.prune()                   # admin; drops data past retention_days
```

## Errors

- `video_analytics.validation.ValidationError` — bad input
  (ids, confidences, boxes, polygons, pagination, payload shape).
- `video_analytics.access.PermissionDenied` — role too low.
- `KeyError` — unknown camera/alert id.
- `ValueError` — duplicates, unknown report/export format, bad enum.
