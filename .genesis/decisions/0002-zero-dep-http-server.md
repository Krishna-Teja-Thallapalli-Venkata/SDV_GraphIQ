# ADR 0002 — Zero-Dependency HTTP Server (stdlib http.server)

- **Date:** 2026-07-09
- **Status:** accepted
- **Phase / milestone:** M4

## Context
The API layer needs to serve analysis results and host a UI. Options included FastAPI, Flask, and the Python stdlib `http.server`. The hackathon environment is air-gapped with no `pip install` capability guaranteed. The only confirmed dependency is `pyyaml` (needed for docker-compose YAML parsing, added in M9 as `requirements.txt`).

## Decision
Use Python stdlib `http.server` with a custom `BaseHTTPRequestHandler` subclass. Zero external dependencies beyond Python 3.8.3.

## Consequences
- Positive: No `pip install` needed. The tool runs on any Python 3.8+ installation.
- Positive: Single-file handler at `src/api/server.py` (179 lines) is easy to audit.
- Negative: No async, no WebSocket support. Force-directed graph rendering is client-side Canvas 2D.
- Negative: No OpenAPI/Swagger docs. Endpoints documented in code only.
- **Invariant:** Any new API endpoint must use stdlib only. No `flask`, `fastapi`, `uvicorn`, `aiohttp`.
