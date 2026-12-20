"""API-like facade: one object exposing every platform operation.

This mirrors what an HTTP layer would expose (resource creation,
ingestion, queries, metrics, reports) while staying transport-free,
so it can be embedded in a web framework, a notebook, or the CLI.
Every mutating call checks the caller's role via :mod:`.access`.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import access, export, metrics, query, reporting
from .config import PlatformConfig
from .ingestion import parse_csv, parse_json_lines, parse_payload
from .models import (AlertSeverity, Camera, CameraStatus, EventType,
                     ObjectLabel, Rule, Zone)
from .pipeline import Pipeline
from .storage import Store
from .utils import new_id, parse_timestamp, utcnow
from .validation import validate_id, validate_name


class VideoAnalyticsAPI:
    def __init__(self, store: Store | None = None,
                 config: PlatformConfig | None = None) -> None:
        self.store = store or Store()
        self.config = config or PlatformConfig()
        self.pipeline = Pipeline(self.store, self.config)

    # -- health / meta ---------------------------------------------------
    def health(self) -> dict[str, Any]:
        return {"status": "ok", "time": utcnow().isoformat(),
                "counts": self.store.counts(),
                "pipeline": self.pipeline.stats()}

    # -- cameras / zones / rules -----------------------------------------
    def create_camera(self, camera_id: str, name: str, *, location: str = "",
                      stream_url: str = "", fps: float = 15.0,
                      tags: list[str] | None = None,
                      role: str = "admin") -> dict:
        access.require(role, "manage_cameras")
        camera = Camera(camera_id=validate_id(camera_id, "camera_id"),
                        name=validate_name(name), location=location,
                        stream_url=stream_url, fps=fps, tags=tags or [])
        return self.store.add_camera(camera).to_dict()

    def list_cameras(self) -> list[dict]:
        return [c.to_dict() for c in self.store.cameras.values()]

    def set_camera_status(self, camera_id: str, status: str,
                          role: str = "admin") -> dict:
        access.require(role, "manage_cameras")
        camera = self.store.get_camera(camera_id)
        camera.status = CameraStatus(status)
        event = self.pipeline.event_engine.camera_status_event(
            camera_id, camera.is_online, utcnow())
        self.store.add_event(event)
        return camera.to_dict()

    def create_zone(self, zone_id: str, camera_id: str, name: str,
                    polygon: list, *, capacity: int | None = None,
                    labels: list[str] | None = None,
                    role: str = "admin") -> dict:
        access.require(role, "manage_zones")
        zone = Zone(zone_id=zone_id, camera_id=camera_id, name=name,
                    polygon=[tuple(p) for p in polygon], capacity=capacity,
                    labels=[ObjectLabel.coerce(v) for v in (labels or [])])
        created = self.store.add_zone(zone)
        self.pipeline.sync_registries()
        return created.to_dict()

    def list_zones(self, camera_id: str | None = None) -> list[dict]:
        zones = (self.store.zones_for_camera(camera_id) if camera_id
                 else list(self.store.zones.values()))
        return [z.to_dict() for z in zones]

    def create_rule(self, name: str, event_type: str, *,
                    severity: str = "warning", camera_id: str | None = None,
                    zone_id: str | None = None, label: str | None = None,
                    threshold: int | None = None,
                    cooldown_seconds: float | None = None,
                    role: str = "admin") -> dict:
        access.require(role, "manage_rules")
        rule = Rule(rule_id=new_id("rul"), name=validate_name(name),
                    event_type=EventType(event_type),
                    severity=AlertSeverity(severity), camera_id=camera_id,
                    zone_id=zone_id,
                    label=ObjectLabel.coerce(label) if label else None,
                    threshold=threshold,
                    cooldown_seconds=(self.config.alert_cooldown_seconds
                                      if cooldown_seconds is None
                                      else cooldown_seconds))
        created = self.store.add_rule(rule)
        self.pipeline.sync_registries()
        return created.to_dict()

    def list_rules(self) -> list[dict]:
        return [r.to_dict() for r in self.store.rules.values()]

    # -- ingestion ---------------------------------------------------------
    def ingest(self, payload: Any, role: str = "operator") -> dict:
        access.require(role, "ingest")
        frames = parse_payload(payload)
        results = self.pipeline.process_frames(frames)
        return {"frames": len(results),
                "kept_detections": sum(r.kept_detections for r in results),
                "dropped_detections": sum(r.dropped_detections for r in results),
                "events": sum(len(r.events) for r in results),
                "alerts": sum(len(r.alerts) for r in results)}

    def ingest_jsonl(self, text: str, role: str = "operator") -> dict:
        access.require(role, "ingest")
        results = self.pipeline.process_frames(parse_json_lines(text))
        return {"frames": len(results),
                "kept_detections": sum(r.kept_detections for r in results)}

    def ingest_csv(self, text: str, role: str = "operator") -> dict:
        access.require(role, "ingest")
        results = self.pipeline.process_frames(parse_csv(text))
        return {"frames": len(results),
                "kept_detections": sum(r.kept_detections for r in results)}

    # -- queries -----------------------------------------------------------
    def list_detections(self, *, camera_id: str | None = None,
                        label: str | None = None,
                        min_confidence: float | None = None,
                        page: int = 1, page_size: int | None = None) -> dict:
        items = query.filter_detections(
            self.store.detections.values(), camera_id=camera_id, label=label,
            min_confidence=min_confidence)
        items = query.sort_detections(items)
        page_data = query.paginate(
            items, page, page_size or self.config.default_page_size)
        page_data["items"] = [d.to_dict() for d in page_data["items"]]
        return page_data

    def list_events(self, *, camera_id: str | None = None,
                    event_type: str | None = None, zone_id: str | None = None,
                    search: str | None = None, page: int = 1,
                    page_size: int | None = None) -> dict:
        items = query.filter_events(self.store.events.values(),
                                    camera_id=camera_id,
                                    event_type=event_type, zone_id=zone_id)
        if search:
            items = query.search_events(items, search)
        items.sort(key=lambda e: e.timestamp)
        page_data = query.paginate(
            items, page, page_size or self.config.default_page_size)
        page_data["items"] = [e.to_dict() for e in page_data["items"]]
        return page_data

    def list_alerts(self, *, open_only: bool = False,
                    severity: str | None = None, page: int = 1,
                    page_size: int | None = None) -> dict:
        items = query.filter_alerts(self.store.alerts.values(),
                                    open_only=open_only, severity=severity)
        items.sort(key=lambda a: a.created_at)
        page_data = query.paginate(
            items, page, page_size or self.config.default_page_size)
        page_data["items"] = [a.to_dict() for a in page_data["items"]]
        return page_data

    def acknowledge_alert(self, alert_id: str, by: str = "operator",
                          role: str = "operator") -> dict:
        access.require(role, "acknowledge_alert")
        alert = self.pipeline.alert_manager.acknowledge(alert_id, by)
        self.store.alerts[alert.alert_id] = alert
        return alert.to_dict()

    def resolve_alert(self, alert_id: str, role: str = "operator") -> dict:
        access.require(role, "resolve_alert")
        alert = self.pipeline.alert_manager.resolve(alert_id)
        self.store.alerts[alert.alert_id] = alert
        return alert.to_dict()

    def list_tracks(self, camera_id: str | None = None) -> list[dict]:
        return [t.to_dict()
                for t in self.pipeline.tracker.all_tracks()
                if camera_id is None or t.camera_id == camera_id]

    # -- metrics / reports / export ---------------------------------------
    def get_metrics(self) -> dict:
        return metrics.platform_summary(
            list(self.store.detections.values()),
            self.pipeline.tracker.all_tracks(),
            list(self.store.events.values()))

    def camera_metrics(self, camera_id: str) -> dict:
        self.store.get_camera(camera_id)
        return metrics.camera_summary(
            camera_id, list(self.store.detections.values()),
            self.pipeline.tracker.all_tracks())

    def heatmap(self, cols: int = 8, rows: int = 6) -> list[list[int]]:
        return metrics.heatmap(self.store.detections.values(), cols, rows)

    def generate_report(self, fmt: str = "text",
                        title: str = "Video Analytics Report") -> str:
        report = reporting.build_report(
            list(self.store.detections.values()),
            self.pipeline.tracker.all_tracks(),
            list(self.store.events.values()),
            list(self.store.alerts.values()), title=title)
        formatters = {"text": reporting.report_to_text,
                      "markdown": reporting.report_to_markdown,
                      "html": reporting.report_to_html,
                      "json": reporting.report_to_json}
        if fmt not in formatters:
            raise ValueError(f"unknown report format: {fmt!r} "
                             f"(use {sorted(formatters)})")
        return formatters[fmt](report)

    def export_detections(self, fmt: str = "csv") -> str:
        detections = list(self.store.detections.values())
        if fmt == "csv":
            return export.detections_to_csv(detections)
        if fmt == "json":
            return export.detections_to_json(detections)
        if fmt == "jsonl":
            return export.detections_to_jsonl(detections)
        raise ValueError(f"unknown export format: {fmt!r}")

    def export_events(self, fmt: str = "csv") -> str:
        events = list(self.store.events.values())
        if fmt == "csv":
            return export.events_to_csv(events)
        if fmt == "json":
            return export.events_to_json(events)
        raise ValueError(f"unknown export format: {fmt!r}")

    # -- persistence / maintenance -----------------------------------------
    def save(self, path: str | Path) -> str:
        return str(self.store.save(path))

    @classmethod
    def load(cls, path: str | Path,
             config: PlatformConfig | None = None) -> "VideoAnalyticsAPI":
        return cls(store=Store.load(path), config=config)

    def prune(self, role: str = "admin") -> dict[str, int]:
        access.require(role, "prune")
        return self.store.prune(self.config.retention_days)
