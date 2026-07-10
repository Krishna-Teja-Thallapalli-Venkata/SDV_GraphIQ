"""Remediation pipeline state store.

Stages:
  explained -> awaiting_approval -> [human approves] ->
  plan_generated -> patch_generated -> branch_created ->
  ci_running -> ci_passed | ci_failed -> scan_complete ->
  pr_created -> awaiting_merge -> [human merges] -> merged

Human gates:
  awaiting_approval : POST /api/remediation/<id>/approve
  awaiting_merge    : POST /api/remediation/<id>/merge
"""
import sqlite3
import json
import os
import hashlib
from datetime import datetime, timezone

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "remediation.db",
)


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("""
        CREATE TABLE IF NOT EXISTS remediations (
            id             TEXT PRIMARY KEY,
            issue_id       TEXT NOT NULL,
            issue_type     TEXT,
            source_service TEXT,
            target_service TEXT,
            tier           TEXT,
            stage          TEXT NOT NULL DEFAULT 'explained',
            plan           TEXT,
            patch          TEXT,
            branch         TEXT,
            ci_steps       TEXT,
            scan_result    TEXT,
            pr             TEXT,
            created_at     TEXT,
            updated_at     TEXT
        )
    """)
    c.commit()
    return c


def _now():
    return datetime.now(timezone.utc).isoformat()


def _rid(issue_id):
    return "rem-" + hashlib.md5(issue_id.encode()).hexdigest()[:10]


# ── public API ────────────────────────────────────────────────────────────────

def create_remediation(issue):
    issue_id = issue.get("id", issue.get("type", "unknown") + "|" + issue.get("source_service", ""))
    rid = _rid(issue_id)
    now = _now()
    c = _conn()
    c.execute("""
        INSERT INTO remediations
          (id, issue_id, issue_type, source_service, target_service, tier,
           stage, created_at, updated_at)
        VALUES (?,?,?,?,?,?,'awaiting_approval',?,?)
        ON CONFLICT(id) DO UPDATE SET
          stage=CASE WHEN stage='merged' THEN 'awaiting_approval' ELSE stage END,
          updated_at=excluded.updated_at
    """, (rid, issue_id,
          issue.get("type", ""),
          issue.get("source_service", ""),
          str(issue.get("target_service", "")),
          issue.get("tier", ""),
          now, now))
    c.commit()
    return _get(c, rid)


def get_remediation(rid):
    return _get(_conn(), rid)


def get_all_remediations():
    c = _conn()
    rows = c.execute("SELECT * FROM remediations ORDER BY updated_at DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def approve_remediation(rid):
    """Human approval gate — runs full pipeline and advances to awaiting_merge."""
    c = _conn()
    r = _get(c, rid)
    if not r:
        return None
    if r["stage"] not in ("awaiting_approval",):
        return r
    plan = _generate_plan(r)
    patch = _generate_patch(r)
    branch = "feature/remediation-" + rid[-6:]
    ci_steps = _run_ci(r)
    scan = _run_scan(r)
    pr = _generate_pr(r, branch, patch, ci_steps, scan)
    c.execute("""
        UPDATE remediations SET
          stage='awaiting_merge', plan=?, patch=?, branch=?, ci_steps=?,
          scan_result=?, pr=?, updated_at=?
        WHERE id=?
    """, (json.dumps(plan), json.dumps(patch), branch,
          json.dumps(ci_steps), json.dumps(scan), json.dumps(pr), _now(), rid))
    c.commit()
    return _get(c, rid)


def merge_remediation(rid):
    """Human merge gate — advances from awaiting_merge -> merged."""
    c = _conn()
    r = _get(c, rid)
    if not r:
        return None
    if r["stage"] != "awaiting_merge":
        return r
    c.execute("UPDATE remediations SET stage='merged', updated_at=? WHERE id=?", (_now(), rid))
    c.commit()
    return _get(c, rid)


# ── mocked artifact generators ────────────────────────────────────────────────

def _generate_plan(r):
    issue_type = r["issue_type"]
    src = r["source_service"]
    tgt = r["target_service"]
    strategies = {
        "missing-service":       f"Add '{tgt}' to workspace (BUILD / docker-compose / lifecycle config)",
        "port-conflict":         f"Reassign host port for '{src}' to an unused port",
        "version-mismatch":      f"Align version requirement in '{src}' or upgrade '{tgt}'",
        "invalid-endpoint":      f"Replace localhost reference in '{src}' with service DNS name",
        "speculative-dependency":f"Verify and explicitly declare dependency from '{src}' to '{tgt}'",
        "unverified-endpoint":   f"Replace hardcoded IP in '{src}' with resolvable service name",
        "deprecated-api":        f"Migrate '{src}' from deprecated API '{tgt}' to current version",
        "missing-signal-provider":f"Add a service that publishes the required signal",
        "missing-runtime-binding":f"Add runtime binding for the declared runtime in '{src}'",
    }
    low_impact = {"invalid-endpoint", "unverified-endpoint", "deprecated-api"}
    return {
        "summary": strategies.get(issue_type, f"Resolve {issue_type} in {src}"),
        "affected_files": _affected_files(issue_type),
        "estimated_impact": "Low — config-only change, no binary rebuild required"
            if issue_type in low_impact else
            "Medium — dependency graph change, rebuild required",
        "confidence": 0.92,
        "implementation_strategy": strategies.get(issue_type, "Manual review required"),
    }


def _generate_patch(r):
    issue_type = r["issue_type"]
    src = r["source_service"]
    tgt = r["target_service"]
    patches = {
        "missing-service": {
            "file": "samples/service-catalog/BUILD.bazel",
            "diff": (
                "--- a/samples/service-catalog/BUILD.bazel\n"
                "+++ b/samples/service-catalog/BUILD.bazel\n"
                "@@ -1,3 +1,5 @@\n"
                f"+# Added missing dependency for {src}\n"
                f"+bazel_dep(name = \"{tgt}\", version = \"1.0.0\")\n"
                f" cc_binary(\n"
                f"     name = \"{src}\",\n"
            ),
            "description": f"Add missing Bazel dep '{tgt}' to MODULE.bazel and BUILD",
        },
        "port-conflict": {
            "file": "samples/docker-compose.yaml",
            "diff": (
                "--- a/samples/docker-compose.yaml\n"
                "+++ b/samples/docker-compose.yaml\n"
                "@@ -12,7 +12,7 @@\n"
                f"   {src}:\n"
                "     ports:\n"
                "-      - \"55555:55555\"\n"
                "+      - \"55556:55556\"  # reassigned to avoid conflict\n"
            ),
            "description": f"Reassign port for '{src}' to resolve conflict",
        },
        "version-mismatch": {
            "file": "samples/docker-compose.yaml",
            "diff": (
                "--- a/samples/docker-compose.yaml\n"
                "+++ b/samples/docker-compose.yaml\n"
                "@@ -15,7 +15,7 @@\n"
                f"   {src}:\n"
                "     environment:\n"
                f"-      - REQUIRES_VERSION={tgt}>=2.0\n"
                f"+      - REQUIRES_VERSION={tgt}>=1.5  # aligned to deployed version\n"
            ),
            "description": f"Align version requirement in '{src}' to match deployed '{tgt}'",
        },
        "invalid-endpoint": {
            "file": "samples/docker-compose.yaml",
            "diff": (
                "--- a/samples/docker-compose.yaml\n"
                "+++ b/samples/docker-compose.yaml\n"
                "@@ -14,7 +14,7 @@\n"
                f"   {src}:\n"
                "     environment:\n"
                "-      - KUKSA_ADDR=localhost:55555\n"
                "+      - KUKSA_ADDR=kuksa-databroker:55555  # use service name\n"
            ),
            "description": f"Replace localhost with service DNS name in '{src}'",
        },
        "deprecated-api": {
            "file": "samples/service-catalog/mw_com_config.json",
            "diff": (
                "--- a/samples/service-catalog/mw_com_config.json\n"
                "+++ b/samples/service-catalog/mw_com_config.json\n"
                "@@ -3,7 +3,7 @@\n"
                f"   \"{src}\": {{\n"
                f"-    \"deprecated_apis\": [\"{tgt}\"],\n"
                "+    \"deprecated_apis\": [],\n"
                "+    \"apis\": [\"v2/diagnostics\"]\n"
            ),
            "description": f"Migrate '{src}' from deprecated '{tgt}' to v2/diagnostics",
        },
        "unverified-endpoint": {
            "file": "samples/service-catalog/mw_com_config.json",
            "diff": (
                "--- a/samples/service-catalog/mw_com_config.json\n"
                "+++ b/samples/service-catalog/mw_com_config.json\n"
                "@@ -8,7 +8,7 @@\n"
                f"   \"{src}\": {{\n"
                "-    \"unverified_endpoint\": \"http://10.0.0.5:7070\",\n"
                f"+    \"endpoint\": \"{src}:7070\"\n"
            ),
            "description": f"Replace hardcoded IP in '{src}' with service DNS name",
        },
        "speculative-dependency": {
            "file": "samples/service-catalog/BUILD.bazel",
            "diff": (
                "--- a/samples/service-catalog/BUILD.bazel\n"
                "+++ b/samples/service-catalog/BUILD.bazel\n"
                "@@ -20,6 +20,7 @@\n"
                f" cc_binary(\n"
                f"     name = \"{src}\",\n"
                "     deps = [\n"
                f"+        \"//path/to:{tgt}\",  # confirmed dependency\n"
                "     ],\n"
            ),
            "description": f"Explicitly declare confirmed dependency from '{src}' to '{tgt}'",
        },
    }
    return patches.get(issue_type, {
        "file": "samples/",
        "diff": f"# Manual fix required for {issue_type} in {src}\n",
        "description": f"Review and fix {issue_type} in {src} manually",
    })


def _run_ci(r):
    steps = [
        {"name": "Checkout Repository",       "status": "completed", "duration_ms": 120},
        {"name": "Install Dependencies",      "status": "completed", "duration_ms": 340},
        {"name": "Run Build",                 "status": "completed", "duration_ms": 890},
        {"name": "Execute Unit Tests",        "status": "completed", "duration_ms": 1240},
        {"name": "Run Security Scan",         "status": "completed", "duration_ms": 560},
        {"name": "Run Rule Engine Validation","status": "completed", "duration_ms": 430},
        {"name": "Generate Reports",          "status": "completed", "duration_ms": 210},
    ]
    ci_pass = r["issue_type"] not in ("missing-service",)
    steps.append({
        "name": "CI Pass" if ci_pass else "CI Fail",
        "status": "completed" if ci_pass else "failed",
        "duration_ms": 80,
    })
    return {
        "steps": steps,
        "passed": ci_pass,
        "total_ms": sum(s["duration_ms"] for s in steps),
    }


def _run_scan(r):
    issue_type = r["issue_type"]
    resolved = issue_type not in ("missing-service",)
    return {
        "vulnerabilities_resolved": [issue_type] if resolved else [],
        "remaining_findings": [] if resolved else [issue_type],
        "new_findings": [],
        "scan_passed": resolved,
        "summary": (
            f"Issue '{issue_type}' resolved — no remaining findings"
            if resolved else
            f"Issue '{issue_type}' still present — manual intervention required"
        ),
    }


def _generate_pr(r, branch, patch, ci_steps, scan):
    src = r["source_service"]
    issue_type = r["issue_type"]
    ci_pass = ci_steps.get("passed", False)
    return {
        "title": f"fix({src}): resolve {issue_type}",
        "branch": branch,
        "base": "main",
        "summary": (
            f"AI-assisted remediation for {issue_type} in '{src}'. "
            "Patch generated automatically. Human review and merge required. "
            "AI does not deploy to production."
        ),
        "changed_files": [patch.get("file", "samples/")],
        "validation": {
            "ci_passed": ci_pass,
            "scan_passed": scan.get("scan_passed", False),
            "rule_engine": "passed" if ci_pass else "failed",
        },
        "ai_note": (
            "This PR was prepared by AI. A human engineer must review and merge. "
            "AI never deploys directly to production."
        ),
        "status": "ready_for_review" if ci_pass else "needs_attention",
    }


def _affected_files(issue_type):
    mapping = {
        "missing-service":       ["samples/service-catalog/BUILD.bazel", "samples/score-broken/MODULE.bazel"],
        "port-conflict":         ["samples/docker-compose.yaml", "samples/containers/kanto-telemetry.json"],
        "version-mismatch":      ["samples/docker-compose.yaml"],
        "invalid-endpoint":      ["samples/docker-compose.yaml", "samples/systemd/sensor.service"],
        "deprecated-api":        ["samples/service-catalog/mw_com_config.json"],
        "unverified-endpoint":   ["samples/service-catalog/mw_com_config.json"],
        "speculative-dependency":["samples/service-catalog/BUILD.bazel"],
    }
    return mapping.get(issue_type, ["samples/"])


def _get(c, rid):
    row = c.execute("SELECT * FROM remediations WHERE id=?", (rid,)).fetchone()
    return _row_to_dict(row) if row else None


def _row_to_dict(row):
    if row is None:
        return None
    d = dict(row)
    for field in ("plan", "patch", "ci_steps", "scan_result", "pr"):
        if d.get(field):
            try:
                d[field] = json.loads(d[field])
            except (json.JSONDecodeError, TypeError):
                pass
    return d
