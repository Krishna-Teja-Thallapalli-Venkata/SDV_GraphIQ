# ADR 0001 — Monolithic Rule Engine over Plugin-Parser or LLM-First

- **Date:** 2026-07-09
- **Status:** accepted
- **Phase / milestone:** M1

## Context
The SDV-GraphIQ tool needs to analyze SDV middleware configs for issues. Three architectures were possible: (A) a monolithic rule engine with tight coupling between config loading, analysis, and output; (B) a plugin-parser architecture where each config format loads via a separate plugin; (C) an LLM-first design that delegates analysis to an LLM.

The hackathon has a 14-hour time budget. The Kuksa/.proto assumptions in the architecture doc were known to be inaccurate for the eclipse-score project (zero .proto files). Speed of delivery and correctness of rule logic for the demo took priority over extensibility.

## Decision
Adopt approach A — monolithic rule engine with tight coupling between parsers, rules, and the policy tier.

## Consequences
- Positive: Delivered all milestones M1–M12 within scope.
- Positive: Single code path simplifies debugging and testing (75+65 tests passing).
- Negative: Adding new issue types requires modifying `detection_rules.py` directly. Plugin architecture deferred.
- Negative: `loop_unrolling\*` plugin stubs in the architecture doc are never implemented.
- **Invariant:** All issue detection lives in `src/rules/detection_rules.py`. New rules are added as functions and wired into `detect_all()`.

## Alternatives rejected
- Plugin-parser architecture — Would decouple config formats from rules but adds interface design overhead (2–3 hours) with no demo benefit. Deferred to post-hackathon.
- LLM-first — LLM cost, latency, and non-determinism make CI gating unreliable. Used only for template-based explanations (`POST /api/explain-issue`) with the invariant `llm_never_decides_block`.
