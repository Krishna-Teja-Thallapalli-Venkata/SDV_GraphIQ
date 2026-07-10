# ADR 0003 — S-CORE Real-World Configs Replace Kuksa/.proto Assumptions

- **Date:** 2026-07-09
- **Status:** accepted
- **Phase / milestone:** M6

## Context
The original architecture doc assumed SDV configs would be Kubernetes-style YAML, .proto files for gRPC service definitions, and INI-style configs from the Kuksa project. A workspace audit of the actual eclipse-score project revealed zero .proto files, zero Kubernetes manifests, and zero INI files. The real configs are: `MODULE.bazel` (Bzlmod module definitions), `known_good.json` (version-pinned dependency registry), and `launch_manager_config.json` (SDV lifecycle manager JSON). `docker-compose.yaml`, `BUILD.bazel`, and `.service` files are also present.

## Decision
Replace the .proto/INI/Kubernetes parsers from the architecture doc with parsers for the three real S-CORE config formats (`MODULE.bazel`, `known_good.json`, `launch_manager_config.json`). Keep the original parsers for the mixed original + S-CORE workspace (tested in test 8).

## Consequences
- Positive: 100% of the S-CORE workspace (27 services) is now parsed, up from ~3 services with the original parsers alone.
- Positive: M6 tests validate all three new parsers with edge cases (null metadata, empty modules, malformed JSON).
- Negative: The `.proto` parser from the architecture doc is never built. Gap analysis category C (architectural assumptions vs. reality) documented.
- Negative: `subscribed_signals` / `published_signals` fields exist in `Service` model but are never populated — S-CORE lifecycle configs have no signal data.
- **Invariant:** All parsers are registered in `src/parser/parsers/__init__.py` `PARSERS` list.
