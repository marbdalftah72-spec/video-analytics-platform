"""Persistence: an in-memory store plus JSON file snapshots.

The store keeps every entity collection in dictionaries keyed by id.
``save`` writes one JSON document; ``load`` rebuilds typed objects.
No database server is required, which keeps the project runnable
anywhere Python 3.10+ runs.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import Alert, Camera, Detection, Event, Rule, Zone
from .validation import (validate_camera, validate_detection, validate_rule,
                         validate_zone)


class Store:
    """Central repository for all platform entities."""

    def __init__(self) -> None:
        self.cameras: dict[str, Camera] = {}
        self.zones: dict[str, Zone] = {}
        self.detections: dict[str, Detection] = {}
        self.events: dict[str, Event] = {}
        self.rules: dict[str, Rule] = {}
        self.alerts: dict[str, Alert] = {}

    # -- cameras ---------------------------------------------------------
    def add_camera(self, camera: Camera) -> Camera:
        validate_camera(camera)
        if camera.camera_id in self.cameras:
            raise ValueError(f"camera already exists: {camera.camera_id}")
        self.cameras[camera.camera_id] = camera
        return camera

    def get_camera(self, camera_id: str) -> Camera:
        try:
            return self.cameras[camera_id]
        except KeyError:
            raise KeyError(f"unknown camera: {camera_id}") from None

    def remove_camera(self, camera_id: str) -> Camera:
        camera = self.get_camera(camera_id)
        del self.cameras[camera_id]
        self.zones = {k: z for k, z in self.zones.items()
                      if z.camera_id != camera_id}
        return camera

    # -- zones -----------------------------------------------------------
    def add_zone(self, zone: Zone) -> Zone:
        validate_zone(zone)
        self.get_camera(zone.camera_id)
        if zone.zone_id in self.zones:
            raise ValueError(f"zone already exists: {zone.zone_id}")
        self.zones[zone.zone_id] = zone
        return zone

    def zones_for_camera(self, camera_id: str) -> list[Zone]:
        return [z for z in self.zones.values() if z.camera_id == camera_id]

    # -- detections / events / rules / alerts ----------------------------
    def add_detection(self, detection: Detection) -> Detection:
        validate_detection(detection)
        self.detections[detection.detection_id] = detection
        return detection

    def add_event(self, event: Event) -> Event:
        self.events[event.event_id] = event
        return event

    def add_rule(self, rule: Rule) -> Rule:
        validate_rule(rule)
        if rule.rule_id in self.rules:
            raise ValueError(f"rule already exists: {rule.rule_id}")
        self.rules[rule.rule_id] = rule
        return rule

    def add_alert(self, alert: Alert) -> Alert:
        self.alerts[alert.alert_id] = alert
        return alert

    # -- maintenance -----------------------------------------------------
    def counts(self) -> dict[str, int]:
        return {"cameras": len(self.cameras), "zones": len(self.zones),
                "detections": len(self.detections), "events": len(self.events),
                "rules": len(self.rules), "alerts": len(self.alerts)}

    def prune(self, retention_days: int,
              now: datetime | None = None) -> dict[str, int]:
        """Drop detections/events/alerts older than the retention window."""
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
        removed = {"detections": 0, "events": 0, "alerts": 0}
        for key in list(self.detections):
            if self.detections[key].timestamp < cutoff:
                del self.detections[key]
                removed["detections"] += 1
        for key in list(self.events):
            if self.events[key].timestamp < cutoff:
                del self.events[key]
                removed["events"] += 1
        for key in list(self.alerts):
            alert = self.alerts[key]
            if alert.resolved and alert.created_at < cutoff:
                del self.alerts[key]
                removed["alerts"] += 1
        return removed

    # -- serialisation ---------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "cameras": [c.to_dict() for c in self.cameras.values()],
            "zones": [z.to_dict() for z in self.zones.values()],
            "detections": [d.to_dict() for d in self.detections.values()],
            "events": [e.to_dict() for e in self.events.values()],
            "rules": [r.to_dict() for r in self.rules.values()],
            "alerts": [a.to_dict() for a in self.alerts.values()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Store":
        store = cls()
        for raw in data.get("cameras", []):
            camera = Camera.from_dict(raw)
            store.cameras[camera.camera_id] = camera
        for raw in data.get("zones", []):
            zone = Zone.from_dict(raw)
            store.zones[zone.zone_id] = zone
        for raw in data.get("detections", []):
            det = Detection.from_dict(raw)
            store.detections[det.detection_id] = det
        for raw in data.get("events", []):
            event = Event.from_dict(raw)
            store.events[event.event_id] = event
        for raw in data.get("rules", []):
            from .models import AlertSeverity, EventType, ObjectLabel
            rule = Rule(rule_id=raw["rule_id"], name=raw["name"],
                        event_type=EventType(raw["event_type"]),
                        severity=AlertSeverity(raw.get("severity", "warning")),
                        camera_id=raw.get("camera_id"), zone_id=raw.get("zone_id"),
                        label=ObjectLabel.coerce(raw["label"]) if raw.get("label") else None,
                        threshold=raw.get("threshold"),
                        cooldown_seconds=float(raw.get("cooldown_seconds", 60.0)),
                        enabled=bool(raw.get("enabled", True)))
            store.rules[rule.rule_id] = rule
        for raw in data.get("alerts", []):
            from .models import AlertSeverity
            from .utils import parse_timestamp
            alert = Alert(alert_id=raw["alert_id"], rule_id=raw["rule_id"],
                          event_id=raw["event_id"],
                          severity=AlertSeverity(raw.get("severity", "warning")),
                          camera_id=raw["camera_id"], message=raw.get("message", ""),
                          created_at=parse_timestamp(raw.get("created_at")),
                          acknowledged=bool(raw.get("acknowledged", False)),
                          resolved=bool(raw.get("resolved", False)),
                          acknowledged_by=raw.get("acknowledged_by"))
            store.alerts[alert.alert_id] = alert
        return store

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Store":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
