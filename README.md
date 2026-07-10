# SDV-GraphIQ

**SDV middleware config validation tool** — parses SDV workspace configs, detects service dependency issues (missing bindings, port conflicts, version mismatches, invalid endpoints, signal/runtime problems, speculative deps, unverified endpoints, deprecated APIs), assigns severity via rule engine, provides template-based fix suggestions, and closes the feedback loop with engineer-confirmed issue data. Features a zero-dependency web UI with force-directed graph, node detail panel, and taxonomy legend.

Built for the **LTTS Hackathon 2026**. Zero external dependencies (stdlib only, `pyyaml` optional for docker-compose).

## Features

| Feature | Description |
|---|---|
| **Multi-format parser** | 10 parsers: Bazel BUILD/BUILD.bazel, MODULE.bazel, .bazelrc, docker-compose.yaml, systemd .service, known_good.json, lifecycle launch_manager.json, mw_com_config.json, Kanto JSON, Kuksa YAML |
| **Rule engine** | 9 issue types: missing-service, port-conflict, version-mismatch, invalid-endpoint, missing-signal-provider, missing-runtime-binding, speculative-dependency, unverified-endpoint, deprecated-api |
| **Confidence scoring** | Multi-signal provenance with capped 0.95 confidence; `unverified_heuristic` (0.01) for low-confidence heuristic detections |
| **Policy tiers** | T1–T5 with severity/confidence thresholds; T1/T3 block CI |
| **CI Gate** | CLI exits 1 on blocking tiers; `--override` flag for bypass; drift detector for parse-failure spikes |
| **REST API** | Zero-dependency HTTP server (7 endpoints) |
| **Web UI** | Force-directed graph + issue panel + confirm/reject + explain modal + node detail panel + legend |
| **Feedback loop** | SQLite-backed feedback store with full issue metadata; PR comments via GitHub Action |
| **LLM explain** | Real LLM-backed fix suggestions via `POST /api/explain-issue` with template fallback; `llm_never_decides_block` invariant enforced across all output fields |
| **JSON-schema validation** | Structural validation of lifecycle configs and known_good.json |
| **Knowledge graph** | Taxonomy by config type (container, build_target, systemd, bazel_module, registry, lifecycle) |

## Architecture

```
samples/  ──►  parser (10 formats)  ──►  deduplicator  ──►  rule engine  ──►  policy tier  ──►  CI gate
                          │                  │                    │              │                │
                          │                  │              drift detector      │           exit 0/1
                          │                  │                    │              │
                          └── service graph ──►  HTTP API  ──►  Web UI  ◄── explain-issue
                                                                    │
                                                    ┌───────────────┴───────────────┐
                                                    │   Remediation Pipeline        │
                                                    │   (Human-in-the-Loop)         │
                                                    │                               │
                                                    │  AI Explains Issue            │
                                                    │         │                     │
                                                    │  Suggested Fix                │
                                                    │         │                     │
                                                    │  ⚠ Engineer Approves ◄──────── HUMAN GATE
                                                    │         │                     │
                                                    │  Remediation Plan             │
                                                    │  Patch / Config Update        │
                                                    │  Feature Branch Created       │
                                                    │  CI Pipeline Executed         │
                                                    │  Repository Re-Scan           │
                                                    │  Pull Request Generated       │
                                                    │         │                     │
                                                    │  ⚠ Engineer Merges PR ◄─────── HUMAN GATE
                                                    │         │                     │
                                                    │       Merged                  │
                                                    └───────────────────────────────┘
                                                    AI never deploys to production.
```

- **Parser**: 10 format-specific parsers, discovers configs by naming convention, extracts services + dependencies + ports + signals + runtime + speculative_deps + unverified_endpoint + deprecated_apis
- **Deduplicator**: Merges services with same name (field-level merge for multi-source dedup, preserves all extended fields)
- **Rule Engine**: 9 detection rules, multi-signal confidence, HIGH/MEDIUM/LOW severity, drift detection
- **Policy Tier**: T1 (HIGH block), T2 (HIGH review), T3 (MEDIUM block), T4 (MEDIUM review), T5 (LOW info)
- **CI Gate**: Blocks on T1/T3 by default; `--override` bypass; `--block-tiers` customisation; **no `continue-on-error`** in CI workflow
- **API**: Stdlib `http.server`, no Flask/FastAPI needed; 7 endpoints
- **Explain**: Real LLM-backed fix suggestions via `POST /api/explain-issue`; template fallback when LLM unavailable; `llm_never_decides_block` invariant covers both `fix` and `explanation` fields; configure via `SDV_LLM_ENDPOINT` + `SDV_LLM_API_KEY` env vars
- **Feedback**: SQLite `feedback.db`, confirm/reject per issue with full metadata capture

## Requirements

- **Python 3.8+** (3.8.3 tested on Windows, 3.10+ on Linux/macOS)
- **pyyaml** (optional — required only for docker-compose YAML parsing; `pip install pyyaml>=6.0` if needed)
- Stdlib only for all other features
- `curl` (optional — for API testing; use `curl.exe` on PowerShell with `-d @file.json` for POST bodies)

### LLM explain (optional)

Set these env vars to enable real LLM-backed explanations (any OpenAI-compatible endpoint):

```bash
export SDV_LLM_ENDPOINT="https://api.openai.com/v1/chat/completions"
export SDV_LLM_API_KEY="sk-..."
export SDV_LLM_MODEL="gpt-4o-mini"   # default
export SDV_LLM_TIMEOUT="15"          # seconds, default
```

When unset, `POST /api/explain-issue` returns deterministic template-based suggestions. The `llm_never_decides_block` invariant is enforced regardless — LLM output never influences CI gate decisions.

## Installation

### Windows

```powershell
# 1. Verify Python
python --version

# 2. Clone the repository
git clone https://github.com/LTTS-Hackathon2026/GOH0222.HYD004-project.git
cd GOH0222.HYD004-project

# 3. Run the parser (uses %TEMP% for output)
python src/parser/run.py samples\ --output "%TEMP%\sdv-services.json"

# 4. Run the analyzer
python src\analyze.py "%TEMP%\sdv-services.json" --output "%TEMP%\sdv-issues.json"

# 5. Run the CI gate
python src\gate.py "%TEMP%\sdv-issues.json" --block-tiers T1,T3

# 6. Start the web UI
python src\api\server.py 8000
```

> **Note**: When using `curl.exe` in PowerShell, pass JSON bodies via file (`-d @file.json`) instead of inline strings to avoid quoting issues.

### macOS / Linux

```bash
# 1. Verify Python
python3 --version

# 2. Clone the repository
git clone https://github.com/LTTS-Hackathon2026/GOH0222.HYD004-project.git
cd GOH0222.HYD004-project

# 3. Run the parser
python3 src/parser/run.py samples/ --output /tmp/sdv-services.json

# 4. Run the analyzer
python3 src/analyze.py /tmp/sdv-services.json --output /tmp/sdv-issues.json

# 5. Run the CI gate
python3 src/gate.py /tmp/sdv-issues.json --block-tiers T1,T3

# 6. Start the web UI
python3 src/api/server.py 8000
```

## Usage

### CLI Pipeline

```bash
# Parse all configs in a workspace
python src/parser/run.py /path/to/workspace --output /tmp/services.json

# Detect issues
python src/analyze.py /tmp/services.json --output /tmp/issues.json

# CI gate (exits 1 if blocking issues found)
python src/gate.py /tmp/issues.json --block-tiers T1,T3

# Override block (exits 0 regardless)
python src/gate.py /tmp/issues.json --block-tiers T1,T3 --override

# Custom tiers (only T1 blocks)
python src/gate.py /tmp/issues.json --block-tiers T1
```

### REST API

Start the server:

```bash
python src/api/server.py 8000
```

| Endpoint | Method | Description |
|---|---|---|
| `/api/issues` | GET | Full pipeline: parse → analyze → tier → return issues (with `id`, `tier`, `blocks_ci`) |
| `/api/graph` | GET | Dependency graph (nodes with taxonomy, edges with types) |
| `/api/services` | GET | Full service list with all metadata (version, ports, deps, config_type, runtime, signals) |
| `/api/feedback` | GET | All feedback records |
| `/api/feedback` | POST | Submit confirm/reject (`{"issue_id":"...","confirmed":true,...}`) |
| `/api/explain-issue` | POST | LLM-backed or template fix suggestion (`{"issue":{...}}`); response includes `source: "llm"` or `source: "template"` |
| `/api/override` | POST | Log a CI gate override |
| `/api/gate` | GET | Gate status (total, blocks, full issue list) |
| `/api/remediations` | GET | All remediation records |
| `/api/remediation/<id>` | GET | Single remediation record by ID |
| `/api/remediation/start` | POST | Start remediation pipeline for an issue (`{"issue":{...}}`); returns record at `awaiting_approval` |
| `/api/remediation/<id>/approve` | POST | **Human gate** — engineer approves fix; runs plan, patch, branch, CI, scan, PR generation; advances to `awaiting_merge` |
| `/api/remediation/<id>/merge` | POST | **Human gate** — engineer merges PR; advances to `merged`. AI never deploys to production. |
| `/` | GET | Web UI |

Examples:

```bash
# Get issues (with id, tier, blocks_ci)
curl -s http://localhost:8000/api/issues

# Get graph (with config_type taxonomy)
curl -s http://localhost:8000/api/graph

# Get full service list
curl -s http://localhost:8000/api/services

# Submit feedback
curl -s -X POST http://localhost:8000/api/feedback \
  -H "Content-Type: application/json" \
  -d '{"issue_id":"missing-service|service-a","confirmed":true,"issue_type":"missing-service","source_service":"service-a"}'

# Get fix suggestion
curl -s -X POST http://localhost:8000/api/explain-issue \
  -H "Content-Type: application/json" \
  -d '{"issue":{"type":"missing-service","source_service":"service-b","target_service":"seat_adjuster_client"}}'

# Override gate
curl -s -X POST http://localhost:8000/api/override

# Check gate status
curl -s http://localhost:8000/api/gate
```

### Web UI

Open `http://localhost:8000` in a browser:

- **Left panel**: Issue list with tier badges, severity, evidence, confirm/reject/explain/remediate buttons
- **Explain modal**: Click "Explain" on any issue to see a fix suggestion — badge shows "AI" (LLM-backed) or "Template" (offline fallback)
- **Remediate button**: Click "Remediate" on any issue to open the full remediation pipeline
- **Node detail panel**: Click a graph node (or its issue) to see full service details (type, runtime, version, ports, deps, source files)
- **Legend**: Color-coded taxonomy by config type (container, build_target, systemd, bazel_module, registry, lifecycle)
- **Right panel**: Force-directed service dependency graph with color-coded tier nodes
- **Filter bar**: Filter issues by tier (T1–T5)
- **Gate status**: CI blocked/passed with override button
- **Feedback buttons**: Confirm (green), Reject (red), Explain (blue), Remediate (purple) per issue

### Remediation Pipeline

The remediation pipeline is a human-in-the-loop AI-assisted workflow. AI prepares all artifacts; humans control both gates.

```
AI Explains Issue
        │
  Suggested Fix
        │
⚠ Engineer Approves  ←── HUMAN GATE (nothing runs until confirmed)
        │
  Remediation Plan Generated
        │
  Patch / Config Update
        │
  Feature Branch Created  (e.g. feature/remediation-abc123)
        │
  CI Pipeline Executed
  ├─ Checkout Repository
  ├─ Install Dependencies
  ├─ Run Build
  ├─ Execute Unit Tests
  ├─ Run Security Scan
  ├─ Run Rule Engine Validation
  └─ Generate Reports → CI Pass / CI Fail
        │
  Repository Re-Scan  (vulnerabilities resolved / remaining / new)
        │
  Pull Request Generated
        │
⚠ Engineer Reviews & Merges PR  ←── HUMAN GATE (final merge decision)
        │
      Merged
```

**Key invariants:**
- AI explains and proposes — engineer explicitly approves before anything runs
- AI generates patch, branch, CI results, PR — engineer decides to merge
- AI never deploys directly to production
- Both human gates require explicit user action in the UI or API

**Remediation API flow:**

```bash
# 1. Start remediation for an issue
curl -s -X POST http://localhost:8000/api/remediation/start \
  -H "Content-Type: application/json" \
  -d '{"issue":{"id":"invalid-endpoint|telemetry-service|abc","type":"invalid-endpoint","source_service":"telemetry-service","target_service":"localhost","tier":"T3"}}'
# Returns: {"status":"ok","remediation":{"id":"rem-...","stage":"awaiting_approval",...}}

# 2. Engineer approves (HUMAN GATE) — triggers plan, patch, CI, scan, PR
curl -s -X POST http://localhost:8000/api/remediation/rem-<id>/approve
# Returns: {"status":"ok","remediation":{"stage":"awaiting_merge","plan":{...},"patch":{...},"ci_steps":{...},"pr":{...}}}

# 3. Engineer merges PR (HUMAN GATE)
curl -s -X POST http://localhost:8000/api/remediation/rem-<id>/merge
# Returns: {"status":"ok","remediation":{"stage":"merged"}}

# List all remediations
curl -s http://localhost:8000/api/remediations

# Get single remediation
curl -s http://localhost:8000/api/remediation/rem-<id>
```

**Remediation stages:**

| Stage | Description | Who acts |
|---|---|---|
| `awaiting_approval` | AI has explained the issue and proposed a fix | **Engineer** clicks Confirm Fix |
| `awaiting_merge` | Plan, patch, branch, CI, scan, PR all generated | **Engineer** reviews and merges PR |
| `merged` | Remediation complete | — |
| `ci_failed` | CI pipeline failed — manual intervention needed | Engineer |

**Remediation response fields:**

| Field | Description |
|---|---|
| `plan` | `summary`, `affected_files`, `estimated_impact`, `confidence`, `implementation_strategy` |
| `patch` | `file`, `diff` (git diff preview), `description` |
| `branch` | Feature branch name (e.g. `feature/remediation-abc123`) |
| `ci_steps` | `steps[]` (name, status, duration_ms), `passed`, `total_ms` |
| `scan_result` | `vulnerabilities_resolved`, `remaining_findings`, `new_findings`, `scan_passed`, `summary` |
| `pr` | `title`, `branch`, `base`, `summary`, `changed_files`, `validation`, `ai_note`, `status` |

### CI Integration (GitHub Actions)

The `.github/workflows/sdv-analyze.yml` workflow:

1. Triggers on PRs to `main` touching `samples/` or `src/`
2. Runs parse → analyze → gate pipeline
3. Comments the analysis result on the PR
4. Fails the check if T1/T3 issues are detected

## Sample Workspace

The `samples/` directory contains a mixed SDV workspace (original demo + real S-CORE configs):

```
samples/
├── containers/
│   ├── kanto-telemetry.json          # Kanto container manifest (telemetry-service, port 55555)
│   └── kuksa-databroker.yaml         # Kuksa databroker config (version 1.5.0, ports 55555/55556)
├── service-catalog/
│   ├── BUILD.bazel                   # Bazel BUILD (service-a, -b, -c with missing external deps)
│   └── mw_com_config.json            # MW COM config (diag-collector, ota-manager, shadow-service)
├── systemd/
│   └── sensor.service                # Systemd unit (SDV Sensor Service, localhost:55555 endpoint)
├── docker-compose.yaml               # telemetry-service (localhost:55555 invalid endpoint, port conflict, version mismatch) + kuksa-databroker + seat-adjuster
├── score-workspace/                  # Real S-CORE workspace
│   ├── MODULE.bazel                  # Bzlmod module definitions
│   ├── known_good.json               # Version-pinned dependency registry
│   └── lifecycle/
│       └── launch_manager_config.json # SDV lifecycle manager config
└── score-broken/                     # Intentionally broken S-CORE workspace
    ├── MODULE.bazel                  # References missing module (score_missing_module)
    └── lifecycle/
        └── launch_manager_config.json
```

**Parsed services:** 28 total (after deduplication) across all samples

**Detected issues:** 19 across all 5 policy tiers:

| Tier | Count | Issue Types |
|---|---|---|
| T1 (HIGH block) | 14 | 12× missing-service (BUILD deps + score_missing_module + score_platform externals), 2× port-conflict (telemetry-service & kuksa-databroker both claim port 55555) |
| T2 (HIGH review) | 1 | speculative-dependency: ota-manager → update-broker (naming heuristic, conf=0.01) |
| T3 (MEDIUM block) | 2 | version-mismatch: telemetry-service requires kuksa-databroker>=2.0 but has 1.5.0; invalid-endpoint: telemetry-service uses localhost:55555 instead of service name |
| T4 (MEDIUM review) | 1 | unverified-endpoint: shadow-service has hardcoded IP http://10.0.0.5:7070 (conf=0.01) |
| T5 (LOW info) | 1 | deprecated-api: diag-collector references v1/diagnostics |

All S-CORE workspace services (score_baselibs, control_daemon, etc.) parse clean — zero false positives.

## Demo Commands

```bash
# === CLI Pipeline Demo ===
python src/parser/run.py samples/ --output /tmp/services.json
python src/analyze.py /tmp/services.json --output /tmp/issues.json
python src/gate.py /tmp/issues.json --block-tiers T1,T3

# === Web UI Demo ===
python src/api/server.py 8000
# Open http://localhost:8000

# === Feedback Loop Demo ===
curl -s -X POST http://localhost:8000/api/feedback \
  -H "Content-Type: application/json" \
  -d '{"issue_id":"missing-service|service-b|<hash>","confirmed":true}'
curl -s http://localhost:8000/api/feedback | python -m json.tool

# === Override Demo ===
curl -s -X POST http://localhost:8000/api/override
curl -s http://localhost:8000/api/gate | python -m json.tool
```

## Policy Tiers

| Tier | Severity | Blocks CI | Min Confidence | Description |
|---|---|---|---|---|
| T1 | HIGH | Yes | 2% | Blocking — missing services, port conflicts |
| T2 | HIGH | No | 0% | Review — high-severity but confidence < 2% (e.g. speculative deps) |
| T3 | MEDIUM | Yes | 20% | Blocking — version mismatches, bad endpoints |
| T4 | MEDIUM | No | 0% | Review — medium-severity, confidence < 20% (e.g. unverified endpoints) |
| T5 | LOW | No | 0% | Informational only (e.g. deprecated API usage) |

**Issue types with severity and typical tier:**

| Issue Type | Severity | Typical Tier | Confidence Source |
|---|---|---|---|
| `missing-service` | HIGH | T1 | explicit_config_field + source_code_inference (0.95) |
| `port-conflict` | HIGH | T1 | explicit_config_field (1.0) |
| `speculative-dependency` | HIGH | T2 | unverified_heuristic (0.01) |
| `version-mismatch` | MEDIUM | T3 | explicit_config_field + env_var_pattern (0.95) |
| `invalid-endpoint` | MEDIUM | T3 | env_var_pattern + docs_inference (0.95) |
| `missing-signal-provider` | MEDIUM | T3 | explicit_config_field (1.0) |
| `missing-runtime-binding` | MEDIUM | T3 | explicit_config_field (1.0) |
| `unverified-endpoint` | MEDIUM | T4 | unverified_heuristic (0.01) |
| `deprecated-api` | LOW | T5 | explicit_config_field (1.0) |
| `parse-drift` | MEDIUM or HIGH | T3/T1 | parse_error_aggregation |

Confidence provenance sources: `explicit_config_field` (1.0), `env_var_pattern` (0.85), `source_code_inference` (0.70), `docs_inference` (0.50), `naming_pattern` (0.30), `unverified_heuristic` (0.01). Maximum confidence is capped at 0.95 (epistemic humility).

## Project Structure

```
├── .github/workflows/sdv-analyze.yml  # GitHub Action CI workflow (no continue-on-error)
├── samples/                             # Sample SDV workspace
│   ├── containers/                      # Kanto + Kuksa configs
│   ├── service-catalog/                 # Bazel BUILD + mw_com_config.json
│   ├── systemd/                         # Systemd units
│   ├── docker-compose.yaml              # Docker Compose (demo issues: port conflict, version mismatch, invalid endpoint)
│   ├── score-workspace/                 # Real S-CORE workspace (MODULE.bazel, known_good.json, lifecycle)
│   └── score-broken/                    # Broken S-CORE workspace (triggers missing-service issues)
├── src/
│   ├── parser/                          # Config parsers
│   │   ├── parsers/                     # 10 format-specific parsers
│   │   │   ├── bazel_parser.py          # Bazel BUILD/BUILD.bazel
│   │   │   ├── bazelrc_parser.py        # .bazelrc files
│   │   │   ├── kanto_parser.py          # Kanto container JSON
│   │   │   ├── kuksa_parser.py          # Kuksa YAML
│   │   │   ├── docker_compose_parser.py # docker-compose.yaml
│   │   │   ├── systemd_parser.py        # .service units
│   │   │   ├── module_bazel_parser.py   # MODULE.bazel (bzlmod)
│   │   │   ├── known_good_parser.py     # known_good.json dependency registry
│   │   │   ├── lifecycle_config_parser.py # Launch Manager JSON
│   │   │   └── mw_com_config_parser.py  # mw_com_config.json (speculative_deps, unverified_endpoint, deprecated_apis)
│   │   ├── bcr_resolver.py              # BCR version registry resolver
│   │   ├── models.py                    # Service, ParseResult models (incl. speculative_deps, unverified_endpoint, deprecated_apis)
│   │   ├── normalizer.py                # Name canonicalization
│   │   ├── version_utils.py             # Version comparison
│   │   └── run.py                       # Parser CLI
│   ├── rules/
│   │   ├── detection_rules.py           # 9 detection rules (+ drift)
│   │   ├── confidence.py                # Confidence scoring (6 provenance sources incl. unverified_heuristic)
│   │   └── severity.py                  # Severity assignment (HIGH/MEDIUM/LOW per issue type)
│   ├── api/
│   │   └── server.py                   # HTTP API (7 endpoints) + static file server
│   ├── feedback/
│   │   └── store.py                    # SQLite feedback persistence (with full metadata)
│   ├── analyze.py                      # Analyzer CLI (dedup + detect + drift)
│   ├── gate.py                         # CI gate CLI
│   ├── policy.py                       # T1-T5 policy tier assignment
│   ├── explain.py                      # LLM-backed + template fix suggestions (llm_never_decides_block)
│   ├── drift_detector.py               # Parse-failure spike detection
│   └── json_validator.py               # JSON schema validation
├── llm/
│   ├── __init__.py                     # Package exports (generate_explanation, llm_available, SYSTEM_PROMPT)
│   ├── client.py                       # OpenAI-compatible HTTP client (dynamic env, stderr error logging)
│   └── prompts.py                      # Prompt builder + SYSTEM_PROMPT constant
├── ui/
│   └── index.html                      # Single-page web UI (graph, legend, detail panel, explain modal)
├── tests/
│   ├── test_m6.py                      # 75 M6 regression tests (parser, rules, pipeline)
│   ├── test_m9.py                      # 97 M9-M13 tests (CI gate, drift, explain, rules, taxonomy, LLM)
│   ├── test_m13.py                     # 48 M13 gap tests (dynamic env, stderr logging, mocked LLM path, invariant guard)
│   └── test_m14_m15_m16.py             # M14/M15/M16 tests
├── requirements.txt                    # pyyaml>=6.0 (optional)
└── README.md
```

## License

Hackathon project — LTTS Hackathon 2026.
