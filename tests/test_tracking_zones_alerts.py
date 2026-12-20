import unittest
from datetime import timedelta

from helpers import BASE, make_detection, make_frame
from video_analytics.alerts import AlertManager
from video_analytics.events import EventEngine
from video_analytics.models import (AlertSeverity, Event, EventType,
                                    ObjectLabel, Rule, Zone)
from video_analytics.tracking import Tracker
from video_analytics.zones import (ZoneMonitor, detection_in_zone,
                                   occupancy, over_capacity)

LOBBY = Zone("zone-lobby", "cam-01", "Lobby",
             [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
             capacity=1, labels=[ObjectLabel.PERSON])


class TestTracking(unittest.TestCase):
    def test_same_object_keeps_track_id(self):
        tracker = Tracker()
        tracker.update(make_frame(0, detections=[
            make_detection("d0", bbox=(0.10, 0.5, 0.20, 0.8))]))
        frame = make_frame(1, detections=[
            make_detection("d1", frame_index=1, bbox=(0.11, 0.5, 0.21, 0.8))])
        tracker.update(frame)
        self.assertEqual(len(tracker.active_tracks()), 1)
        track = tracker.active_tracks()[0]
        self.assertEqual(track.hits, 2)
        self.assertEqual(frame.detections[0].track_id, track.track_id)

    def test_far_object_starts_new_track(self):
        tracker = Tracker()
        tracker.update(make_frame(0, detections=[
            make_detection("d0", bbox=(0.05, 0.5, 0.15, 0.8))]))
        tracker.update(make_frame(1, detections=[
            make_detection("d1", frame_index=1, bbox=(0.70, 0.5, 0.80, 0.8))]))
        self.assertEqual(len(tracker.active_tracks()), 2)

    def test_different_label_not_matched(self):
        tracker = Tracker()
        tracker.update(make_frame(0, detections=[make_detection("d0")]))
        tracker.update(make_frame(1, detections=[
            make_detection("d1", frame_index=1, label=ObjectLabel.VEHICLE)]))
        self.assertEqual(len(tracker.active_tracks()), 2)

    def test_stale_track_retired(self):
        tracker = Tracker(max_missed=2)
        tracker.update(make_frame(0, detections=[make_detection("d0")]))
        for index in range(1, 5):
            tracker.update(make_frame(index, detections=[]))
        self.assertEqual(len(tracker.active_tracks()), 0)
        self.assertEqual(len(tracker.retired), 1)
        self.assertIsNotNone(tracker.get(tracker.retired[0].track_id))


class TestZones(unittest.TestCase):
    def test_detection_in_zone_label_filter(self):
        inside = make_detection("d1", bbox=(0.4, 0.5, 0.5, 0.8))
        vehicle = make_detection("d2", label=ObjectLabel.VEHICLE,
                                 bbox=(0.4, 0.5, 0.5, 0.8))
        outside = make_detection("d3", bbox=(0.02, 0.5, 0.08, 0.8))
        self.assertTrue(detection_in_zone(inside, LOBBY))
        self.assertFalse(detection_in_zone(vehicle, LOBBY))
        self.assertFalse(detection_in_zone(outside, LOBBY))

    def test_occupancy_and_over_capacity(self):
        dets = [make_detection("d1", bbox=(0.3, 0.5, 0.4, 0.8)),
                make_detection("d2", bbox=(0.5, 0.5, 0.6, 0.8))]
        self.assertEqual(occupancy(dets, [LOBBY]), {"zone-lobby": 2})
        exceeded = over_capacity(dets, [LOBBY])
        self.assertEqual(len(exceeded), 1)
        self.assertEqual(exceeded[0][1], 2)

    def test_zone_monitor_enter_exit(self):
        monitor = ZoneMonitor([LOBBY])
        inside = make_detection("d1", bbox=(0.4, 0.5, 0.5, 0.8),
                                track_id="trk-1")
        entered, exited = monitor.update([inside])
        self.assertEqual(entered, [("trk-1", "zone-lobby")])
        self.assertEqual(exited, [])
        self.assertEqual(monitor.current_occupancy(), {"zone-lobby": 1})
        entered, exited = monitor.update([])
        self.assertEqual(entered, [])
        self.assertEqual(exited, [("trk-1", "zone-lobby")])


class TestEventsAndAlerts(unittest.TestCase):
    def _event(self, seconds=0, count=None):
        metadata = {"count": count} if count is not None else {}
        return Event(event_id=f"evt-{seconds}", event_type=EventType.ZONE_ENTER,
                     camera_id="cam-01", timestamp=BASE + timedelta(seconds=seconds),
                     message="entered", zone_id="zone-lobby",
                     label=ObjectLabel.PERSON, metadata=metadata)

    def test_capacity_event_generated(self):
        engine = EventEngine()
        dets = [make_detection("d1", bbox=(0.3, 0.5, 0.4, 0.8)),
                make_detection("d2", bbox=(0.5, 0.5, 0.6, 0.8))]
        events = engine.capacity_events(dets, [LOBBY], timestamp=BASE)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].metadata["count"], 2)

    def test_loitering_event_only_once(self):
        tracker = Tracker()
        for index in range(5):
            tracker.update(make_frame(index, seconds=index * 60, detections=[
                make_detection(f"d{index}", frame_index=index,
                               seconds=index * 60)]))
        engine = EventEngine(loitering_seconds=120)
        self.assertEqual(len(engine.loitering_events(tracker.all_tracks())), 1)
        self.assertEqual(len(engine.loitering_events(tracker.all_tracks())), 0)

    def test_camera_status_event(self):
        engine = EventEngine()
        event = engine.camera_status_event("cam-01", False, BASE)
        self.assertIs(event.event_type, EventType.CAMERA_OFFLINE)

    def test_alert_cooldown_deduplicates(self):
        rule = Rule("r1", "Entry", EventType.ZONE_ENTER,
                    zone_id="zone-lobby", cooldown_seconds=60)
        manager = AlertManager([rule])
        self.assertEqual(len(manager.evaluate(self._event(0))), 1)
        self.assertEqual(len(manager.evaluate(self._event(30))), 0)
        self.assertEqual(len(manager.evaluate(self._event(61))), 1)

    def test_alert_threshold_gate(self):
        rule = Rule("r1", "Crowd", EventType.ZONE_ENTER, threshold=5,
                    cooldown_seconds=0)
        manager = AlertManager([rule])
        self.assertEqual(len(manager.evaluate(self._event(0, count=3))), 0)
        self.assertEqual(len(manager.evaluate(self._event(1, count=6))), 1)

    def test_alert_lifecycle(self):
        rule = Rule("r1", "Entry", EventType.ZONE_ENTER,
                    severity=AlertSeverity.INFO, cooldown_seconds=0)
        manager = AlertManager([rule])
        alert = manager.evaluate(self._event(0))[0]
        manager.acknowledge(alert.alert_id, by="sam")
        self.assertTrue(alert.acknowledged)
        self.assertEqual(alert.acknowledged_by, "sam")
        manager.escalate(alert.alert_id)
        self.assertIs(alert.severity, AlertSeverity.WARNING)
        manager.resolve(alert.alert_id)
        self.assertFalse(alert.is_open)
        self.assertEqual(manager.summary()["resolved"], 1)
        with self.assertRaises(KeyError):
            manager.resolve("missing")

    def test_disabled_rule_never_fires(self):
        rule = Rule("r1", "Off", EventType.ZONE_ENTER, enabled=False)
        self.assertEqual(AlertManager([rule]).evaluate(self._event(0)), [])


if __name__ == "__main__":
    unittest.main()
