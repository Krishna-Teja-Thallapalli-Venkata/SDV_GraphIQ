#!/usr/bin/env python3
"""Tests for M9 — CI block hardening and housekeeping."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")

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


def run_parser(workspace, out_path):
    import subprocess
    result = subprocess.run(
        [sys.executable, "src/parser/run.py", workspace, "--output", out_path],
        capture_output=True, text=True, cwd=ROOT, timeout=30
    )
    return result


def run_analyzer(svc_path, out_path):
    import subprocess
    result = subprocess.run(
        [sys.executable, "src/analyze.py", svc_path, "--output", out_path],
        capture_output=True, text=True, cwd=ROOT, timeout=30
    )
    return result


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ─── TEST 1: BazelParser no dead imports ─────────────────────────────────
print("\n=== TEST 1: BazelParser no dead imports ===")
with open(os.path.join(ROOT, "src", "parser", "parsers", "bazel_parser.py"), encoding="utf-8") as f:
    content = f.read()
check("extract_version_constraint" not in content,
      "bazel_parser.py does not import extract_version_constraint")


# ─── TEST 2: Systemd parser regex fix ───────────────────────────────────
print("\n=== TEST 2: Systemd parser regex fix ===")
tmp = os.path.join(tempfile.gettempdir(), "m9_t2_svc.json")
r = run_parser(os.path.join(SAMPLES, "systemd"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "systemd parser exits 0")
sensor = [s for s in svc if "Sensor" in s.get("service_name", "")]
check(len(sensor) >= 1, "sensor service found")
if sensor:
    check(sensor[0].get("provided_version") == "1.0.0",
          "sensor version correctly parsed as 1.0.0 (got '{}')".format(
              sensor[0].get("provided_version")))


# ─── TEST 3: Lifecycle parser no dead run_targets code ──────────────────
print("\n=== TEST 3: Lifecycle parser no run_targets dead code ===")
with open(os.path.join(ROOT, "src", "parser", "parsers", "lifecycle_config_parser.py"), encoding="utf-8") as f:
    content = f.read()
check("run_targets" not in content,
      "lifecycle_config_parser.py no run_targets dead code")


# ─── TEST 4: Policy adds id field ────────────────────────────────────────
print("\n=== TEST 4: Policy evaluate_tier adds id field ===")
from src.policy import evaluate_tier
issue = {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"}
result = evaluate_tier(issue)
check("id" in result, "evaluate_tier returns id field")
check(result["id"].startswith("missing-service|svc-a|"), "id format: type|source_service|hash")
check(result["type"] == "missing-service", "type preserved")
check(result["source_service"] == "svc-a", "source_service preserved")


# ─── TEST 5: Drift detector ─────────────────────────────────────────────
print("\n=== TEST 5: Drift detector ===")
from src.drift_detector import detect_drift

# No drift
issues_clean = detect_drift([], 10)
check(len(issues_clean) == 0, "no drift: 0 issues")

# High drift
issues_bad = detect_drift(["err1", "err2", "err3"], 10)
check(len(issues_bad) >= 1, "30% drift: at least 1 issue")
if issues_bad:
    check(issues_bad[0]["type"] == "parse-drift", "drift issue type")
    check(issues_bad[0]["source_service"] == "drift_detector", "drift source")

# 10% drift threshold
issues_med = detect_drift(["err1"], 10)
check(len(issues_med) >= 1, "10% drift: at least 1 issue")
if issues_med:
    check(issues_med[0]["severity"] in ("MEDIUM",),
          "10% drift severity MEDIUM")


# ─── TEST 6: Feedback store details wiring ───────────────────────────────
print("\n=== TEST 6: Feedback store details wiring ===")
# Clear feedback test DB path
import src.feedback.store as fb_store
orig_db = fb_store.DB_PATH
fb_store.DB_PATH = os.path.join(tempfile.gettempdir(), "m9_test_feedback.db")

# Clean up
if os.path.isfile(fb_store.DB_PATH):
    os.remove(fb_store.DB_PATH)

# Record feedback with details
from src.feedback.store import record_feedback, update_issue_details, get_all_feedback
record_feedback("test-id", True)
update_issue_details("test-id", "missing-service", "svc-a", "svc-b", "T1", 0.95)
all_fb = get_all_feedback()
check(len(all_fb) >= 1, "feedback stored")
matching = [f for f in all_fb if f["id"] == "test-id"]
check(len(matching) == 1, "test-id found")
if matching:
    fb = matching[0]
    check(fb["issue_type"] == "missing-service",
          "issue_type filled (got '{}')".format(fb["issue_type"]))
    check(fb["source_service"] == "svc-a",
          "source_service filled (got '{}')".format(fb["source_service"]))
    check(fb["tier"] == "T1",
          "tier filled (got '{}')".format(fb["tier"]))

# Clean up
if os.path.isfile(fb_store.DB_PATH):
    os.remove(fb_store.DB_PATH)
fb_store.DB_PATH = orig_db


# ─── TEST 7: Full pipeline still works ───────────────────────────────────
print("\n=== TEST 7: Full pipeline integrity ===")
tmp_svc = os.path.join(tempfile.gettempdir(), "m9_t7_svc.json")
tmp_iss = os.path.join(tempfile.gettempdir(), "m9_t7_iss.json")
r = run_parser(os.path.join(SAMPLES, "score-broken"), tmp_svc)
check(r.returncode == 0, "parser exits 0")
svc = load_json(tmp_svc)
sp = [s for s in svc if s.get("service_name") == "score_workspace_broken"]
check(len(sp) >= 1, "score_workspace_broken found")

r2 = run_analyzer(tmp_svc, tmp_iss)
issues = load_json(tmp_iss)
check(r2.returncode == 0, "analyzer exits 0")
check(len(issues) >= 4, "at least 4 issues detected")
missing = [i for i in issues if i["type"] == "missing-service"]
check(len(missing) >= 4, "at least 4 missing-service issues")

# Run gate
import subprocess
r3 = subprocess.run(
    [sys.executable, "src/gate.py", tmp_iss, "--block-tiers", "T1,T3"],
    capture_output=True, text=True, cwd=ROOT, timeout=30
)
check(r3.returncode != 0, "gate blocks on T1/T3 issues")


# ─── TEST 8: CI workflow no continue-on-error ────────────────────────────
print("\n=== TEST 8: CI workflow no continue-on-error ===")
with open(os.path.join(ROOT, ".github", "workflows", "sdv-analyze.yml"), encoding="utf-8") as f:
    content = f.read()
check("continue-on-error" not in content,
      "CI workflow has no continue-on-error")
check("if: always()" in content,
      "CI workflow has if: always() on result steps")


# ─── TEST 9: requirements.txt exists ────────────────────────────────────
print("\n=== TEST 9: requirements.txt ===")
req_path = os.path.join(ROOT, "requirements.txt")
check(os.path.isfile(req_path), "requirements.txt exists")
if os.path.isfile(req_path):
    with open(req_path, encoding="utf-8") as f:
        req_content = f.read()
    check("pyyaml" in req_content.lower(),
          "requirements.txt includes pyyaml")


# ─── TEST 10: Explain module ──────────────────────────────────────
print("\n=== TEST 10: Explain module ===")
from src.explain import explain_issue, EXPLANATIONS

miss = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})
check(miss["title"] == "Missing Service Dependency", "missing-service: title")
check("svc-a" in miss["explanation"], "missing-service: explanation contains source")
check("svc-b" in miss["explanation"], "missing-service: explanation contains target")
check("svc-b" in miss["fix"], "missing-service: fix contains target")

unknown = explain_issue({"type": "unknown-type", "source_service": "x"})
check(unknown["title"] == "Unknown Issue Type", "unknown: title fallback")

port = explain_issue({"type": "port-conflict", "source_service": "svc-a", "target_service": ["svc-b", "svc-c"], "port": 8080})
check(port["title"] == "Port Conflict", "port-conflict: title")
check("8080" in port["explanation"], "port-conflict: explanation contains port")

for t in ["missing-service", "version-mismatch", "port-conflict", "invalid-endpoint", "parse-drift"]:
    check(t in EXPLANATIONS, f"template exists for {t}")

explanation = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})
check("block" not in explanation.get("fix", "").lower(),
      "llm_never_decides_block: fix does not contain 'block'")
check("override" not in explanation.get("fix", "").lower(),
      "llm_never_decides_block: fix does not contain 'override'")


# ─── TEST 11: M8 S-CORE rule pack ──────────────────────────────────
print("\n=== TEST 11: M8 S-CORE rule pack ===")
from src.rules.detection_rules import detect_missing_signal_providers, detect_missing_runtime_bindings
from src.parser.models import Service

# Test missing-signal-provider (no signals = no issues)
no_signal_svcs = [Service(service_name="a", subscribed_signals=[], published_signals=[])]
no_sig_issues = detect_missing_signal_providers(no_signal_svcs, set())
check(len(no_sig_issues) == 0, "no signals: 0 issues")

# Test missing-signal-provider with subscribed but no publisher
sig_svcs = [
    Service(service_name="a", subscribed_signals=["sig1"]),
    Service(service_name="b", published_signals=["sig2"]),
]
sig_issues = detect_missing_signal_providers(sig_svcs, {"a", "b"})
check(len(sig_issues) == 1, "missing signal: 1 issue")
if sig_issues:
    check(sig_issues[0]["type"] == "missing-signal-provider",
          "missing-signal-provider type")
    check(sig_issues[0]["source_service"] == "a",
          "missing-signal-provider source")
    check(sig_issues[0]["signal_name"] == "sig1",
          "missing-signal-provider signal_name")

# Test no missing when publisher exists
pub_svcs = [
    Service(service_name="a", subscribed_signals=["sig1"]),
    Service(service_name="b", published_signals=["sig1"]),
]
pub_issues = detect_missing_signal_providers(pub_svcs, {"a", "b"})
check(len(pub_issues) == 0, "signal published: 0 issues")

# Test missing-runtime-binding (native = no issue)
native_svcs = [Service(service_name="a", runtime="native")]
native_issues = detect_missing_runtime_bindings(native_svcs)
check(len(native_issues) == 0, "native runtime: 0 issues")

# Test missing-runtime-binding (non-native = issue)
non_native_svcs = [Service(service_name="a", runtime="container")]
non_native_issues = detect_missing_runtime_bindings(non_native_svcs)
check(len(non_native_issues) == 1, "container runtime: 1 issue")
if non_native_issues:
    check(non_native_issues[0]["type"] == "missing-runtime-binding",
          "missing-runtime-binding type")
    check(non_native_issues[0]["runtime"] == "container",
          "missing-runtime-binding runtime")

# Test severity entries exist
from src.rules.severity import SEVERITY_TABLE
check("missing-signal-provider" in SEVERITY_TABLE,
      "missing-signal-provider severity defined")
check("missing-runtime-binding" in SEVERITY_TABLE,
      "missing-runtime-binding severity defined")

# Test explain templates for new issue types
check("missing-signal-provider" in EXPLANATIONS,
      "explain template for missing-signal-provider")
check("missing-runtime-binding" in EXPLANATIONS,
      "explain template for missing-runtime-binding")

# Test explain with signal context
sig_explain = explain_issue({"type": "missing-signal-provider", "source_service": "svc-a", "signal_name": "VehicleSpeed"})
check("VehicleSpeed" in sig_explain.get("explanation", ""),
      "missing-signal-provider explanation includes signal name")

# Test lifecycle parser now populates signal fields
from src.parser.parsers.lifecycle_config_parser import LifecycleConfigParser
from src.parser.models import ParseResult
if os.path.isdir(os.path.join(SAMPLES, "score-workspace")):
    lr = ParseResult()
    LifecycleConfigParser().parse(os.path.join(SAMPLES, "score-workspace"), lr)
    life_svcs = [s for s in lr.services if s.application_type]
    for s in life_svcs:
        check(s.subscribed_signals == [], f"{s.service_name}: subscribed_signals empty (scaffolding)")
        check(s.published_signals == [], f"{s.service_name}: published_signals empty (scaffolding)")


# ─── LLM CLIENT TESTS ──────────────────────────────────────────────
# Test llm_available returns False when no env vars set
from src.llm.client import llm_available, generate_explanation
from src.llm.prompts import build_prompt, PROMPT_VERSION, SYSTEM_PROMPT

check(not llm_available(), "llm_available: False when no env set")

# Test generate_explanation returns None when LLM unavailable
no_llm = generate_explanation({"type": "missing-service"}, {})
check(no_llm is None, "generate_explanation: None when LLM unavailable")

# Test prompt builder
prompt = build_prompt(
    {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b", "evidence": "test"},
    {"target_service": "svc-b", "known_services": ["svc-a", "svc-c"]}
)
check("missing-service" in prompt, "prompt: contains issue type")
check("svc-a" in prompt, "prompt: contains source service")
check("svc-b" in prompt, "prompt: contains target service")
check("svc-c" in prompt, "prompt: contains known services")
check(PROMPT_VERSION == "1.0", "prompt version: 1.0")
check("explanation" in SYSTEM_PROMPT, "system prompt: contains explanation key")
check("fix" in SYSTEM_PROMPT, "system prompt: contains fix key")
check("snippet" in SYSTEM_PROMPT, "system prompt: contains snippet key")

# Test prompt with port/endpoint/version context
port_prompt = build_prompt(
    {"type": "port-conflict", "source_service": "svc-a", "evidence": "Port 8080 conflict", "port": 8080},
    {"target_service": "svc-b"}
)
check("8080" in port_prompt, "prompt: contains port number")

# Test explain_issue always returns template source when LLM unavailable
from src.explain import explain_issue, EXPLANATIONS
tpl = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})
check(tpl.get("source") == "template", "explain_issue: template source when no LLM")
check("svc-b" in tpl.get("explanation", ""), "explain_issue: explanation contains target")

# Test explain_issue with known_services (no-op without LLM)
tpl2 = explain_issue(
    {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"},
    known_services=["svc-a", "svc-c"]
)
check(tpl2.get("source") == "template", "explain_issue: template with known_services")
check("svc-b" in tpl2.get("explanation", ""), "explain_issue: explanation contains target")

# Test llm_never_decides_block: no explain output contains 'block'
all_explain_keys = ["missing-service", "version-mismatch", "port-conflict", "invalid-endpoint",
                    "missing-signal-provider", "missing-runtime-binding", "parse-drift"]
for k in all_explain_keys:
    t = explain_issue({"type": k, "source_service": "a", "target_service": "b"})
    check("block" not in t.get("fix", "").lower(),
          f"llm_never_decides_block: fix does not contain 'block' ({k})")
    check("override" not in t.get("fix", "").lower(),
          f"llm_never_decides_block: fix does not contain 'override' ({k})")

# Test port-conflict explain with claimants
pc = explain_issue({"type": "port-conflict", "source_service": "svc-a", "target_service": ["svc-b", "svc-c"], "port": 8080})
check(pc.get("source") == "template", "port-conflict: template source")

# Test unknown issue type returns template source
unk = explain_issue({"type": "unknown-type"})
check(unk.get("source") == "template", "unknown: template source")
check("Unknown" in unk.get("title", ""), "unknown: title fallback")


# ─── SUMMARY ───────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"RESULTS: {passed} passed, {failed} failed")
if errors:
    print(f"\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL TESTS PASSED")
sys.exit(0 if failed == 0 else 1)
