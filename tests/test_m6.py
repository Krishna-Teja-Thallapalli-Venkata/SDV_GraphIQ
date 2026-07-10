#!/usr/bin/env python3
"""Rigorous tests for M6 — S-CORE parsers."""
import json
import os
import sys
import tempfile
import shutil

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
    """Run the parser CLI."""
    import subprocess
    result = subprocess.run(
        [sys.executable, "src/parser/run.py", workspace, "--output", out_path],
        capture_output=True, text=True, cwd=ROOT, timeout=30
    )
    return result


def load_json(path):
    with open(path) as f:
        return json.load(f)


def find_service(services, name):
    for s in services:
        if s["service_name"] == name:
            return s
    return None


# ─── TEST 1: Original samples — docker-compose ─────────────────────────
print("\n=== TEST 1: docker-compose.yaml ===")
tmp = os.path.join(tempfile.gettempdir(), "t1_svc.json")
r = run_parser(os.path.join(SAMPLES, "containers"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "parser exits 0")
check(len(svc) >= 2, f"at least 2 services (got {len(svc)})")
ts = find_service(svc, "telemetry-service")
check(ts is not None, "telemetry-service found")
if ts:
    check(55555 in ts["exposed_ports"], "telemetry-service exposes port 55555")
    check("kuksa-databroker" in ts["required_services"],
          "telemetry-service depends on kuksa-databroker")

# ─── TEST 2: Original samples — Bazel BUILD ────────────────────────────
print("\n=== TEST 2: Bazel BUILD ===")
tmp = os.path.join(tempfile.gettempdir(), "t2_svc.json")
r = run_parser(os.path.join(SAMPLES, "service-catalog"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "parser exits 0")
check(len(svc) >= 3, f"at least 3 services (got {len(svc)})")
for name in ["service-a", "service-b", "service-c"]:
    check(find_service(svc, name) is not None, f"{name} found")

# ─── TEST 3: Original samples — systemd ────────────────────────────────
print("\n=== TEST 3: systemd .service ===")
tmp = os.path.join(tempfile.gettempdir(), "t3_svc.json")
r = run_parser(os.path.join(SAMPLES, "systemd"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "parser exits 0")
check(len(svc) >= 1, f"at least 1 service (got {len(svc)})")
check(find_service(svc, "SDV Sensor Service") is not None,
      "SDV Sensor Service found")

# ─── TEST 4: S-CORE clean workspace ────────────────────────────────────
print("\n=== TEST 4: S-CORE clean workspace ===")
tmp = os.path.join(tempfile.gettempdir(), "t4_svc.json")
r = run_parser(os.path.join(SAMPLES, "score-workspace"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "parser exits 0")
check(len(svc) >= 15, f"at least 15 services (got {len(svc)})")
for name in ["score_platform", "score_baselibs", "score_communication",
             "score_logging", "score_lifecycle_health"]:
    check(find_service(svc, name) is not None, f"{name} found")

# Check lifecycle daemons
for name in ["control_daemon", "cpp_supervised_app", "rust_supervised_app",
             "lifecycle_app"]:
    s = find_service(svc, name)
    check(s is not None, f"lifecycle: {name} found")
    if s:
        check(s.get("runtime") == "native", f"{name} runtime=native")
        check("PROCESSIDENTIFIER" in s.get("env_vars", {}),
              f"{name} has PROCESSIDENTIFIER env var")

# Check known_good fields
bl = find_service(svc, "score_baselibs")
check(bl is not None, "score_baselibs found")
if bl:
    check(bl.get("repo_url", "").startswith("https"),
          "score_baselibs has repo_url")
    check(len(bl.get("git_hash", "")) == 40,
          "score_baselibs has 40-char git_hash")
    check("cpp" in bl.get("langs", []), "score_baselibs has langs=[cpp]")

# Check no self-dependency
if bl:
    check("score_baselibs" not in bl.get("required_services", []),
          "score_baselibs no self-dependency")

# Check MODULE.bazel deps
sp = find_service(svc, "score_platform")
check(sp is not None, "score_platform found")
if sp:
    check("score_tooling" in sp.get("required_services", []),
          "score_platform depends on score_tooling")

# ─── TEST 5: S-CORE broken workspace ───────────────────────────────────
print("\n=== TEST 5: S-CORE broken workspace ===")
tmp = os.path.join(tempfile.gettempdir(), "t5_svc.json")
r = run_parser(os.path.join(SAMPLES, "score-broken"), tmp)
svc = load_json(tmp)
check(r.returncode == 0, "parser exits 0")
sp = find_service(svc, "score_workspace_broken")
check(sp is not None, "score_workspace_broken found")
if sp:
    check("score_missing_module" in sp.get("required_services", []),
          "depends on score_missing_module")

# Run analyzer
tmp_iss = os.path.join(tempfile.gettempdir(), "t5_iss.json")
import subprocess
r2 = subprocess.run(
    [sys.executable, "src/analyze.py", tmp, "--output", tmp_iss],
    capture_output=True, text=True, cwd=ROOT, timeout=30
)
issues = load_json(tmp_iss)
check(r2.returncode == 0, "analyzer exits 0")
check(len(issues) >= 4, f"at least 4 issues (got {len(issues)})")
missing = [i for i in issues if i["type"] == "missing-service"]
check(len(missing) >= 4, f"at least 4 missing-service (got {len(missing)})")

# ─── TEST 6: Edge cases ────────────────────────────────────────────────
print("\n=== TEST 6: Edge cases ===")

# 6a: Empty directory
empty_dir = os.path.join(tempfile.gettempdir(), "empty_test")
os.makedirs(empty_dir, exist_ok=True)
tmp = os.path.join(tempfile.gettempdir(), "t6a_svc.json")
r = run_parser(empty_dir, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "empty dir: parser exits 0")
check(len(svc) == 0, f"empty dir: 0 services (got {len(svc)})")

# 6b: No matching files
no_match_dir = os.path.join(tempfile.gettempdir(), "nomatch_test")
os.makedirs(no_match_dir, exist_ok=True)
with open(os.path.join(no_match_dir, "random.txt"), "w") as f:
    f.write("hello world")
tmp = os.path.join(tempfile.gettempdir(), "t6b_svc.json")
r = run_parser(no_match_dir, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "no-match dir: parser exits 0")
check(len(svc) == 0, f"no-match dir: 0 services (got {len(svc)})")

# 6c: known_good.json with null metadata
kg_dir = os.path.join(tempfile.gettempdir(), "kg_null_test")
os.makedirs(kg_dir, exist_ok=True)
with open(os.path.join(kg_dir, "known_good.json"), "w") as f:
    json.dump({
        "modules": {
            "test": {
                "score_mod": {
                    "repo": "https://example.com/repo.git",
                    "hash": "abc123def456abc123def456abc123def456abc1",
                    "metadata": None
                }
            }
        }
    }, f)
tmp = os.path.join(tempfile.gettempdir(), "t6c_svc.json")
r = run_parser(kg_dir, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "null metadata: parser exits 0")
sm = find_service(svc, "score_mod")
check(sm is not None, "null metadata: score_mod found")
if sm:
    check(sm.get("repo_url", "") == "https://example.com/repo.git",
          "null metadata: repo_url preserved")
    check(sm.get("git_hash", "") == "abc123def456abc123def456abc123def456abc1",
          "null metadata: git_hash preserved")

# 6d: MODULE.bazel with no bazel_dep entries
mb_dir = os.path.join(tempfile.gettempdir(), "module_empty_test")
os.makedirs(mb_dir, exist_ok=True)
with open(os.path.join(mb_dir, "MODULE.bazel"), "w") as f:
    f.write('module(name = "empty_module")\n')
tmp = os.path.join(tempfile.gettempdir(), "t6d_svc.json")
r = run_parser(mb_dir, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "empty MODULE.bazel: parser exits 0")
em = find_service(svc, "empty_module")
check(em is not None, "empty MODULE.bazel: empty_module found")
if em:
    check(len(em.get("required_services", [])) == 0,
          "empty MODULE.bazel: no required_services")

# 6e: Lifecycle config with no env_vars or app_profile
lf_dir = os.path.join(tempfile.gettempdir(), "lifecycle_min_test")
os.makedirs(lf_dir, exist_ok=True)
os.makedirs(os.path.join(lf_dir, "lifecycle"), exist_ok=True)
with open(os.path.join(lf_dir, "lifecycle", "launch_manager_config.json"), "w") as f:
    json.dump({
        "schema_version": 1,
        "defaults": {"deployment_config": {"bin_dir": "/tmp/bin"}},
        "components": {
            "minimal_app": {
                "component_properties": {"binary_name": "minimal"}
            }
        },
        "run_targets": {}
    }, f)
tmp = os.path.join(tempfile.gettempdir(), "t6e_svc.json")
r = run_parser(lf_dir, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "minimal lifecycle: parser exits 0")
ma = find_service(svc, "minimal_app")
check(ma is not None, "minimal lifecycle: minimal_app found")
if ma:
    check(ma.get("runtime") == "native", "minimal lifecycle: runtime=native")
    check(ma.get("env_vars") == {}, "minimal lifecycle: empty env_vars")
    check(ma.get("process_arguments") == [],
          "minimal lifecycle: empty process_arguments")
    check(ma.get("application_type") in (None, ""),
          "minimal lifecycle: no application_type")

# 6f: Malformed JSON in known_good.json
malformed_dir = os.path.join(tempfile.gettempdir(), "malformed_test")
os.makedirs(malformed_dir, exist_ok=True)
with open(os.path.join(malformed_dir, "known_good.json"), "w") as f:
    f.write("{invalid json here}")
tmp = os.path.join(tempfile.gettempdir(), "t6f_svc.json")
r = run_parser(malformed_dir, tmp)
check(r.returncode == 0, "malformed JSON: parser exits 0 gracefully")

# ─── TEST 7: Full pipeline (original isolated) ─────────────────────────
print("\n=== TEST 7: Full pipeline original samples ===")
orig_dirs = [
    os.path.join(SAMPLES, "containers"),
    os.path.join(SAMPLES, "service-catalog"),
    os.path.join(SAMPLES, "systemd"),
    SAMPLES,  # includes docker-compose.yaml at root
]
# Parse each subdirectory individually, then combine
all_services = []
for d in orig_dirs:
    tmp = os.path.join(tempfile.gettempdir(), f"orig_{os.path.basename(d)}.json")
    run_parser(d, tmp)
    all_services.extend(load_json(tmp))

# Filter to only original services (exclude S-CORE services from score-* dirs)
original_names = {
    "service-a", "service-b", "service-c", "telemetry-service",
    "kuksa-databroker", "seat-adjuster", "SDV Sensor Service",
}
original_services = [s for s in all_services if s["service_name"] in original_names]

# Deduplicate by service_name (keep first occurrence for correct version merging)
deduped = {}
for s in original_services:
    name = s["service_name"]
    if name not in deduped:
        deduped[name] = s
    else:
        existing = deduped[name]
        for key in ("required_version", "provided_version", "endpoint"):
            if s.get(key) and not existing.get(key):
                existing[key] = s[key]
        existing["required_services"] = list(set(
            existing.get("required_services", []) + s.get("required_services", [])
        ))
        existing["exposed_ports"] = list(set(
            existing.get("exposed_ports", []) + s.get("exposed_ports", [])
        ))

combined_path = os.path.join(tempfile.gettempdir(), "orig_combined.json")
with open(combined_path, "w") as f:
    json.dump(list(deduped.values()), f)

r = subprocess.run(
    [sys.executable, "src/analyze.py", combined_path, "--output",
     os.path.join(tempfile.gettempdir(), "orig_issues.json")],
    capture_output=True, text=True, cwd=ROOT, timeout=30
)
issues = load_json(os.path.join(tempfile.gettempdir(), "orig_issues.json"))
check(r.returncode == 0, "full pipeline: analyzer exits 0")
check(len(issues) >= 10, f"full pipeline: at least 10 issues (got {len(issues)})")

# Verify all 4 issue types present
issue_types = set(i["type"] for i in issues)
for it in ["missing-service", "port-conflict", "version-mismatch", "invalid-endpoint"]:
    check(it in issue_types, f"full pipeline: {it} detected")

# ─── SUMMARY ───────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"RESULTS: {passed} passed, {failed} failed")
if errors:
    print(f"\nFAILURES:")
    for e in errors:
        print(f"  - {e}")
else:
    print("ALL TESTS PASSED")

# ─── TEST 8: Mixed workspace (original + S-CORE) ──────────────────────
print("\n=== TEST 8: Mixed workspace (original + S-CORE) ===")
tmp = os.path.join(tempfile.gettempdir(), "t8_svc.json")
r = run_parser(SAMPLES, tmp)
svc = load_json(tmp)
check(r.returncode == 0, "mixed: parser exits 0")
check(len(svc) >= 25, f"mixed: at least 25 services (got {len(svc)})")

# Run full analyze + gate on mixed workspace
tmp_iss = os.path.join(tempfile.gettempdir(), "t8_iss.json")
r2 = subprocess.run(
    [sys.executable, "src/analyze.py", tmp, "--output", tmp_iss],
    capture_output=True, text=True, cwd=ROOT, timeout=30
)
issues = load_json(tmp_iss)
check(r2.returncode == 0, "mixed: analyzer exits 0")
check(len(issues) >= 10, f"mixed: at least 10 issues (got {len(issues)})")

# Run gate
r3 = subprocess.run(
    [sys.executable, "src/gate.py", tmp_iss, "--block-tiers", "T1,T3"],
    capture_output=True, text=True, cwd=ROOT, timeout=30
)
check(r3.returncode != 0, "mixed: gate blocks (exit non-zero)")

# Verify the original 4 issue types are still present
orig_types = {"missing-service", "port-conflict", "version-mismatch", "invalid-endpoint"}
found_types = set(i["type"] for i in issues)
check(orig_types.issubset(found_types),
      f"mixed: all 4 original issue types preserved (got {found_types - orig_types} extra)")


sys.exit(0 if failed == 0 else 1)
