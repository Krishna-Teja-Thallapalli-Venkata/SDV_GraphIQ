# ADR 0005 — LLM Template Fallback (llm_never_decides_block)

- **Date:** 2026-07-09
- **Status:** accepted
- **Phase / milestone:** M6

## Context
The tool needs to provide fix suggestions for detected issues. Options: (A) real LLM inference via API call, or (B) template-based explanations with contextual substitution. Real LLM inference requires network access, API keys, and adds latency/cost per request. It also creates a risk that the LLM suggestion contradicts the CI gate decision (e.g., "ignore this T1 issue").

## Decision
Implement template-based explanations (option B) served by `POST /api/explain-issue`. The invariant `llm_never_decides_block` is enforced: fix suggestions never override or bypass the CI tier gate. Templates live in `src/explain.py` keyed by issue type.

## Consequences
- Positive: Instant responses, zero API cost, works in air-gapped environments.
- Positive: The `llm_never_decides_block` invariant is enforced by code review (CI gate always wins).
- Negative: Explanations are generic — they don't adapt to the specific workspace context beyond string substitution.
- Negative: If the project later adds real LLM support, the template system provides the fallback path.
- **Invariant:** `explain_issue()` never calls an external API. `llm_never_decides_block` is checked in test_m9.py test 10.
