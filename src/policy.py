import hashlib

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}

TIER_THRESHOLDS = [
    {"tier": "T1", "block": True,  "severity": "HIGH",   "min_confidence": 0.02},
    {"tier": "T2", "block": False, "severity": "HIGH",   "min_confidence": 0.0},
    {"tier": "T3", "block": True,  "severity": "MEDIUM", "min_confidence": 0.20},
    {"tier": "T4", "block": False, "severity": "MEDIUM", "min_confidence": 0.0},
    {"tier": "T5", "block": False, "severity": "LOW",    "min_confidence": 0.0},
]


def _stable_id(issue):
    """Unique per-issue ID: type|source|target_hash — survives list targets."""
    typ = issue.get("type", "unknown")
    src = issue.get("source_service", "")
    tgt = issue.get("target_service", "")
    if isinstance(tgt, list):
        tgt = ",".join(sorted(str(x) for x in tgt))
    raw = f"{typ}|{src}|{tgt}"
    suffix = hashlib.md5(raw.encode()).hexdigest()[:8]
    return f"{typ}|{src}|{suffix}"


def assign_tier(issue):
    severity = issue.get("severity", "LOW")
    confidence = issue.get("confidence", 0.0)

    for t in TIER_THRESHOLDS:
        if t["severity"] == severity and confidence >= t["min_confidence"]:
            if t["block"] and severity == "HIGH" and t["min_confidence"] == 0.02 and confidence < 0.02:
                continue
            return t["tier"], t["block"]

    return "T5", False


def evaluate_tier(issue):
    tier, blocks = assign_tier(issue)
    src = issue.get("source_service", "")
    typ = issue.get("type", "unknown")
    tgt = issue.get("target_service", "")
    return {
        "id": _stable_id(issue),
        "type": typ,
        "severity": issue.get("severity", "LOW"),
        "confidence": issue.get("confidence", 0.0),
        "tier": tier,
        "blocks_ci": blocks,
        "source_service": src,
        "target_service": tgt,
        "evidence": issue.get("evidence", ""),
        "port": issue.get("port", ""),
        "endpoint": issue.get("endpoint", ""),
        "required_version": issue.get("required_version", ""),
        "provided_version": issue.get("provided_version", ""),
        "signal_name": issue.get("signal_name", ""),
        "runtime": issue.get("runtime", ""),
    }
