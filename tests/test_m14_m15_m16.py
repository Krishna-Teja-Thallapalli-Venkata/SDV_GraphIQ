#!/usr/bin/env python3
"""Tests for M14, M15, M16.

M14 — Feedback schema enrichment + confidence recalibration
  - pr_merged / root_cause_match / estimated_cost_prevented columns
  - live schema migration on existing DBs
  - update_outcome()
  - get_feedback_stats() + recalibrate_confidence()
  - GET /api/feedback/stats endpoint
  - POST /api/feedback/outcome endpoint

M15 — Stable issue ID + gate --json output + drift trend
  - _stable_id() produces unique IDs (no collision on same-type same-source)
  - port-conflict list target hashed consistently
  - gate.py --json writes machine-readable report
  - _drift_trend() returns rising/falling/stable

M16 — LLM prompt context enrichment + bazelrc --define extraction
  - build_prompt() includes tier and blocks_ci
  - bazelrc_parser extracts --define KEY=VALUE into env_vars
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

passed = 0
failed = 0
errors = []

PASS = "[PASS]"
FAIL = "[FAIL]"


def check(condition, msg):
    global passed, failed
    if condition:
        passed += 1
        print(f"  {PASS} {msg}")
    else:
        failed += 1
        print(f"  {FAIL} {msg}")
        errors.append(msg)


# ── M14: Feedback schema + recalibration ─────────────────────────────────────
print("\n=== M14-1: Feedback schema new columns ===")
import src.feedback.store as fb_store

orig_db = fb_store.DB_PATH
fb_store.DB_PATH = os.path.join(tempfile.gettempdir(), "test_m14_feedback.db")
if os.path.isfile(fb_store.DB_PATH):
    os.remove(fb_store.DB_PATH)

from src.feedback.store import (
    record_feedback, update_issue_details, update_outcome,
    get_all_feedback, get_feedback_stats, recalibrate_confidence,
)

record_feedback("issue-1", True)
update_issue_details("issue-1", "missing-service", "svc-a", "svc-b", "T1", 0.85)

rows = get_all_feedback()
check(len(rows) == 1, "one feedback row stored")
row = rows[0]
check("pr_merged" in row, "pr_merged column present")
check("root_cause_match" in row, "root_cause_match column present")
check("estimated_cost_prevented" in row, "estimated_cost_prevented column present")
check(row["pr_merged"] == 0, "pr_merged default 0")
check(row["root_cause_match"] is None, "root_cause_match default NULL")
check(row["estimated_cost_prevented"] is None, "estimated_cost_prevented default NULL")

print("\n=== M14-2: update_outcome() ===")
update_outcome("issue-1", pr_merged=True, root_cause_match=True, estimated_cost_prevented=4.5)
rows = get_all_feedback()
row = rows[0]
check(bool(row["pr_merged"]), "pr_merged updated to True")
check(bool(row["root_cause_match"]), "root_cause_match updated to True")
check(abs(row["estimated_cost_prevented"] - 4.5) < 0.001, "estimated_cost_prevented updated to 4.5")

print("\n=== M14-3: update_outcome() partial update ===")
update_outcome("issue-1", pr_merged=False)
rows = get_all_feedback()
row = rows[0]
check(not bool(row["pr_merged"]), "pr_merged updated to False")
check(bool(row["root_cause_match"]), "root_cause_match unchanged after partial update")

print("\n=== M14-4: recalibrate_confidence() ===")
# < 3 samples → weight 1.0
by_type_small = {"missing-service": {"confirmed": 1, "rejected": 0, "root_cause_match": 0}}
w = recalibrate_confidence(by_type_small)
check(w["missing-service"] == 1.0, "< 3 samples: weight stays 1.0")

# 3 samples, all confirmed → precision 1.0 → capped at 0.95
by_type_all_confirmed = {"missing-service": {"confirmed": 3, "rejected": 0, "root_cause_match": 0}}
w = recalibrate_confidence(by_type_all_confirmed)
check(w["missing-service"] == 0.95, "all confirmed: weight capped at 0.95")

# 3 samples, all rejected → precision 0.0 → floored at 0.05
by_type_all_rejected = {"port-conflict": {"confirmed": 0, "rejected": 3, "root_cause_match": 0}}
w = recalibrate_confidence(by_type_all_rejected)
check(w["port-conflict"] == 0.05, "all rejected: weight floored at 0.05")

# mixed: 4 confirmed, 2 rejected → precision 0.667
by_type_mixed = {"version-mismatch": {"confirmed": 4, "rejected": 2, "root_cause_match": 0}}
w = recalibrate_confidence(by_type_mixed)
check(0.66 < w["version-mismatch"] < 0.68, f"mixed: weight ~0.667 (got {w['version-mismatch']})")

print("\n=== M14-5: get_feedback_stats() ===")
# seed more feedback for stats
for i in range(3):
    record_feedback(f"ms-{i}", True)
    update_issue_details(f"ms-{i}", "missing-service", f"svc-{i}", "svc-b", "T1", 0.85)
record_feedback("pc-0", False)
update_issue_details("pc-0", "port-conflict", "svc-x", "svc-y", "T1", 0.9)

stats = get_feedback_stats()
check("total_confirmed" in stats, "stats has total_confirmed")
check("total_rejected" in stats, "stats has total_rejected")
check("by_type" in stats, "stats has by_type")
check("recalibrated_weights" in stats, "stats has recalibrated_weights")
check(stats["total_confirmed"] >= 1, "total_confirmed >= 1")
check(stats["total_rejected"] >= 1, "total_rejected >= 1")
check("missing-service" in stats["by_type"], "missing-service in by_type")

# cleanup
if os.path.isfile(fb_store.DB_PATH):
    os.remove(fb_store.DB_PATH)
fb_store.DB_PATH = orig_db

print("\n=== M14-6: Schema migration on existing DB ===")
import sqlite3
mig_db = os.path.join(tempfile.gettempdir(), "test_m14_migration.db")
if os.path.isfile(mig_db):
    os.remove(mig_db)
# create old-schema DB without new columns
conn = sqlite3.connect(mig_db)
conn.execute("""
    CREATE TABLE issue_feedback (
        id TEXT PRIMARY KEY, issue_type TEXT, source_service TEXT,
        target_service TEXT, tier TEXT, confidence REAL,
        confirmed BOOL, override_used BOOL DEFAULT 0,
        created_at TEXT, updated_at TEXT
    )
""")
conn.execute("INSERT INTO issue_feedback VALUES ('old-1','missing-service','a','b','T1',0.9,1,0,'2026-01-01','2026-01-01')")
conn.commit(); conn.close()

fb_store.DB_PATH = mig_db
conn2 = fb_store.get_conn()
cols = [r[1] for r in conn2.execute("PRAGMA table_info(issue_feedback)").fetchall()]
conn2.close()
check("pr_merged" in cols, "migration: pr_merged column added")
check("root_cause_match" in cols, "migration: root_cause_match column added")
check("estimated_cost_prevented" in cols, "migration: estimated_cost_prevented column added")
rows2 = fb_store.get_all_feedback()
check(len(rows2) == 1 and rows2[0]["id"] == "old-1", "migration: existing row preserved")
if os.path.isfile(mig_db):
    os.remove(mig_db)
fb_store.DB_PATH = orig_db


# ── M15: Stable issue ID ──────────────────────────────────────────────────────
print("\n=== M15-1: _stable_id() uniqueness ===")
from src.policy import evaluate_tier, _stable_id

# same type + source, different targets → different IDs
i1 = {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"}
i2 = {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-c"}
check(_stable_id(i1) != _stable_id(i2), "different targets → different IDs")

# same issue → same ID (deterministic)
check(_stable_id(i1) == _stable_id(i1), "same issue → same ID (deterministic)")

# list target (port-conflict) → stable hash
i3 = {"type": "port-conflict", "source_service": "svc-a", "target_service": ["svc-b", "svc-c"]}
i3b = {"type": "port-conflict", "source_service": "svc-a", "target_service": ["svc-c", "svc-b"]}
check(_stable_id(i3) == _stable_id(i3b), "list target order-independent (sorted before hash)")

# ID format: type|source|8-char-hex
id_val = _stable_id(i1)
parts = id_val.split("|")
check(len(parts) == 3, f"ID has 3 pipe-separated parts (got {len(parts)})")
check(parts[0] == "missing-service", "ID part[0] is issue type")
check(parts[1] == "svc-a", "ID part[1] is source_service")
check(len(parts[2]) == 8, f"ID part[2] is 8-char hash (got {len(parts[2])})")

print("\n=== M15-2: evaluate_tier uses stable ID ===")
result = evaluate_tier(i1)
check("id" in result, "evaluate_tier result has id field")
check(result["id"] == _stable_id(i1), "evaluate_tier id matches _stable_id()")

# two issues same type+source, different targets → no collision
r1 = evaluate_tier(i1)
r2 = evaluate_tier(i2)
check(r1["id"] != r2["id"], "no ID collision for same-type same-source different-target")

print("\n=== M15-3: gate.py --json output ===")
import subprocess, tempfile as tf

tmp_issues = os.path.join(tf.gettempdir(), "m15_issues.json")
tmp_report = os.path.join(tf.gettempdir(), "m15_gate_report.json")

# write a minimal issues file with one T1 issue
issues_data = [{"type": "missing-service", "severity": "HIGH", "confidence": 0.85,
                "source_service": "svc-a", "target_service": "svc-b", "evidence": "test"}]
with open(tmp_issues, "w") as f:
    json.dump(issues_data, f)

r = subprocess.run(
    [sys.executable, "src/gate.py", tmp_issues, "--block-tiers", "T1,T3",
     "--json", tmp_report],
    capture_output=True, text=True, cwd=ROOT, timeout=15
)
check(r.returncode != 0, "gate exits 1 on T1 issue")
check(os.path.isfile(tmp_report), "--json flag creates report file")

with open(tmp_report) as f:
    report = json.load(f)
check("timestamp" in report, "report has timestamp")
check("total" in report, "report has total")
check("blocked" in report, "report has blocked")
check("override" in report, "report has override")
check("block_tiers" in report, "report has block_tiers")
check("blocking_issues" in report, "report has blocking_issues")
check(report["blocked"] is True, "report blocked=True for T1 issue")
check(report["total"] == 1, "report total=1")
check(len(report["blocking_issues"]) == 1, "report has 1 blocking issue")

# --override + --json: blocked=False in report, exit 0
r2 = subprocess.run(
    [sys.executable, "src/gate.py", tmp_issues, "--block-tiers", "T1,T3",
     "--override", "--json", tmp_report],
    capture_output=True, text=True, cwd=ROOT, timeout=15
)
check(r2.returncode == 0, "--override exits 0")
with open(tmp_report) as f:
    report2 = json.load(f)
check(report2["blocked"] is False, "--override: report blocked=False")
check(report2["override"] is True, "--override: report override=True")

for p in (tmp_issues, tmp_report):
    if os.path.isfile(p):
        os.remove(p)

print("\n=== M15-4: _drift_trend() ===")
from src.drift_detector import _drift_trend

check(_drift_trend([]) == "stable", "empty history → stable")
check(_drift_trend([{"errors": 1, "total": 10}]) == "stable", "single entry → stable")

rising = [{"errors": i, "total": 10} for i in range(1, 6)]   # 10%→50%
check(_drift_trend(rising) == "rising", "increasing error rate → rising")

falling = [{"errors": 5 - i, "total": 10} for i in range(5)]  # 50%→10%
check(_drift_trend(falling) == "falling", "decreasing error rate → falling")

flat = [{"errors": 2, "total": 10}] * 5
check(_drift_trend(flat) == "stable", "flat error rate → stable")

print("\n=== M15-5: drift evidence includes trend label ===")
from src.drift_detector import detect_drift
import unittest.mock as mock

with mock.patch("src.drift_detector._load_history", return_value=[
    {"errors": 1, "total": 10}, {"errors": 2, "total": 10},
    {"errors": 3, "total": 10}, {"errors": 4, "total": 10},
]):
    with mock.patch("src.drift_detector._save_history"):
        issues = detect_drift(["e"] * 3, 10)  # 30% → HIGH

check(len(issues) == 1, "30% drift fires HIGH issue")
check("trend:" in issues[0]["evidence"], "drift evidence contains 'trend:' label")


# ── M16: LLM prompt enrichment ────────────────────────────────────────────────
print("\n=== M16-1: build_prompt() includes tier and blocks_ci ===")
from src.llm.prompts import build_prompt

issue_with_tier = {
    "type": "missing-service",
    "source_service": "svc-a",
    "evidence": "svc-b missing",
    "tier": "T1",
    "blocks_ci": True,
}
prompt = build_prompt(issue_with_tier, {"target_service": "svc-b", "known_services": []})
check("T1" in prompt, "prompt contains tier T1")
check("True" in prompt or "blocks_ci" in prompt, "prompt contains blocks_ci")

# issue without tier → prompt still works (no KeyError)
issue_no_tier = {"type": "missing-service", "source_service": "svc-a", "evidence": ""}
prompt2 = build_prompt(issue_no_tier, {"target_service": "svc-b", "known_services": []})
check("missing-service" in prompt2, "prompt works without tier field")

# T3 issue
issue_t3 = {"type": "version-mismatch", "source_service": "svc-a", "evidence": "",
             "tier": "T3", "blocks_ci": True}
prompt3 = build_prompt(issue_t3, {"target_service": "svc-b", "known_services": []})
check("T3" in prompt3, "prompt contains tier T3")

print("\n=== M16-2: bazelrc_parser extracts --define flags ===")
from src.parser.parsers.bazelrc_parser import BazelrcParser
from src.parser.models import ParseResult

with tempfile.TemporaryDirectory() as tmpdir:
    bazelrc_path = os.path.join(tmpdir, ".bazelrc")
    with open(bazelrc_path, "w") as f:
        f.write("# SDV workspace bazelrc\n")
        f.write("build --define=SDV_TARGET=x86_64\n")
        f.write("build --define=BUILD_ENV=production\n")
        f.write("test --define=TEST_MODE=unit\n")
        f.write("# comment line\n")
        f.write("build --copt=-O2\n")  # not a --define, should be ignored

    result = ParseResult()
    BazelrcParser().parse(tmpdir, result)

    check(len(result.services) == 1, "bazelrc parser produces 1 service for workspace with defines")
    if result.services:
        svc = result.services[0]
        check("SDV_TARGET" in svc.env_vars, "env_vars contains SDV_TARGET")
        check(svc.env_vars.get("SDV_TARGET") == "x86_64", "SDV_TARGET=x86_64")
        check("BUILD_ENV" in svc.env_vars, "env_vars contains BUILD_ENV")
        check(svc.env_vars.get("BUILD_ENV") == "production", "BUILD_ENV=production")
        check("TEST_MODE" in svc.env_vars, "env_vars contains TEST_MODE")
        check(bazelrc_path in svc.source_files, "source_files contains .bazelrc path")

print("\n=== M16-3: bazelrc_parser no defines → no service ===")
with tempfile.TemporaryDirectory() as tmpdir:
    bazelrc_path = os.path.join(tmpdir, ".bazelrc")
    with open(bazelrc_path, "w") as f:
        f.write("build --copt=-O2\n")
        f.write("build --jobs=4\n")

    result = ParseResult()
    BazelrcParser().parse(tmpdir, result)
    check(len(result.services) == 0, "no --define flags → no service produced")

print("\n=== M16-4: bazelrc_parser empty/missing file → no crash ===")
with tempfile.TemporaryDirectory() as tmpdir:
    result = ParseResult()
    BazelrcParser().parse(tmpdir, result)
    check(len(result.services) == 0, "no .bazelrc file → 0 services, no crash")


# ── SUMMARY ──────────────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"M14/M15/M16 TESTS: {passed} passed, {failed} failed")
if errors:
    print("\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL TESTS PASSED")
sys.exit(0 if failed == 0 else 1)
