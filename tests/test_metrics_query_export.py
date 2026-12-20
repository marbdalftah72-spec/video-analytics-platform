import json
import unittest

from helpers import make_detection
from video_analytics import aggregation, export, metrics, query, reporting
from video_analytics.access import PermissionDenied, can, require
from video_analytics.models import Event, EventType, ObjectLabel
from helpers import BASE


def sample_detections():
    return [
        make_detection("d1", seconds=0, confidence=0.9, track_id="t1"),
        make_detection("d2", seconds=600, confidence=0.8, track_id="t1",
                       bbox=(0.3, 0.5, 0.4, 0.8)),
        make_detection("d3", seconds=3600, confidence=0.7,
                       label=ObjectLabel.VEHICLE, camera_id="cam-02",
                       bbox=(0.6, 0.3, 0.8, 0.5), track_id="t2"),
    ]


class TestMetrics(unittest.TestCase):
    def test_platform_summary(self):
        summary = metrics.platform_summary(sample_detections(), [], [])
        self.assertEqual(summary["total_detections"], 3)
        self.assertEqual(summary["by_label"], {"person": 2, "vehicle": 1})
        self.assertEqual(summary["by_camera"], {"cam-01": 2, "cam-02": 1})
        self.assertEqual(summary["peak_hour"], 9)

    def test_confidence_stats_empty(self):
        stats = metrics.confidence_stats([])
        self.assertEqual(stats["count"], 0)
        self.assertEqual(stats["mean"], 0.0)

    def test_time_series_and_heatmap(self):
        dets = sample_detections()
        series = metrics.time_series(dets, "hour")
        self.assertEqual([row["count"] for row in series], [2, 1])
        grid = metrics.heatmap(dets, cols=4, rows=3)
        self.assertEqual(sum(sum(row) for row in grid), 3)

    def test_throughput_and_unique_tracks(self):
        dets = sample_detections()
        self.assertEqual(metrics.unique_tracks(dets), 2)
        self.assertGreater(metrics.throughput_per_hour(dets), 0)


class TestAggregation(unittest.TestCase):
    def test_group_count_top_share(self):
        dets = sample_detections()
        self.assertEqual(aggregation.count_by(dets, lambda d: d.label.value),
                         {"person": 2, "vehicle": 1})
        self.assertEqual(aggregation.top_n({"a": 1, "b": 3}, 1), [("b", 3)])
        shares = aggregation.share_of_total({"a": 1, "b": 3})
        self.assertEqual(shares["b"], 0.75)
        self.assertEqual(aggregation.busiest_camera(dets), "cam-01")

    def test_rolling_counts(self):
        rows = aggregation.rolling_counts(sample_detections(),
                                          window_seconds=900)
        self.assertEqual([row["count"] for row in rows], [1, 2, 1])

    def test_compare_periods(self):
        rows = aggregation.compare_periods({"person": 10}, {"person": 5,
                                                            "vehicle": 2})
        by_key = {row["key"]: row for row in rows}
        self.assertEqual(by_key["person"]["change_percent"], 100.0)
        self.assertEqual(by_key["vehicle"]["change"], -2)

    def test_bucketed_label_counts(self):
        rows = aggregation.bucketed_label_counts(sample_detections(), "hour")
        self.assertEqual(rows[0]["total"], 2)
        self.assertEqual(rows[0]["labels"], {"person": 2})


class TestQuery(unittest.TestCase):
    def test_filter_detections(self):
        dets = sample_detections()
        self.assertEqual(len(query.filter_detections(dets, label="person")), 2)
        self.assertEqual(
            len(query.filter_detections(dets, min_confidence=0.85)), 1)
        self.assertEqual(
            len(query.filter_detections(dets, camera_id="cam-02")), 1)

    def test_paginate(self):
        page = query.paginate(list(range(25)), page=2, page_size=10)
        self.assertEqual(page["items"], list(range(10, 20)))
        self.assertEqual(page["pages"], 3)
        with self.assertRaises(Exception):
            query.paginate([], page=0)

    def test_search_and_sort_events(self):
        events = [Event("e1", EventType.ZONE_ENTER, "cam-01", BASE,
                        "person entered lobby"),
                  Event("e2", EventType.CAMERA_OFFLINE, "cam-02", BASE,
                        "camera offline")]
        self.assertEqual(len(query.search_events(events, "lobby")), 1)
        self.assertEqual(len(query.search_events(events, "")), 2)
        ordered = query.sort_detections(sample_detections(),
                                        by="confidence", descending=True)
        self.assertEqual(ordered[0].detection_id, "d1")
        with self.assertRaises(ValueError):
            query.sort_detections([], by="nope")


class TestExportReportingAccess(unittest.TestCase):
    def test_exports(self):
        dets = sample_detections()
        csv_text = export.detections_to_csv(dets)
        self.assertEqual(len(csv_text.strip().splitlines()), 4)
        parsed = json.loads(export.detections_to_json(dets))
        self.assertEqual(len(parsed), 3)
        jsonl = export.detections_to_jsonl(dets)
        self.assertEqual(len(jsonl.splitlines()), 3)

    def test_report_formats(self):
        report = reporting.build_report(sample_detections(), [], [], [])
        self.assertIn("Total detections: 3", reporting.report_to_text(report))
        self.assertIn("| person | 2 |", reporting.report_to_markdown(report))
        self.assertIn("<h1>", reporting.report_to_html(report))
        self.assertEqual(json.loads(reporting.report_to_json(report))
                         ["summary"]["total_detections"], 3)

    def test_access_policy(self):
        self.assertTrue(can("viewer", "read"))
        self.assertFalse(can("viewer", "ingest"))
        self.assertTrue(can("operator", "ingest"))
        self.assertFalse(can("operator", "manage_cameras"))
        self.assertTrue(can("admin", "prune"))
        self.assertFalse(can("admin", "unknown_action"))
        with self.assertRaises(PermissionDenied):
            require("viewer", "manage_rules")


if __name__ == "__main__":
    unittest.main()
