"""Zone analytics: occupancy, entries/exits, capacity checks."""
from __future__ import annotations

from collections import Counter
from typing import Iterable

from .models import Detection, Zone


def detection_in_zone(detection: Detection, zone: Zone) -> bool:
    """A detection counts when its bottom-center (feet) is in the zone
    and its label is allowed by the zone (empty label list = all)."""
    if zone.labels and detection.label not in zone.labels:
        return False
    x, y = detection.bbox.bottom_center
    return zone.contains(x, y)


def zones_for_detection(detection: Detection,
                        zones: Iterable[Zone]) -> list[Zone]:
    return [z for z in zones
            if z.camera_id == detection.camera_id
            and detection_in_zone(detection, z)]


def occupancy(detections: Iterable[Detection],
              zones: Iterable[Zone]) -> dict[str, int]:
    zone_list = list(zones)
    counts: Counter[str] = Counter()
    for det in detections:
        for zone in zones_for_detection(det, zone_list):
            counts[zone.zone_id] += 1
    return {zone.zone_id: counts.get(zone.zone_id, 0) for zone in zone_list}


def over_capacity(detections: Iterable[Detection],
                  zones: Iterable[Zone]) -> list[tuple[Zone, int]]:
    zone_list = list(zones)
    counts = occupancy(detections, zone_list)
    return [(zone, counts[zone.zone_id]) for zone in zone_list
            if zone.capacity is not None and counts[zone.zone_id] > zone.capacity]


class ZoneMonitor:
    """Tracks which tracks are inside which zones across frames."""

    def __init__(self, zones: Iterable[Zone] = ()) -> None:
        self.zones: dict[str, Zone] = {z.zone_id: z for z in zones}
        self._inside: dict[str, set[str]] = {}  # track_id -> zone_ids

    def add_zone(self, zone: Zone) -> None:
        self.zones[zone.zone_id] = zone

    def update(self, detections: Iterable[Detection]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        """Return ``(entered, exited)`` as ``(track_id, zone_id)`` pairs."""
        current: dict[str, set[str]] = {}
        for det in detections:
            if not det.track_id:
                continue
            hits = {z.zone_id for z in zones_for_detection(det, self.zones.values())}
            current[det.track_id] = hits
        entered: list[tuple[str, str]] = []
        exited: list[tuple[str, str]] = []
        for track_id, zone_ids in current.items():
            previous = self._inside.get(track_id, set())
            for zone_id in sorted(zone_ids - previous):
                entered.append((track_id, zone_id))
            for zone_id in sorted(previous - zone_ids):
                exited.append((track_id, zone_id))
        # Tracks that vanished entirely exit every zone they were in.
        for track_id, previous in self._inside.items():
            if track_id not in current:
                for zone_id in sorted(previous):
                    exited.append((track_id, zone_id))
        self._inside = current
        return entered, exited

    def tracks_in_zone(self, zone_id: str) -> list[str]:
        return sorted(t for t, zones in self._inside.items() if zone_id in zones)

    def current_occupancy(self) -> dict[str, int]:
        return {zone_id: len(self.tracks_in_zone(zone_id))
                for zone_id in self.zones}
