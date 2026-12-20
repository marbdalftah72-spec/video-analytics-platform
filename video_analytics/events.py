"""Event generation from frames, zone transitions, and track dwell."""
from __future__ import annotations

from collections import Counter
from typing import Iterable

from .models import Detection, Event, EventType, Frame, Track, Zone
from .utils import new_id
from .zones import occupancy, over_capacity


class EventEngine:
    def __init__(self, loitering_seconds: float = 120.0) -> None:
        self.loitering_seconds = loitering_seconds
        self._loitered: set[str] = set()

    def detection_events(self, frame: Frame) -> list[Event]:
        return [Event(event_id=new_id("evt"),
                      event_type=EventType.OBJECT_DETECTED,
                      camera_id=frame.camera_id, timestamp=frame.timestamp,
                      message=f"{det.label.value} detected "
                              f"({det.confidence:.2f})",
                      track_id=det.track_id, label=det.label,
                      metadata={"detection_id": det.detection_id,
                                "confidence": det.confidence})
                for det in frame.detections]

    def zone_transition_events(
            self, entered: list[tuple[str, str]],
            exited: list[tuple[str, str]], *, camera_id: str,
            timestamp, tracks: dict[str, Track] | None = None) -> list[Event]:
        events: list[Event] = []
        for track_id, zone_id in entered:
            track = (tracks or {}).get(track_id)
            events.append(Event(
                event_id=new_id("evt"), event_type=EventType.ZONE_ENTER,
                camera_id=camera_id, timestamp=timestamp,
                message=f"track {track_id} entered zone {zone_id}",
                zone_id=zone_id, track_id=track_id,
                label=track.label if track else None))
            if track and zone_id not in track.zones_visited:
                track.zones_visited.append(zone_id)
        for track_id, zone_id in exited:
            track = (tracks or {}).get(track_id)
            events.append(Event(
                event_id=new_id("evt"), event_type=EventType.ZONE_EXIT,
                camera_id=camera_id, timestamp=timestamp,
                message=f"track {track_id} exited zone {zone_id}",
                zone_id=zone_id, track_id=track_id,
                label=track.label if track else None))
        return events

    def capacity_events(self, detections: Iterable[Detection],
                        zones: Iterable[Zone], *, timestamp) -> list[Event]:
        events: list[Event] = []
        for zone, count in over_capacity(detections, zones):
            events.append(Event(
                event_id=new_id("evt"), event_type=EventType.COUNT_THRESHOLD,
                camera_id=zone.camera_id, timestamp=timestamp,
                message=f"zone {zone.name} over capacity: "
                        f"{count} > {zone.capacity}",
                zone_id=zone.zone_id,
                metadata={"count": count, "capacity": zone.capacity}))
        return events

    def loitering_events(self, tracks: Iterable[Track]) -> list[Event]:
        events: list[Event] = []
        for track in tracks:
            if (track.duration_seconds >= self.loitering_seconds
                    and track.track_id not in self._loitered):
                self._loitered.add(track.track_id)
                events.append(Event(
                    event_id=new_id("evt"), event_type=EventType.LOITERING,
                    camera_id=track.camera_id, timestamp=track.last_seen,
                    message=f"{track.label.value} loitering for "
                            f"{track.duration_seconds:.0f}s",
                    track_id=track.track_id, label=track.label,
                    metadata={"duration_seconds": track.duration_seconds}))
        return events

    def camera_status_event(self, camera_id: str, online: bool,
                            timestamp) -> Event:
        return Event(event_id=new_id("evt"),
                     event_type=(EventType.CAMERA_ONLINE if online
                                 else EventType.CAMERA_OFFLINE),
                     camera_id=camera_id, timestamp=timestamp,
                     message=f"camera {camera_id} "
                             f"{'online' if online else 'offline'}")


def event_counts(events: Iterable[Event]) -> dict[str, int]:
    return dict(Counter(e.event_type.value for e in events))


def occupancy_snapshot(detections: Iterable[Detection],
                       zones: Iterable[Zone]) -> dict[str, int]:
    return occupancy(detections, zones)
