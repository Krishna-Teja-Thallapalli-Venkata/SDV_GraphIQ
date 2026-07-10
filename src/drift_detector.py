import json
import os
import time

HISTORY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "drift_history.json")


def _load_history():
    if not os.path.isfile(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def _save_history(history):
    if len(history) > 20:
        history = history[-20:]
    with open(HISTORY_PATH, "w") as f:
        json.dump(history, f)


def _drift_trend(history):
    """Return 'rising', 'falling', or 'stable' based on last 5 entries."""
    rates = [e["errors"] / e["total"] for e in history[-5:] if e.get("total", 0) > 0]
    if len(rates) < 2:
        return "stable"
    delta = rates[-1] - rates[0]
    if delta > 0.05:
        return "rising"
    if delta < -0.05:
        return "falling"
    return "stable"


def detect_drift(errors, total_services):
    issues = []
    if total_services == 0:
        return issues

    error_rate = len(errors) / total_services
    history = _load_history()
    history.append({"time": time.time(), "errors": len(errors), "total": total_services})
    _save_history(history)

    if error_rate >= 0.2:
        issues.append({
            "type": "parse-drift",
            "severity": "HIGH",
            "confidence": 1.0,
            "source_service": "drift_detector",
            "target_service": [],
            "evidence": "Parse failure rate {:.0%} exceeds 20% threshold — config drift detected (trend: {})".format(error_rate, _drift_trend(history)),
            "source_files": [],
            "provenance": ["parse_error_aggregation"],
        })
    elif error_rate >= 0.1:
        issues.append({
            "type": "parse-drift",
            "severity": "MEDIUM",
            "confidence": 0.85,
            "source_service": "drift_detector",
            "target_service": [],
            "evidence": "Parse failure rate {:.0%} exceeds 10% threshold — review configs (trend: {})".format(error_rate, _drift_trend(history)),
            "source_files": [],
            "provenance": ["parse_error_aggregation"],
        })

    return issues
