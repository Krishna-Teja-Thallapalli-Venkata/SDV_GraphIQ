# PLAN — SDV-GraphIQ

The machine-parseable implementation plan. Mirrors the milestone table in `DONE.html` (DONE.html is the
human/visual view; this is the one loops read). Sliced so each milestone ships in one L1 BUILD pass.

> Slicing rule: a milestone must have (a) a single clear outcome, (b) an exact **demo command** that
> proves it, and (c) a freeze boundary of files it may touch. If you can't write the demo command,
> the milestone is too vague — split it.

---

## Brainstorm (G0.5 — fill before slicing milestones)

> Three fundamentally different approaches to the cognitive job. Pick one. Record the rationale.
> This is the cheapest design decision — you haven't written a line of code yet.

### Approach A — Monolithic rule engine
A single Python module that parses all config formats, runs detection rules, assigns tiers, and serves a JSON API. Fastest to build for a 14-hour hackathon. No LLM integration until the end.
- Strengths: Fastest time-to-demo, single codebase, easy to debug
- Weaknesses: Not modular, hard to extend with new parsers, LLM integration is bolted on

### Approach B — Plugin-parser architecture
Each config format (Bazel, YAML, JSON, .proto) is a separate parser plugin. Rule engine is a separate service. API layer is separate. Decoupled from the start.
- Strengths: Extensible, each parser independently testable, matches the 5-layer design
- Weaknesses: More boilerplate for a 14-hour hackathon, over-engineered for demo scope

### Approach C — LLM-first extraction
Use an LLM to extract all service dependencies from raw config text. Rule engine runs on LLM output. Minimal parser code.
- Strengths: Skips the hardest parsing work (Bazel Starlark, proto), handles implicit deps
- Weaknesses: Expensive per scan, LLM hallucinates service names, hard to demo offline

### Chosen: Approach A — Monolithic rule engine (phase 1) with plugin architecture seeded
Build the monolithic engine first for the 14-hour demo, but seed the plugin interface so deferring to Approach B later costs nothing.

---

## Milestones

### M1 — Sample configs + Parser (Layer 1)
- **Outcome:** Sample SDV workspace with 4 demo issues. Parser reads Bazel BUILD, Kanto JSON, Kuksa YAML, docker-compose.yaml and outputs structured service-list JSON.
- **Phase (swe-master):** Phase 14 — Data Engineering Layer
- **Files / freeze boundary:** `src/parser/, samples/`
- **Demo command:** `python src/parser/run.py samples/ --output %TEMP%\sdv-services.json && python -c "import json, os; d=json.load(open(os.environ['TEMP']+'\sdv-services.json')); assert len(d) >= 5; print('OK - ' + str(len(d)) + ' services parsed')"`
- **Success criteria:** Parsed services include service_name, required_services, exposed_ports, required_version, endpoint. Output is valid JSON. Runs in < 5s.
- **Loops:** L1, L4
- **Skills:** canon + tdd + data-systems-engineering
- **Token budget:** 50000

### M2 — Rule engine + severity matrix (Layer 2)
- **Outcome:** Deterministic rule engine detects the 4 critical issue types (missing-service, port-conflict, version-mismatch, invalid-endpoint) from parsed services. Each issue has type, severity, confidence, evidence.
- **Phase:** Phase 3 — Backend Engineering & API Layer
- **Files:** `src/rules/, src/analyze.py`
- **Demo command:** `python src/analyze.py /tmp/services.json --output /tmp/issues.json && python -c "import json; d=json.load(open('/tmp/issues.json')); assert len(d) >= 4; types=set(i['type'] for i in d); print(f'OK — {len(d)} issues, types: {types}')"`
- **Success criteria:** Zero false negatives on all 4 demo issues. < 2 false positives. Confidence provenance table implemented. Runs in < 10s.
- **Loops:** L1, L3 (research for Bazel Starlark parsing), L4
- **Skills:** canon + tdd + data-systems-engineering
- **Token budget:** 50000

### M3 — Policy tier assignment (Layer 3)
- **Outcome:** 5-tier policy (T1–T5) assigns block/pass decisions based on severity × confidence with EV thresholds. CI block gate implemented.
- **Phase:** Phase 19 — HITL Systems
- **Files:** `src/policy.py, src/gate.py`
- **Demo command:** `python src/gate.py %%TEMP%%\sdv-issues.json --block-tiers T1,T3 && echo "FAIL" || echo "OK - BLOCKED"`
- **Success criteria:** T1/T3 issues block CI (exit 1). T2/T4 pass with review flag. T5 passes silently. EV thresholds match design doc.
- **Loops:** L1, L4
- **Skills:** canon + tdd + production-readiness
- **Token budget:** 50000

### M4 — API backend + React UI (Layer 4)
- **Outcome:** Backend API serves issue graph + issue list. React/static UI renders graph and issues table with tier-colored nodes and AI panel.
- **Phase:** Phase 3 — Backend Engineering & API Layer
- **Files:** `src/api/, ui/`
- **Demo command:** `python src/api/server.py & sleep 2 && curl -s http://localhost:8000/api/issues | python -c "import sys,json; d=json.load(sys.stdin); print(f'OK — {len(d)} issues')"`
- **Success criteria:** API returns issues list + dependency graph. UI renders in < 2s. T1 nodes red, T3 orange, T5 gray.
- **Loops:** L1, L4
- **Skills:** canon + tdd + modular-architecture
- **Token budget:** 50000

### M5 — CI Action + Feedback loop (Layers 4b + 5)
- **Outcome:** GitHub Action runs sdv-analyzer gate on PRs. Feedback buttons (confirm/reject) in UI log to SQLite.
- **Phase:** Phase 18 — CI/CD for AI Systems
- **Files:** `.github/workflows/, src/feedback/`
- **Demo command:** `curl -X POST http://localhost:8000/api/feedback -H "Content-Type: application/json" -d '{"issue_id":"demo","confirmed":true}' && curl http://localhost:8000/api/feedback`
- **Success criteria:** Action PR check blocks on T1/T3. Feedback table stores confirm/reject. Override flag logged.
- **Loops:** L1, L4
- **Skills:** canon + tdd + production-readiness
- **Token budget:** 50000
- **Status:** done

---

### M6 — Real S-CORE parsers + LLM explain (Layers 1 + 4)
- **Outcome:** MODULE.bazel, known_good.json, lifecycle JSON parsers for Eclipse S-CORE. POST /api/explain-issue endpoint with template-based fix suggestions. llm_never_decides_block invariant enforced.
- **Phase:** Phase 5 — LLM & Reasoning Layer
- **Files:** `src/parser/parsers/bazel_parser.py`, `src/parser/parsers/known_good_parser.py`, `src/parser/parsers/lifecycle_config_parser.py`, `src/explain.py`, `src/api/server.py`
- **Demo command:** `python tests/test_m6.py`
- **Success criteria:** 75 tests pass. 17 S-CORE services parsed. Explain templates return per-type explanation. No LLM block decision.
- **Loops:** L1, L3 (research S-CORE config formats), L4
- **Status:** done

### M7 — S-CORE parsers extension (Layer 1)
- **Outcome:** .bazelrc parser, mw_com_config.json parser, BCR registry version resolver. Extended S-CORE coverage.
- **Phase:** Phase 14 — Data Engineering Layer
- **Files:** `src/parser/parsers/bazelrc_parser.py`, `src/parser/parsers/mw_com_config_parser.py`, `src/parser/bcr_resolver.py`
- **Demo command:** `python -c "from src.parser.bcr_resolver import resolve_bcr_version; print(resolve_bcr_version('jsoncpp'))"`
- **Success criteria:** BCR resolver returns versions for 13 known packages. mw_com_config parser handles S-CORE middleware configs. bazelrc parser scaffolding on disk.
- **Loops:** L1, L3, L4
- **Status:** done

### M8 — S-CORE rule pack (Layer 2)
- **Outcome:** detect_missing_signal_providers + detect_missing_runtime_bindings rules. Lifecycle signal stub fix.
- **Phase:** Phase 3 — Backend Engineering & API Layer
- **Files:** `src/rules/detection_rules.py`
- **Demo command:** `python -c "from src.rules.detection_rules import detect_missing_signal_providers, detect_missing_runtime_bindings; print('OK')"`
- **Success criteria:** 21 new tests in M9 suite. Signal provider detection works across lifecycle samples. Runtime binding detection catches non-native runtimes.
- **Loops:** L1, L4
- **Status:** done

### M9 — CI hardening + drift detector (Layer 4b + Layer 5)
- **Outcome:** continue-on-error removed from CI workflow. if: always() on downstream steps. Drift detector for parse-failure spikes. Bugfixes (systemd regex, dead imports, feedback store).
- **Phase:** Phase 18 — CI/CD for AI Systems
- **Files:** `.github/workflows/sdv-analyze.yml`, `src/drift_detector.py`, `src/feedback/store.py`
- **Demo command:** `python tests/test_m9.py`
- **Success criteria:** 65 tests pass. CI blocks on T1/T3. Drift detector fires MEDIUM/HIGH issues at 10%/20% thresholds. Feedback store captures issue_type/source_service.
- **Loops:** L1, L4
- **Status:** done

### M10 — Knowledge graph + validation (Layer 4)
- **Outcome:** Taxonomy per config_type (7 types). Node detail panel on click. Legend. JSON-schema validation for lifecycle/known_good configs.
- **Phase:** Phase 3 — Backend Engineering & API Layer
- **Files:** `src/json_validator.py`, `src/api/server.py`, `ui/index.html`
- **Demo command:** `curl -s http://localhost:8000/api/graph | python -c "import sys,json; d=json.load(sys.stdin); print(f'nodes={len(d[\"nodes\"])} edges={len(d[\"edges\"])}')"`
- **Success criteria:** Graph nodes have config_type. Click shows version/ports/files/endpoint. JSON-schema validates known_good and lifecycle JSON.
- **Loops:** L1, L4
- **Status:** done

### M11 — ADR divergence (Architecture)
- **Outcome:** ADR 0004 — Canvas 2D over React Flow. Zero-npm invariant upheld. Decision recorded with rationale.
- **Phase:** Phase 1 — System Architecture
- **Files:** `.genesis/decisions/0004-canvas-2d-over-react-flow.md`
- **Demo command:** `cat .genesis/decisions/0004-canvas-2d-over-react-flow.md`
- **Success criteria:** ADR documents the decision. Canvas 2D graph loads in < 1s with 30 nodes. No npm dependencies in repo.
- **Loops:** L3, L4
- **Status:** done

### M12 — Genesis housekeeping
- **Outcome:** 5 ADRs written (0001–0005). Checkpoints for M7–M12. README comprehensively updated. CURRENT.md reflects M12 complete.
- **Phase:** Phase 0 — Project Setup
- **Files:** `.genesis/decisions/`, `.genesis/checkpoints/`, `README.md`
- **Demo command:** `cat .genesis/checkpoints/M12.md`
- **Success criteria:** 5 ADRs exist. Checkpoints exist for all milestones. README describes project. CURRENT.md shows all milestones done.
- **Loops:** L4
- **Status:** done

### M13 — LLM explain integration (M13)
- **Outcome:** Real LLM-backed explanation path added behind existing `/api/explain-issue`, preserving template fallback and `llm_never_decides_block`.
- **Phase:** Phase 5 — LLM & Reasoning Layer
- **Files:** `src/llm/client.py`, `src/llm/prompts.py`, `src/llm/__init__.py`, `src/explain.py`, `src/api/server.py`, `tests/test_m9.py`, `ui/index.html`
- **Demo command:** `python tests/test_m9.py`
- **Success criteria:** 97 tests pass. `explain_issue()` returns template output when no LLM env is set. `llm_available()` remains False by default. Block/override invariant enforced in LLM path.
- **Loops:** L1, L4
- **Status:** done

---

## Progress (loops append here on milestone completion — newest last)

- M1 DONE (2026-07-09) — 9 services parsed from 5 config types, 4 demo issues baked, L4 VERIFY APPROVE.
- M2 DONE (2026-07-09) — 4 issue types detected, confidence provenance table implemented, L4 VERIFY APPROVE.
- M3 DONE (2026-07-09) — T1–T5 policy tiers with EV thresholds, CI gate, --override flag, L4 VERIFY APPROVE.
- M4 DONE (2026-07-09) — Zero-dependency HTTP API + force-directed graph UI + issue panel, L4 VERIFY APPROVE.
- M5 DONE (2026-07-09) — CI Action + feedback loop (POST/GET /api/feedback, SQLite store, UI confirm/reject, PR comment workflow), L4 VERIFY APPROVE.
- M6 DONE (2026-07-09) — S-CORE parsers (MODULE.bazel, known_good.json, lifecycle JSON) + LLM explain endpoint, 75 tests, L4 VERIFY APPROVE.
- M7 DONE (2026-07-09) — .bazelrc parser, mw_com_config.json, BCR resolver, L4 VERIFY APPROVE.
- M8 DONE (2026-07-09) — missing-signal-provider + missing-runtime-binding rules, L4 VERIFY APPROVE.
- M9 DONE (2026-07-09) — CI block hardened, drift detector, bugfixes, 65 tests, L4 VERIFY APPROVE.
- M10 DONE (2026-07-09) — 7-type taxonomy, node detail panel, JSON-schema, L4 VERIFY APPROVE.
- M11 DONE (2026-07-09) — ADR 0004 (Canvas 2D over React Flow), L4 VERIFY APPROVE.
- M12 DONE (2026-07-09) — 5 ADRs, checkpoints, README, CURRENT.md, L4 VERIFY APPROVE.
- M13 DONE (2026-07-09) — LLM-backed explain path added with template fallback; bug #20260709-llm-import-path fixed; 97/97 tests pass, L4 VERIFY APPROVE.