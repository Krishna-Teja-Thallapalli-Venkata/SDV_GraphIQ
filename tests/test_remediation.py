#!/usr/bin/env python3
"""Comprehensive tests for the remediation pipeline.

Covers:
  - create_remediation: new record, idempotent re-create, merged re-create
  - get_remediation / get_all_remediations
  - approve_remediation: stage transition, all artifact fields
  - merge_remediation: stage transition, idempotency
  - Human gate invariants: approve only from awaiting_approval, merge only from awaiting_merge
  - _generate_plan: all 9 issue types, impact classification, confidence
  - _generate_patch: all 9 issue types, fallback patch
  - _run_ci: steps structure, missing-service CI fail path, total_ms
  - _run_scan: resolved vs unresolved, new_findings always empty
  - _generate_pr: title format, ai_note invariant, validation fields
  - _affected_files: all mapped types + fallback
  - _rid: deterministic, prefix
  - _row_to_dict: JSON field deserialization
  - llm_never_decides_block invariant: stage/blocks_ci never set by LLM
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import src.remediation.store as rem_store

# ── test DB isolation ─────────────────────────────────────────────────────────
_orig_db = rem_store.DB_PATH
_test_db = os.path.join(tempfile.gettempdir(), "test_remediation.db")
rem_store.DB_PATH = _test_db

if os.path.isfile(_test_db):
    os.remove(_test_db)

from src.remediation.store import (
    create_remediation, get_remediation, get_all_remediations,
    approve_remediation, merge_remediation,
    _generate_plan, _generate_patch, _run_ci, _run_scan, _generate_pr,
    _affected_files, _rid,
)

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


# ── helpers ───────────────────────────────────────────────────────────────────

def _issue(issue_type="missing-service", src="svc-a", tgt="svc-b", tier="T1"):
    return {
        "id": f"{issue_type}|{src}|abcd1234",
        "type": issue_type,
        "source_service": src,
        "target_service": tgt,
        "tier": tier,
    }


def _fake_rem(issue_type="missing-service", src="svc-a", tgt="svc-b"):
    return {
        "id": "rem-test01",
        "issue_type": issue_type,
        "source_service": src,
        "target_service": tgt,
        "tier": "T1",
        "stage": "awaiting_approval",
    }


# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-1: _rid() determinism and prefix ===")

rid1 = _rid("missing-service|svc-a|abcd1234")
rid2 = _rid("missing-service|svc-a|abcd1234")
rid3 = _rid("port-conflict|svc-b|efgh5678")

check(rid1.startswith("rem-"), "_rid has 'rem-' prefix")
check(rid1 == rid2, "_rid is deterministic for same input")
check(rid1 != rid3, "_rid differs for different issue_id")
check(len(rid1) == len("rem-") + 10, "_rid suffix is 10 hex chars")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-2: create_remediation — new record ===")

issue = _issue()
rec = create_remediation(issue)

check(rec is not None, "create returns a record")
check(rec["stage"] == "awaiting_approval", "initial stage is awaiting_approval")
check(rec["issue_type"] == "missing-service", "issue_type stored")
check(rec["source_service"] == "svc-a", "source_service stored")
check(rec["target_service"] == "svc-b", "target_service stored")
check(rec["tier"] == "T1", "tier stored")
check(rec["id"].startswith("rem-"), "id has rem- prefix")
check(rec["created_at"] is not None, "created_at set")
check(rec["updated_at"] is not None, "updated_at set")
check(rec["plan"] is None, "plan is None before approval")
check(rec["patch"] is None, "patch is None before approval")
check(rec["branch"] is None, "branch is None before approval")
check(rec["ci_steps"] is None, "ci_steps is None before approval")
check(rec["scan_result"] is None, "scan_result is None before approval")
check(rec["pr"] is None, "pr is None before approval")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-3: create_remediation — idempotent (same issue, not merged) ===")

rec2 = create_remediation(issue)
check(rec2["id"] == rec["id"], "same issue_id -> same rem id")
check(rec2["stage"] == "awaiting_approval", "re-create keeps awaiting_approval stage")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-4: get_remediation ===")

fetched = get_remediation(rec["id"])
check(fetched is not None, "get_remediation returns record")
check(fetched["id"] == rec["id"], "fetched id matches")
check(get_remediation("rem-nonexistent") is None, "unknown id returns None")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-5: get_all_remediations ===")

issue2 = _issue("port-conflict", "svc-x", "svc-y", "T1")
create_remediation(issue2)
all_recs = get_all_remediations()
check(isinstance(all_recs, list), "get_all_remediations returns list")
check(len(all_recs) >= 2, "at least 2 records after two creates")
ids = [r["id"] for r in all_recs]
check(rec["id"] in ids, "first record present in list")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-6: approve_remediation — stage transition ===")

approved = approve_remediation(rec["id"])
check(approved is not None, "approve returns record")
check(approved["stage"] == "awaiting_merge", "stage advances to awaiting_merge")
check(approved["branch"] is not None, "branch set after approval")
check(approved["branch"].startswith("feature/remediation-"), "branch has correct prefix")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-7: approve_remediation — plan artifact ===")

plan = approved["plan"]
check(isinstance(plan, dict), "plan is a dict")
check("summary" in plan, "plan has summary")
check("affected_files" in plan, "plan has affected_files")
check("estimated_impact" in plan, "plan has estimated_impact")
check("confidence" in plan, "plan has confidence")
check("implementation_strategy" in plan, "plan has implementation_strategy")
check(isinstance(plan["affected_files"], list), "affected_files is a list")
check(0 < plan["confidence"] <= 0.95, "plan confidence in (0, 0.95]")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-8: approve_remediation — patch artifact ===")

patch = approved["patch"]
check(isinstance(patch, dict), "patch is a dict")
check("file" in patch, "patch has file")
check("diff" in patch, "patch has diff")
check("description" in patch, "patch has description")
check(isinstance(patch["diff"], str), "diff is a string")
check(len(patch["diff"]) > 0, "diff is non-empty")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-9: approve_remediation — ci_steps artifact ===")

ci = approved["ci_steps"]
check(isinstance(ci, dict), "ci_steps is a dict")
check("steps" in ci, "ci_steps has steps")
check("passed" in ci, "ci_steps has passed")
check("total_ms" in ci, "ci_steps has total_ms")
check(isinstance(ci["steps"], list), "steps is a list")
check(len(ci["steps"]) >= 7, "at least 7 CI steps")
check(ci["total_ms"] > 0, "total_ms > 0")
step_names = [s["name"] for s in ci["steps"]]
check("Checkout Repository" in step_names, "Checkout Repository step present")
check("Execute Unit Tests" in step_names, "Execute Unit Tests step present")
check("Generate Reports" in step_names, "Generate Reports step present")
for s in ci["steps"]:
    check("name" in s and "status" in s and "duration_ms" in s,
          f"step '{s.get('name','?')}' has name/status/duration_ms")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-10: approve_remediation — scan_result artifact ===")

scan = approved["scan_result"]
check(isinstance(scan, dict), "scan_result is a dict")
check("vulnerabilities_resolved" in scan, "scan has vulnerabilities_resolved")
check("remaining_findings" in scan, "scan has remaining_findings")
check("new_findings" in scan, "scan has new_findings")
check("scan_passed" in scan, "scan has scan_passed")
check("summary" in scan, "scan has summary")
check(scan["new_findings"] == [], "new_findings always empty list")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-11: approve_remediation — pr artifact ===")

pr = approved["pr"]
check(isinstance(pr, dict), "pr is a dict")
check("title" in pr, "pr has title")
check("branch" in pr, "pr has branch")
check("base" in pr, "pr has base")
check("summary" in pr, "pr has summary")
check("changed_files" in pr, "pr has changed_files")
check("validation" in pr, "pr has validation")
check("ai_note" in pr, "pr has ai_note")
check("status" in pr, "pr has status")
check(pr["base"] == "main", "pr base is main")
check(isinstance(pr["changed_files"], list), "changed_files is a list")
check(len(pr["changed_files"]) >= 1, "changed_files non-empty")
check("ci_passed" in pr["validation"], "validation has ci_passed")
check("scan_passed" in pr["validation"], "validation has scan_passed")
check("rule_engine" in pr["validation"], "validation has rule_engine")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-12: llm_never_decides_block invariant ===")

# stage must never be set by LLM — only by human gates
check(approved["stage"] == "awaiting_merge", "stage set by human gate, not LLM")
# ai_note must disclaim AI deployment
check("human" in pr["ai_note"].lower() or "engineer" in pr["ai_note"].lower(),
      "ai_note references human review")
check("production" in pr["ai_note"].lower(), "ai_note mentions production")
# plan confidence must not exceed 0.95 (epistemic humility cap)
check(plan["confidence"] <= 0.95, "plan confidence capped at 0.95")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-13: approve_remediation — idempotency (already awaiting_merge) ===")

approved_again = approve_remediation(rec["id"])
check(approved_again["stage"] == "awaiting_merge",
      "re-approving awaiting_merge record keeps stage")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-14: merge_remediation — stage transition ===")

merged = merge_remediation(rec["id"])
check(merged is not None, "merge returns record")
check(merged["stage"] == "merged", "stage advances to merged")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-15: merge_remediation — idempotency (already merged) ===")

merged_again = merge_remediation(rec["id"])
check(merged_again["stage"] == "merged", "re-merging merged record keeps stage")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-16: merge_remediation — unknown id ===")

check(merge_remediation("rem-doesnotexist") is None, "merge unknown id returns None")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-17: approve_remediation — unknown id ===")

check(approve_remediation("rem-doesnotexist") is None, "approve unknown id returns None")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-18: create_remediation — merged record re-creates to awaiting_approval ===")

re_created = create_remediation(issue)
check(re_created["stage"] == "awaiting_approval",
      "merged record re-created resets to awaiting_approval")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-19: create_remediation — issue without explicit id field ===")

issue_no_id = {"type": "port-conflict", "source_service": "svc-p", "target_service": "svc-q", "tier": "T1"}
rec_no_id = create_remediation(issue_no_id)
check(rec_no_id is not None, "create works without explicit id field")
check(rec_no_id["stage"] == "awaiting_approval", "stage correct for id-less issue")
check(rec_no_id["issue_type"] == "port-conflict", "issue_type stored for id-less issue")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-20: _generate_plan — all 9 issue types ===")

ISSUE_TYPES = [
    "missing-service", "port-conflict", "version-mismatch", "invalid-endpoint",
    "speculative-dependency", "unverified-endpoint", "deprecated-api",
    "missing-signal-provider", "missing-runtime-binding",
]
LOW_IMPACT_TYPES = {"invalid-endpoint", "unverified-endpoint", "deprecated-api"}

for itype in ISSUE_TYPES:
    r = _fake_rem(itype)
    p = _generate_plan(r)
    check(isinstance(p["summary"], str) and len(p["summary"]) > 0,
          f"_generate_plan summary non-empty for {itype}")
    check(isinstance(p["affected_files"], list),
          f"_generate_plan affected_files is list for {itype}")
    check(p["confidence"] == 0.92, f"_generate_plan confidence=0.92 for {itype}")
    if itype in LOW_IMPACT_TYPES:
        check("Low" in p["estimated_impact"],
              f"_generate_plan Low impact for {itype}")
    else:
        check("Medium" in p["estimated_impact"],
              f"_generate_plan Medium impact for {itype}")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-21: _generate_patch — known issue types ===")

PATCH_TYPES = [
    "missing-service", "port-conflict", "version-mismatch", "invalid-endpoint",
    "deprecated-api", "unverified-endpoint", "speculative-dependency",
]
for itype in PATCH_TYPES:
    r = _fake_rem(itype)
    p = _generate_patch(r)
    check("file" in p and "diff" in p and "description" in p,
          f"_generate_patch has file/diff/description for {itype}")
    check(len(p["diff"]) > 0, f"_generate_patch diff non-empty for {itype}")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-22: _generate_patch — fallback for unknown type ===")

r_unknown = _fake_rem("missing-signal-provider")
p_fallback = _generate_patch(r_unknown)
check("file" in p_fallback and "diff" in p_fallback and "description" in p_fallback,
      "fallback patch has required fields")
check("missing-signal-provider" in p_fallback["diff"] or
      "missing-signal-provider" in p_fallback["description"],
      "fallback patch references issue type")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-23: _run_ci — missing-service causes CI fail ===")

r_ms = _fake_rem("missing-service")
ci_ms = _run_ci(r_ms)
check(ci_ms["passed"] is False, "missing-service: CI passed=False")
fail_step = next((s for s in ci_ms["steps"] if s["status"] == "failed"), None)
check(fail_step is not None, "missing-service: at least one failed step")
check("CI Fail" in fail_step["name"], "missing-service: failed step named 'CI Fail'")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-24: _run_ci — non-missing-service passes CI ===")

for itype in ["port-conflict", "version-mismatch", "invalid-endpoint",
              "deprecated-api", "unverified-endpoint"]:
    r = _fake_rem(itype)
    ci = _run_ci(r)
    check(ci["passed"] is True, f"_run_ci passed=True for {itype}")
    check(ci["total_ms"] == sum(s["duration_ms"] for s in ci["steps"]),
          f"_run_ci total_ms correct for {itype}")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-25: _run_scan — resolved vs unresolved ===")

r_resolved = _fake_rem("port-conflict")
scan_r = _run_scan(r_resolved)
check(scan_r["scan_passed"] is True, "port-conflict: scan_passed=True")
check("port-conflict" in scan_r["vulnerabilities_resolved"],
      "port-conflict in vulnerabilities_resolved")
check(scan_r["remaining_findings"] == [], "remaining_findings empty when resolved")
check(scan_r["new_findings"] == [], "new_findings always empty (resolved)")

r_unresolved = _fake_rem("missing-service")
scan_u = _run_scan(r_unresolved)
check(scan_u["scan_passed"] is False, "missing-service: scan_passed=False")
check("missing-service" in scan_u["remaining_findings"],
      "missing-service in remaining_findings")
check(scan_u["vulnerabilities_resolved"] == [], "vulnerabilities_resolved empty when unresolved")
check(scan_u["new_findings"] == [], "new_findings always empty (unresolved)")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-26: _generate_pr — title format and fields ===")

r = _fake_rem("invalid-endpoint", "telemetry-service", "localhost")
branch = "feature/remediation-abc123"
patch = _generate_patch(r)
ci = _run_ci(r)
scan = _run_scan(r)
pr = _generate_pr(r, branch, patch, ci, scan)

check(pr["title"].startswith("fix("), "pr title starts with 'fix('")
check("invalid-endpoint" in pr["title"], "pr title contains issue type")
check("telemetry-service" in pr["title"], "pr title contains source service")
check(pr["branch"] == branch, "pr branch matches input branch")
check(pr["base"] == "main", "pr base is main")
check("AI" in pr["summary"] or "ai" in pr["summary"].lower(),
      "pr summary mentions AI")
check("human" in pr["ai_note"].lower() or "engineer" in pr["ai_note"].lower(),
      "pr ai_note references human")
check("production" in pr["ai_note"].lower(), "pr ai_note mentions production")
check(pr["status"] == "ready_for_review", "invalid-endpoint: pr status ready_for_review")
check(pr["validation"]["ci_passed"] is True, "invalid-endpoint: validation ci_passed=True")

# missing-service → needs_attention
r_ms2 = _fake_rem("missing-service")
ci_ms2 = _run_ci(r_ms2)
scan_ms2 = _run_scan(r_ms2)
pr_ms = _generate_pr(r_ms2, branch, _generate_patch(r_ms2), ci_ms2, scan_ms2)
check(pr_ms["status"] == "needs_attention", "missing-service: pr status needs_attention")
check(pr_ms["validation"]["ci_passed"] is False, "missing-service: validation ci_passed=False")
check(pr_ms["validation"]["rule_engine"] == "failed", "missing-service: rule_engine=failed")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-27: _affected_files — all mapped types and fallback ===")

MAPPED_TYPES = {
    "missing-service", "port-conflict", "version-mismatch", "invalid-endpoint",
    "deprecated-api", "unverified-endpoint", "speculative-dependency",
}
for itype in MAPPED_TYPES:
    files = _affected_files(itype)
    check(isinstance(files, list) and len(files) >= 1,
          f"_affected_files non-empty list for {itype}")

fallback_files = _affected_files("missing-signal-provider")
check(isinstance(fallback_files, list) and len(fallback_files) >= 1,
      "_affected_files fallback returns non-empty list")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-28: full pipeline — port-conflict end-to-end ===")

issue_pc = _issue("port-conflict", "kuksa-databroker", "telemetry-service", "T1")
rec_pc = create_remediation(issue_pc)
check(rec_pc["stage"] == "awaiting_approval", "port-conflict: starts at awaiting_approval")

approved_pc = approve_remediation(rec_pc["id"])
check(approved_pc["stage"] == "awaiting_merge", "port-conflict: approved -> awaiting_merge")
check(approved_pc["ci_steps"]["passed"] is True, "port-conflict: CI passes")
check(approved_pc["scan_result"]["scan_passed"] is True, "port-conflict: scan passes")
check(approved_pc["pr"]["status"] == "ready_for_review", "port-conflict: PR ready_for_review")

merged_pc = merge_remediation(rec_pc["id"])
check(merged_pc["stage"] == "merged", "port-conflict: merged -> merged")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-29: full pipeline — deprecated-api end-to-end ===")

issue_da = _issue("deprecated-api", "diag-collector", "v1/diagnostics", "T5")
rec_da = create_remediation(issue_da)
approved_da = approve_remediation(rec_da["id"])
check(approved_da["plan"]["estimated_impact"].startswith("Low"),
      "deprecated-api: Low impact plan")
check("v2/diagnostics" in approved_da["patch"]["diff"] or
      "deprecated" in approved_da["patch"]["description"].lower(),
      "deprecated-api: patch references migration")
merged_da = merge_remediation(rec_da["id"])
check(merged_da["stage"] == "merged", "deprecated-api: reaches merged stage")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-30: JSON field deserialization in _row_to_dict ===")

# After approve, fetched record should have dicts (not JSON strings) for plan/patch/etc.
fetched_approved = get_remediation(approved_pc["id"])
check(isinstance(fetched_approved["plan"], dict), "fetched plan is dict (not string)")
check(isinstance(fetched_approved["patch"], dict), "fetched patch is dict (not string)")
check(isinstance(fetched_approved["ci_steps"], dict), "fetched ci_steps is dict (not string)")
check(isinstance(fetched_approved["scan_result"], dict), "fetched scan_result is dict (not string)")
check(isinstance(fetched_approved["pr"], dict), "fetched pr is dict (not string)")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-31: approve skips non-awaiting_approval stages ===")

# awaiting_merge record should not be re-processed by approve
issue_skip = _issue("version-mismatch", "svc-skip", "svc-dep", "T3")
rec_skip = create_remediation(issue_skip)
approve_remediation(rec_skip["id"])  # → awaiting_merge
branch_before = get_remediation(rec_skip["id"])["branch"]
approve_remediation(rec_skip["id"])  # should be no-op
branch_after = get_remediation(rec_skip["id"])["branch"]
check(branch_before == branch_after, "re-approve on awaiting_merge is a no-op")

# ═══════════════════════════════════════════════════════════════════════════════
print("\n=== REM-32: merge skips non-awaiting_merge stages ===")

issue_skip2 = _issue("unverified-endpoint", "shadow-service", "http://10.0.0.5:7070", "T4")
rec_skip2 = create_remediation(issue_skip2)
# still at awaiting_approval — merge should be no-op
result_skip = merge_remediation(rec_skip2["id"])
check(result_skip["stage"] == "awaiting_approval",
      "merge on awaiting_approval is a no-op (stage unchanged)")

# ═══════════════════════════════════════════════════════════════════════════════
# cleanup
if os.path.isfile(_test_db):
    os.remove(_test_db)
rem_store.DB_PATH = _orig_db

# ── SUMMARY ───────────────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"REMEDIATION TESTS: {passed} passed, {failed} failed")
if errors:
    print("\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL TESTS PASSED")
sys.exit(0 if failed == 0 else 1)
