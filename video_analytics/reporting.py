"""Human-readable reports in text, Markdown, HTML, and JSON."""
from __future__ import annotations

import html
import json
from typing import Any

from .metrics import platform_summary
from .models import Alert, Detection, Event, Track
from .utils import human_duration, utcnow


def build_report(detections: list[Detection], tracks: list[Track],
                 events: list[Event], alerts: list[Alert],
                 title: str = "Video Analytics Report") -> dict[str, Any]:
    summary = platform_summary(detections, tracks, events)
    return {
        "title": title,
        "generated_at": utcnow().isoformat(),
        "summary": summary,
        "alerts": {"total": len(alerts),
                   "open": sum(1 for a in alerts if a.is_open),
                   "critical_open": sum(
                       1 for a in alerts
                       if a.is_open and a.severity.value == "critical")},
        "top_events": sorted(summary["events"].items(),
                             key=lambda kv: -kv[1])[:5],
    }


def report_to_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, default=str)


def report_to_text(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        report["title"],
        "=" * len(report["title"]),
        f"Generated: {report['generated_at']}",
        f"Total detections: {s['total_detections']}",
        f"Unique tracks: {s['unique_tracks']}",
        f"Throughput/hour: {s['throughput_per_hour']}",
        f"Peak hour (UTC): {s['peak_hour']}",
        "",
        "Detections by label:",
    ]
    for label, count in sorted(s["by_label"].items()):
        lines.append(f"  {label}: {count}")
    lines.append("")
    lines.append("Detections by camera:")
    for camera, count in s["by_camera"].items():
        lines.append(f"  {camera}: {count}")
    dwell = s["dwell"]
    lines += ["",
              f"Mean dwell: {human_duration(dwell['mean_seconds'])}",
              f"Max dwell: {human_duration(dwell['max_seconds'])}",
              f"Alerts: {report['alerts']['total']} total, "
              f"{report['alerts']['open']} open, "
              f"{report['alerts']['critical_open']} critical open"]
    return "\n".join(lines) + "\n"


def report_to_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [f"# {report['title']}", "",
             f"_Generated {report['generated_at']}_", "",
             "| Metric | Value |", "| --- | --- |",
             f"| Total detections | {s['total_detections']} |",
             f"| Unique tracks | {s['unique_tracks']} |",
             f"| Throughput/hour | {s['throughput_per_hour']} |",
             f"| Peak hour (UTC) | {s['peak_hour']} |",
             f"| Open alerts | {report['alerts']['open']} |", "",
             "## Detections by label", "",
             "| Label | Count |", "| --- | --- |"]
    for label, count in sorted(s["by_label"].items()):
        lines.append(f"| {label} | {count} |")
    lines += ["", "## Detections by camera", "",
              "| Camera | Count |", "| --- | --- |"]
    for camera, count in s["by_camera"].items():
        lines.append(f"| {camera} | {count} |")
    return "\n".join(lines) + "\n"


def report_to_html(report: dict[str, Any]) -> str:
    s = report["summary"]
    label_rows = "".join(
        f"<tr><td>{html.escape(label)}</td><td>{count}</td></tr>"
        for label, count in sorted(s["by_label"].items()))
    camera_rows = "".join(
        f"<tr><td>{html.escape(camera)}</td><td>{count}</td></tr>"
        for camera, count in s["by_camera"].items())
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{html.escape(report['title'])}</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem}}
table{{border-collapse:collapse;margin:1rem 0}}
td,th{{border:1px solid #ccc;padding:.4rem .8rem}}</style></head>
<body><h1>{html.escape(report['title'])}</h1>
<p>Generated {html.escape(str(report['generated_at']))}</p>
<p>Total detections: <strong>{s['total_detections']}</strong> ·
Unique tracks: <strong>{s['unique_tracks']}</strong> ·
Open alerts: <strong>{report['alerts']['open']}</strong></p>
<h2>By label</h2><table><tr><th>Label</th><th>Count</th></tr>{label_rows}</table>
<h2>By camera</h2><table><tr><th>Camera</th><th>Count</th></tr>{camera_rows}</table>
</body></html>
"""
