"""The processing pipeline: frame in -> detections, tracks, events, alerts.

Stages per frame:
1. confidence + label filtering
2. non-maximum suppression
3. IoU tracking (assigns ``track_id``)
4. zone enter/exit detection
5. capacity + loitering checks
6. rule evaluation -> alerts
Everything produced is written to the store.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .alerts import AlertManager
from .config import PlatformConfig
from .detection import filter_by_confidence, filter_by_label, non_max_suppression
from .events import EventEngine
from .models import Alert, Event, Frame
from .storage import Store
from .tracking import Tracker
from .zones import ZoneMonitor


@dataclass
class FrameResult:
    camera_id: str
    frame_index: int
    kept_detections: int
    dropped_detections: int
    events: list[Event] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"camera_id": self.camera_id, "frame_index": self.frame_index,
                "kept_detections": self.kept_detections,
                "dropped_detections": self.dropped_detections,
                "events": [e.to_dict() for e in self.events],
                "alerts": [a.to_dict() for a in self.alerts]}


class Pipeline:
    def __init__(self, store: Store, config: PlatformConfig | None = None) -> None:
        self.store = store
        self.config = (config or PlatformConfig()).validate()
        self.tracker = Tracker(self.config.tracker_iou_threshold,
                               self.config.tracker_max_missed)
        self.zone_monitor = ZoneMonitor(store.zones.values())
        self.event_engine = EventEngine(self.config.loitering_seconds)
        self.alert_manager = AlertManager(store.rules.values())
        self.frames_processed = 0

    def sync_registries(self) -> None:
        """Pick up zones/rules added to the store after construction."""
        for zone in self.store.zones.values():
            self.zone_monitor.add_zone(zone)
        for rule in self.store.rules.values():
            self.alert_manager.add_rule(rule)

    def process_frame(self, frame: Frame) -> FrameResult:
        self.sync_registries()
        original = len(frame.detections)
        kept = filter_by_confidence(frame.detections, self.config.min_confidence)
        kept = filter_by_label(kept, self.config.enabled_labels)
        kept = non_max_suppression(kept, self.config.nms_iou_threshold)
        frame.detections = kept
        self.tracker.update(frame)
        for det in kept:
            self.store.add_detection(det)
        tracks_by_id = {t.track_id: t for t in self.tracker.all_tracks()}
        entered, exited = self.zone_monitor.update(kept)
        zones = self.store.zones_for_camera(frame.camera_id)
        events: list[Event] = []
        events += self.event_engine.zone_transition_events(
            entered, exited, camera_id=frame.camera_id,
            timestamp=frame.timestamp, tracks=tracks_by_id)
        events += self.event_engine.capacity_events(
            kept, zones, timestamp=frame.timestamp)
        events += self.event_engine.loitering_events(
            self.tracker.active_tracks(frame.camera_id))
        alerts: list[Alert] = []
        for event in events:
            self.store.add_event(event)
            for alert in self.alert_manager.evaluate(event):
                self.store.add_alert(alert)
                alerts.append(alert)
        self.frames_processed += 1
        return FrameResult(camera_id=frame.camera_id,
                           frame_index=frame.frame_index,
                           kept_detections=len(kept),
                           dropped_detections=original - len(kept),
                           events=events, alerts=alerts)

    def process_frames(self, frames: Iterable[Frame]) -> list[FrameResult]:
        return [self.process_frame(frame) for frame in frames]

    def stats(self) -> dict:
        return {"frames_processed": self.frames_processed,
                "active_tracks": len(self.tracker.active_tracks()),
                "retired_tracks": len(self.tracker.retired),
                "store": self.store.counts()}
