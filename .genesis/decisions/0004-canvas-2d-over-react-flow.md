# ADR 0004 — Canvas 2D over React Flow

- **Date:** 2026-07-09
- **Status:** accepted
- **Phase / milestone:** M4 / M11

## Context
The graph visualization renders a force-directed dependency graph. Two approaches: (A) Canvas 2D API in vanilla JS (zero dependencies), or (B) React Flow (requires npm, React, and bundler). The hackathon constraint is zero npm dependencies — the UI is a single `index.html` with inline CSS and JS, served by the stdlib HTTP server.

## Decision
Keep Canvas 2D API for graph rendering. Do not migrate to React Flow. This decision is ADR-locked: if the project is continued post-hackathon with npm permitted, React Flow migration can be reconsidered.

## Consequences
- Positive: Zero npm build step. The UI is a single HTML file served directly.
- Positive: Force-directed layout (~80 iterations) runs client-side with `requestAnimationFrame`.
- Negative: Canvas 2D lacks built-in interactivity (zoom, pan, drag) — manually implemented.
- Negative: Node labels are truncated to 12 characters (no text wrapping in Canvas fillText).
- **Invariant:** No `.js` file outside `index.html`. No `package.json`. No `node_modules`.
