"""Alert rules evaluation with cooldown de-duplication and lifecycle."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Iterable

from .models import Alert, AlertSeverity, Event, Rule
from .utils import new_id


class AlertManager:
    """Turns events into alerts according to rules.

    A rule fires at most once per ``cooldown_seconds`` per camera/zone
    pair, which prevents alert storms when a condition persists across
    many frames.
    """

    def __init__(self, rules: Iterable[Rule] = ()) -> None:
        self.rules: dict[str, Rule] = {r.rule_id: r for r in rules}
        self.alerts: dict[str, Alert] = {}
        self._last_fired: dict[tuple[str, str, str], datetime] = {}

    def add_rule(self, rule: Rule) -> Rule:
        self.rules[rule.rule_id] = rule
        return rule

    def evaluate(self, event: Event) -> list[Alert]:
        created: list[Alert] = []
        for rule in self.rules.values():
            if not rule.matches(event):
                continue
            if rule.threshold is not None:
                count = event.metadata.get("count")
                if count is not None and count < rule.threshold:
                    continue
            key = (rule.rule_id, event.camera_id, event.zone_id or "")
            last = self._last_fired.get(key)
            if last is not None:
                elapsed = (event.timestamp - last).total_seconds()
                if elapsed < rule.cooldown_seconds:
                    continue
            self._last_fired[key] = event.timestamp
            alert = Alert(alert_id=new_id("alr"), rule_id=rule.rule_id,
                          event_id=event.event_id, severity=rule.severity,
                          camera_id=event.camera_id,
                          message=f"[{rule.name}] {event.message}",
                          created_at=event.timestamp)
            self.alerts[alert.alert_id] = alert
            created.append(alert)
        return created

    def evaluate_many(self, events: Iterable[Event]) -> list[Alert]:
        created: list[Alert] = []
        for event in events:
            created.extend(self.evaluate(event))
        return created

    def acknowledge(self, alert_id: str, by: str = "operator") -> Alert:
        alert = self._get(alert_id)
        alert.acknowledged = True
        alert.acknowledged_by = by
        return alert

    def resolve(self, alert_id: str) -> Alert:
        alert = self._get(alert_id)
        alert.resolved = True
        alert.acknowledged = True
        return alert

    def escalate(self, alert_id: str) -> Alert:
        alert = self._get(alert_id)
        order = [AlertSeverity.INFO, AlertSeverity.WARNING,
                 AlertSeverity.CRITICAL]
        index = min(len(order) - 1, order.index(alert.severity) + 1)
        alert.severity = order[index]
        return alert

    def open_alerts(self, severity: AlertSeverity | None = None) -> list[Alert]:
        result = [a for a in self.alerts.values() if a.is_open]
        if severity is not None:
            result = [a for a in result if a.severity is severity]
        return sorted(result, key=lambda a: (-a.severity.rank, a.created_at))

    def summary(self) -> dict[str, int]:
        counts = Counter(a.severity.value for a in self.alerts.values())
        counts["open"] = sum(1 for a in self.alerts.values() if a.is_open)
        counts["resolved"] = sum(1 for a in self.alerts.values() if a.resolved)
        return dict(counts)

    def _get(self, alert_id: str) -> Alert:
        try:
            return self.alerts[alert_id]
        except KeyError:
            raise KeyError(f"unknown alert: {alert_id}") from None
