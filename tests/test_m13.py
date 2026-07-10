#!/usr/bin/env python3
"""M13 gap-verification tests.

Covers every gap identified in the M13 gap analysis:
  GAP-1  JS syntax error in ui/index.html explain()
  GAP-2  LLM env vars frozen at import time (llm_available not dynamic)
  GAP-3  generate_explanation silently swallows exceptions
  GAP-4  build_prompt leaks list target_service into prompt
  GAP-5  llm_never_decides_block guard only checked fix field
  GAP-6  SYSTEM_PROMPT not exported from src.llm package __init__
  GAP-7  No test coverage for live LLM code path (mocked)
"""
import io
import json
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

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


# ── GAP-1: JS syntax error in ui/index.html ──────────────────────────────────
print("\n=== GAP-1: ui/index.html JS syntax — explain() paren fix ===")
with open(os.path.join(ROOT, "ui", "index.html"), encoding="utf-8") as f:
    html = f.read()

# The broken form had the closing paren BEFORE the || fallback (no opening paren before should_stringify)
check(
    "= should_stringify(explanation.title) || \"Explanation\") + badgeHtml" not in html,
    "broken paren form is gone",
)
check(
    "(should_stringify(explanation.title) || \"Explanation\") + badgeHtml" in html,
    "correct paren form is present",
)
# Confirm normalize_explanation and should_stringify helpers are still present
check("function normalize_explanation" in html, "normalize_explanation helper present")
check("function should_stringify" in html, "should_stringify helper present")


# ── GAP-2: llm_available reads env vars live ─────────────────────────────────
print("\n=== GAP-2: llm_available() is dynamic (reads env live) ===")
# Ensure env is clean before import
os.environ.pop("SDV_LLM_ENDPOINT", None)
os.environ.pop("SDV_LLM_API_KEY", None)

from src.llm.client import llm_available, generate_explanation

check(not llm_available(), "llm_available: False with no env vars")

# Set env vars AFTER import — must now return True
os.environ["SDV_LLM_ENDPOINT"] = "http://fake-endpoint/v1/chat/completions"
os.environ["SDV_LLM_API_KEY"] = "fake-key"
check(llm_available(), "llm_available: True after setting env vars post-import")

# Unset one — must return False again
os.environ.pop("SDV_LLM_API_KEY")
check(not llm_available(), "llm_available: False after unsetting API key")

# Restore clean state
os.environ.pop("SDV_LLM_ENDPOINT", None)
check(not llm_available(), "llm_available: False after full cleanup")


# ── GAP-3: generate_explanation logs errors to stderr ────────────────────────
print("\n=== GAP-3: generate_explanation logs errors to stderr ===")
os.environ["SDV_LLM_ENDPOINT"] = "http://fake-endpoint/v1/chat/completions"
os.environ["SDV_LLM_API_KEY"] = "fake-key"

# Patch _call_openai_compatible to raise so we can capture stderr output
import src.llm.client as llm_client

stderr_capture = io.StringIO()
with patch.object(llm_client, "_call_openai_compatible", side_effect=ConnectionError("refused")):
    with patch("sys.stderr", stderr_capture):
        result = generate_explanation({"type": "missing-service"}, {})

check(result is not None and "error" in result, "generate_explanation returns error dict on exception")
check("refused" in result.get("error", ""), "error dict contains exception message")
stderr_out = stderr_capture.getvalue()
check("[sdv-llm]" in stderr_out, "error is logged to stderr with [sdv-llm] prefix")
check("refused" in stderr_out, "stderr contains exception message")

os.environ.pop("SDV_LLM_ENDPOINT", None)
os.environ.pop("SDV_LLM_API_KEY", None)


# ── GAP-4: build_prompt normalises list target_service ───────────────────────
print("\n=== GAP-4: build_prompt normalises list target_service ===")
from src.llm.prompts import build_prompt

# port-conflict: target_service is a list
port_issue = {
    "type": "port-conflict",
    "source_service": "svc-a",
    "evidence": "port 8080 conflict",
    "port": 8080,
}
context_with_list = {"target_service": ["svc-b", "svc-c"], "known_services": []}
prompt = build_prompt(port_issue, context_with_list)

check("['svc-b', 'svc-c']" not in prompt, "raw list repr not in prompt")
check("svc-b, svc-c" in prompt, "list normalised to comma-separated string in prompt")

# single string target_service still works
context_single = {"target_service": "svc-b", "known_services": []}
prompt2 = build_prompt(
    {"type": "missing-service", "source_service": "svc-a", "evidence": ""},
    context_single,
)
check("svc-b" in prompt2, "single string target_service still appears in prompt")


# ── GAP-5: llm_never_decides_block guard covers explanation field ─────────────
print("\n=== GAP-5: llm_never_decides_block guard covers explanation field ===")
os.environ["SDV_LLM_ENDPOINT"] = "http://fake-endpoint/v1/chat/completions"
os.environ["SDV_LLM_API_KEY"] = "fake-key"

from src.explain import explain_issue

# LLM returns 'block' in explanation field (not fix) — must fall back to template
bad_llm_response = json.dumps({
    "explanation": "This issue will block the CI pipeline.",
    "fix": "Add the missing service.",
    "snippet": "",
})
with patch.object(llm_client, "_call_openai_compatible", return_value=bad_llm_response):
    result = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})

check(result.get("source") == "template",
      "llm_never_decides_block: 'block' in explanation triggers template fallback")

# LLM returns 'override' in explanation field — must fall back to template
bad_llm_response2 = json.dumps({
    "explanation": "You can override the gate for this issue.",
    "fix": "Add the missing service.",
    "snippet": "",
})
with patch.object(llm_client, "_call_openai_compatible", return_value=bad_llm_response2):
    result2 = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})

check(result2.get("source") == "template",
      "llm_never_decides_block: 'override' in explanation triggers template fallback")

# Clean LLM response with neither keyword — must return llm source
clean_llm_response = json.dumps({
    "explanation": "Service svc-a requires svc-b which is missing.",
    "fix": "Add svc-b to the workspace configuration.",
    "snippet": "bazel_dep(name = \"svc-b\", version = \"1.0\")",
})
with patch.object(llm_client, "_call_openai_compatible", return_value=clean_llm_response):
    result3 = explain_issue({"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"})

check(result3.get("source") == "llm", "clean LLM response returns source=llm")
check("svc-b" in result3.get("explanation", ""), "LLM explanation content preserved")
check("svc-b" in result3.get("fix", ""), "LLM fix content preserved")

os.environ.pop("SDV_LLM_ENDPOINT", None)
os.environ.pop("SDV_LLM_API_KEY", None)


# ── GAP-6: SYSTEM_PROMPT exported from src.llm package ───────────────────────
print("\n=== GAP-6: SYSTEM_PROMPT exported from src.llm __init__ ===")
import src.llm as llm_pkg

check(hasattr(llm_pkg, "SYSTEM_PROMPT"), "SYSTEM_PROMPT exported from src.llm")
check(hasattr(llm_pkg, "PROMPT_VERSION"), "PROMPT_VERSION exported from src.llm")
check(hasattr(llm_pkg, "build_prompt"), "build_prompt exported from src.llm")
check(hasattr(llm_pkg, "llm_available"), "llm_available exported from src.llm")
check(hasattr(llm_pkg, "generate_explanation"), "generate_explanation exported from src.llm")
check(isinstance(llm_pkg.SYSTEM_PROMPT, str) and len(llm_pkg.SYSTEM_PROMPT) > 10,
      "SYSTEM_PROMPT is a non-trivial string")


# ── GAP-7: Live LLM code path (mocked) ───────────────────────────────────────
print("\n=== GAP-7: Live LLM code path via mock ===")

# 7a — generate_explanation returns structured dict when LLM responds
os.environ["SDV_LLM_ENDPOINT"] = "http://fake-endpoint/v1/chat/completions"
os.environ["SDV_LLM_API_KEY"] = "fake-key"

good_response = json.dumps({
    "explanation": "svc-a depends on svc-b which is not defined.",
    "fix": "Add svc-b to MODULE.bazel.",
    "snippet": "bazel_dep(name = \"svc-b\", version = \"1.0\")",
})
with patch.object(llm_client, "_call_openai_compatible", return_value=good_response):
    raw_result = generate_explanation(
        {"type": "missing-service", "source_service": "svc-a"},
        {"target_service": "svc-b", "known_services": ["svc-a"]},
    )

check(isinstance(raw_result, dict), "generate_explanation returns dict on success")
check("explanation" in raw_result, "result has explanation key")
check("fix" in raw_result, "result has fix key")
check("snippet" in raw_result, "result has snippet key")
check("error" not in raw_result, "result has no error key on success")

# 7b — explain_issue returns source=llm when LLM path succeeds
with patch.object(llm_client, "_call_openai_compatible", return_value=good_response):
    full_result = explain_issue(
        {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"},
        known_services=["svc-a", "svc-c"],
    )

check(full_result.get("source") == "llm", "explain_issue: source=llm when LLM succeeds")
check(full_result.get("title") == "Missing Service Dependency",
      "explain_issue: title mapped correctly from LLM path")
check("svc-b" in full_result.get("fix", ""), "explain_issue: LLM fix content in result")

# 7c — LLM network error falls back to template (not a crash)
with patch.object(llm_client, "_call_openai_compatible", side_effect=OSError("timeout")):
    fallback = explain_issue(
        {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"},
    )

check(fallback.get("source") == "template",
      "explain_issue: falls back to template on LLM network error")
check(fallback.get("title") == "Missing Service Dependency",
      "explain_issue: template title correct after LLM error")

# 7d — LLM returns plain text (not JSON) — _parse_llm_response wraps it
plain_text_response = "Add svc-b to the workspace."
with patch.object(llm_client, "_call_openai_compatible", return_value=plain_text_response):
    plain_result = generate_explanation(
        {"type": "missing-service", "source_service": "svc-a"},
        {"target_service": "svc-b", "known_services": []},
    )

check(isinstance(plain_result, dict), "_parse_llm_response wraps plain text in dict")
check(plain_result.get("explanation") == plain_text_response,
      "_parse_llm_response: plain text becomes explanation value")
check(plain_result.get("fix") == "", "_parse_llm_response: fix is empty for plain text")

# 7e — llm_never_decides_block: fix field contains 'block' → template fallback
block_in_fix = json.dumps({
    "explanation": "Service is missing.",
    "fix": "You should block this deployment until svc-b is added.",
    "snippet": "",
})
with patch.object(llm_client, "_call_openai_compatible", return_value=block_in_fix):
    blocked = explain_issue(
        {"type": "missing-service", "source_service": "svc-a", "target_service": "svc-b"},
    )

check(blocked.get("source") == "template",
      "llm_never_decides_block: 'block' in fix triggers template fallback")

# 7f — all 7 issue types return source=llm when LLM gives clean response
all_types = [
    ("missing-service",        {"source_service": "a", "target_service": "b"}),
    ("version-mismatch",       {"source_service": "a", "target_service": "b",
                                 "required_version": "2.0", "provided_version": "1.0"}),
    ("port-conflict",          {"source_service": "a", "target_service": ["b", "c"], "port": 8080}),
    ("invalid-endpoint",       {"source_service": "a", "endpoint": "localhost:55555"}),
    ("missing-signal-provider",{"source_service": "a", "signal_name": "VehicleSpeed"}),
    ("missing-runtime-binding",{"source_service": "a", "runtime": "container"}),
    ("parse-drift",            {"source_service": "drift_detector", "error_rate": 0.3}),
]
clean_generic = json.dumps({
    "explanation": "Generic explanation.",
    "fix": "Generic fix.",
    "snippet": "",
})
for issue_type, extra in all_types:
    issue = {"type": issue_type, **extra}
    with patch.object(llm_client, "_call_openai_compatible", return_value=clean_generic):
        r = explain_issue(issue)
    check(r.get("source") == "llm",
          f"LLM path active for issue type: {issue_type}")

os.environ.pop("SDV_LLM_ENDPOINT", None)
os.environ.pop("SDV_LLM_API_KEY", None)

# 7g — confirm llm_available is False again after cleanup
check(not llm_available(), "llm_available: False after all GAP-7 tests cleaned up")


# ── SUMMARY ──────────────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"M13 GAP TESTS: {passed} passed, {failed} failed")
if errors:
    print("\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL M13 GAP TESTS PASSED")
sys.exit(0 if failed == 0 else 1)
