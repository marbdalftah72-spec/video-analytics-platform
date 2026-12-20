import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from video_analytics import VideoAnalyticsAPI
from video_analytics.access import PermissionDenied
from video_analytics.cli import build_demo_api, main
from video_analytics.ingestion import synthetic_frames


def configured_api():
    api = VideoAnalyticsAPI()
    api.create_camera("cam-01", "Entrance", location="Lobby")
    api.create_zone("zone-lobby", "cam-01", "Lobby",
                    [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
                    capacity=1, labels=["person"])
    api.create_rule("Over capacity", "count_threshold",
                    zone_id="zone-lobby", cooldown_seconds=5)
    return api


class TestPipeline(unittest.TestCase):
    def test_pipeline_end_to_end(self):
        api = configured_api()
        results = api.pipeline.process_frames(
            synthetic_frames("cam-01", frames=30))
        self.assertEqual(len(results), 30)
        self.assertGreater(api.store.counts()["detections"], 30)
        self.assertGreater(len(api.pipeline.tracker.all_tracks()), 0)
        event_types = {e.event_type.value
                       for e in api.store.events.values()}
        self.assertIn("zone_enter", event_types)

    def test_pipeline_drops_low_confidence(self):
        api = configured_api()
        result = api.ingest({
            "camera_id": "cam-01", "frame_index": 0,
            "timestamp": "2026-01-01T09:00:00Z",
            "detections": [
                {"label": "person", "confidence": 0.95,
                 "bbox": [0.3, 0.5, 0.4, 0.8]},
                {"label": "person", "confidence": 0.10,
                 "bbox": [0.5, 0.5, 0.6, 0.8]}]})
        self.assertEqual(result["kept_detections"], 1)
        self.assertEqual(result["dropped_detections"], 1)


class TestAPI(unittest.TestCase):
    def test_health_and_crud(self):
        api = configured_api()
        health = api.health()
        self.assertEqual(health["status"], "ok")
        self.assertEqual(len(api.list_cameras()), 1)
        self.assertEqual(len(api.list_zones("cam-01")), 1)
        self.assertEqual(len(api.list_rules()), 1)

    def test_role_enforcement(self):
        api = VideoAnalyticsAPI()
        with self.assertRaises(PermissionDenied):
            api.create_camera("cam-01", "X", role="viewer")
        api.create_camera("cam-01", "X")
        with self.assertRaises(PermissionDenied):
            api.ingest({"camera_id": "cam-01", "detections": []},
                       role="viewer")

    def test_ingest_csv_and_jsonl(self):
        api = configured_api()
        csv_text = ("camera_id,frame_index,timestamp,label,confidence,"
                    "x_min,y_min,x_max,y_max\n"
                    "cam-01,0,2026-01-01T09:00:00Z,person,0.9,"
                    "0.3,0.5,0.4,0.8\n")
        self.assertEqual(api.ingest_csv(csv_text)["kept_detections"], 1)
        jsonl = json.dumps({"camera_id": "cam-01", "frame_index": 1,
                            "timestamp": "2026-01-01T09:00:01Z",
                            "detections": [{"label": "person",
                                            "confidence": 0.9,
                                            "bbox": [0.31, 0.5, 0.41, 0.8]}]})
        self.assertEqual(api.ingest_jsonl(jsonl)["kept_detections"], 1)

    def test_queries_metrics_reports_exports(self):
        api = build_demo_api(20)
        page = api.list_detections(label="person", page=1, page_size=5)
        self.assertLessEqual(len(page["items"]), 5)
        self.assertGreater(page["total"], 5)
        self.assertGreater(api.get_metrics()["total_detections"], 0)
        self.assertEqual(api.camera_metrics("cam-01")["camera_id"], "cam-01")
        self.assertEqual(len(api.heatmap()), 6)
        for fmt in ("text", "markdown", "html", "json"):
            self.assertTrue(api.generate_report(fmt=fmt))
        with self.assertRaises(ValueError):
            api.generate_report(fmt="pdf")
        self.assertIn("detection_id", api.export_detections("csv"))
        self.assertTrue(api.list_tracks())

    def test_alert_acknowledge_resolve_via_api(self):
        api = build_demo_api(30)
        alerts = api.list_alerts(open_only=True, page_size=100)["items"]
        self.assertGreater(len(alerts), 0)
        alert_id = alerts[0]["alert_id"]
        acked = api.acknowledge_alert(alert_id, by="sam")
        self.assertTrue(acked["acknowledged"])
        resolved = api.resolve_alert(alert_id)
        self.assertTrue(resolved["resolved"])

    def test_camera_status_and_save_load(self):
        api = configured_api()
        api.pipeline.process_frames(synthetic_frames("cam-01", frames=5))
        updated = api.set_camera_status("cam-01", "offline")
        self.assertEqual(updated["status"], "offline")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            api.save(path)
            loaded = VideoAnalyticsAPI.load(path)
        self.assertEqual(loaded.store.counts()["cameras"], 1)
        self.assertGreater(loaded.store.counts()["detections"], 0)

    def test_prune_requires_admin(self):
        api = configured_api()
        with self.assertRaises(PermissionDenied):
            api.prune(role="operator")
        self.assertIn("detections", api.prune(role="admin"))


class TestCLI(unittest.TestCase):
    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_demo_command(self):
        code, output = self.run_cli(["demo", "--frames", "10"])
        self.assertEqual(code, 0)
        self.assertIn("Video Analytics Report", output)
        self.assertIn("Total detections", output)

    def test_health_and_metrics_commands(self):
        code, output = self.run_cli(["health"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["status"], "ok")
        code, output = self.run_cli(["metrics", "--frames", "10"])
        self.assertEqual(code, 0)
        self.assertGreater(json.loads(output)["total_detections"], 0)

    def test_analyze_command_and_missing_file(self):
        payload = {"camera_id": "cam-01", "frame_index": 0,
                   "timestamp": "2026-01-01T09:00:00Z",
                   "detections": [{"label": "person", "confidence": 0.9,
                                   "bbox": [0.3, 0.5, 0.4, 0.8]}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frames.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            code, output = self.run_cli(["analyze", str(path)])
            self.assertEqual(code, 0)
            self.assertIn("ingested", output)
            code, _ = self.run_cli(["analyze", str(Path(tmp) / "nope.json")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
