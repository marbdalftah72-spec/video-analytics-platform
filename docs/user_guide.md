# User Guide

## Concepts

- **Camera** — a registered video source with an id, name, location,
  frame rate, and status (`online`, `offline`, `maintenance`).
- **Zone** — a polygon inside one camera's view, in normalised
  [0, 1] coordinates. Optionally restricted to certain labels and a
  capacity. A detection is "in" the zone when the bottom-center of
  its bounding box falls inside the polygon.
- **Detection** — one object in one frame: label, confidence, box.
- **Track** — the same object followed across frames by IoU
  association. Tracks give you unique counts and dwell time.
- **Event** — something that happened: zone enter/exit, capacity
  breach, loitering, camera status change.
- **Rule / Alert** — a rule matches events and raises alerts,
  de-duplicated by a cooldown. Alerts are acknowledged and resolved
  by operators.

## Walkthrough

### 1. Register cameras and zones

```python
from video_analytics import VideoAnalyticsAPI

api = VideoAnalyticsAPI()
api.create_camera("cam-01", "Main Entrance", location="Lobby")
api.create_zone("zone-lobby", "cam-01", "Lobby",
                [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
                capacity=10, labels=["person"])
```

### 2. Add alert rules

```python
api.create_rule("Lobby over capacity", "count_threshold",
                zone_id="zone-lobby", severity="warning",
                cooldown_seconds=60)
api.create_rule("Long loitering", "loitering", severity="info")
```

### 3. Feed detections

From your detector, per frame:

```python
api.ingest({"camera_id": "cam-01", "frame_index": 1,
            "timestamp": "2026-01-01T09:00:01Z",
            "detections": [{"label": "person", "confidence": 0.93,
                            "bbox": [0.30, 0.50, 0.38, 0.82]}]})
```

Or in bulk from files: `api.ingest_jsonl(text)`, `api.ingest_csv(text)`,
or the CLI `analyze` command. To explore without a detector, use
`video_analytics.ingestion.synthetic_frames`.

### 4. Inspect results

```python
api.get_metrics()                 # totals, by label/camera, dwell...
api.list_events(event_type="zone_enter")
api.list_alerts(open_only=True)
api.heatmap()                     # where detections concentrate
print(api.generate_report(fmt="markdown"))
```

### 5. Handle alerts

```python
for alert in api.list_alerts(open_only=True)["items"]:
    api.acknowledge_alert(alert["alert_id"], by="operator-1")
    # ... investigate ...
    api.resolve_alert(alert["alert_id"])
```

### 6. Persist and prune

```python
api.save("snapshot.json")
api = VideoAnalyticsAPI.load("snapshot.json")
api.prune()   # removes detections/events past retention_days
```

## Tuning

`PlatformConfig` controls the pipeline:

| Setting | Default | Effect |
| --- | --- | --- |
| `min_confidence` | 0.45 | Detections below this are dropped |
| `nms_iou_threshold` | 0.50 | Overlap above this suppresses a box |
| `tracker_iou_threshold` | 0.30 | Minimum IoU to continue a track |
| `tracker_max_missed` | 10 | Frames a track survives unseen |
| `loitering_seconds` | 120 | Dwell time that raises a loitering event |
| `alert_cooldown_seconds` | 60 | Default rule cooldown |
| `retention_days` | 30 | Age limit used by `prune()` |
| `enabled_labels` | all | Labels allowed through the pipeline |

Environment overrides: `VA_MIN_CONFIDENCE`, `VA_NMS_IOU_THRESHOLD`,
`VA_TRACKER_IOU_THRESHOLD`, `VA_TRACKER_MAX_MISSED`,
`VA_LOITERING_SECONDS`, `VA_RETENTION_DAYS` via
`PlatformConfig.from_env()`.

## Troubleshooting

- **`ValidationError: bbox ...`** — coordinates must be in [0, 1]
  with `x_max > x_min` and `y_max > y_min`. Convert pixel boxes by
  dividing by frame width/height.
- **No zone events** — check the zone polygon covers where the
  box's *bottom-center* lands, the zone's label filter includes the
  detection label, and the detection survived the confidence filter.
- **Tracks fragmenting** — lower `tracker_iou_threshold` or raise
  `tracker_max_missed` for fast motion / occlusions.
- **Too many alerts** — increase the rule's `cooldown_seconds`.
- **`PermissionDenied`** — pass a higher `role=`; see the role table
  in `docs/api.md`.
