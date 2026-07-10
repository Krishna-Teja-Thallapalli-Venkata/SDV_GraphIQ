#!/usr/bin/env python3
"""SDV-GraphIQ issue explanation module.

Strategy:
  1. If an LLM is configured and responds, return its structured output.
  2. Otherwise return a deterministic, template-based explanation.
The LLM generates fix text only. It never decides severity, confidence, or
whether CI blocks on an issue.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Union


EXPLANATIONS: Dict[str, Dict[str, str]] = {
    "missing-service": {
        "title": "Missing Service Dependency",
        "explanation": (
            "Service '{source_service}' requires '{target_service}', "
            "but the workspace has no configuration defining '{target_service}'. "
            "This will fail at runtime when '{source_service}' tries to connect. "
            "If '{target_service}' is a Bazel external dep (e.g. a gRPC client library "
            "like '@nonexistent_grpc//client:seat_adjuster_client'), Bazel will fail "
            "to resolve the label and the build will break."
        ),
        "fix": (
            "Add '{target_service}' to the workspace configuration. "
            "If it is a Bazel external dependency (e.g. a gRPC client from an external "
            "repo), add the correct bazel_dep() in MODULE.bazel and update the label "
            "in BUILD to point to the right target. "
            "If it is a runtime service, add it to docker-compose, systemd, or the "
            "S-CORE lifecycle config."
        ),
        "snippet": (
            "# Option A — Bazel external dep (e.g. gRPC client library):\n"
            "# In MODULE.bazel:\n"
            "#   bazel_dep(name = \"score_communication\", version = \"1.0.0\")\n"
            "# In BUILD:\n"
            "#   cc_binary(\n"
            "#       name = \"{source_service}\",\n"
            "#       deps = [\"@score_communication//mw/com:grpc_client\"],\n"
            "#   )\n"
            "#\n"
            "# Option B — runtime service missing from docker-compose:\n"
            "# services:\n"
            "#   {target_service}:\n"
            "#     image: sdv/{target_service}:1.0.0\n"
            "#     ports: [\"8080:8080\"]"
        ),
    },
    "version-mismatch": {
        "title": "Version Mismatch",
        "explanation": (
            "'{source_service}' requires '{target_service}' >= {required_version}, "
            "but the workspace provides version {provided_version}. "
            "This mismatch can cause API or ABI incompatibility at runtime — "
            "the consumer may call functions or use data structures that the "
            "provider does not support in version {provided_version}."
        ),
        "fix": (
            "Either downgrade the requirement in '{source_service}' to match "
            "what '{target_service}' actually provides ({provided_version}), "
            "or upgrade '{target_service}' to >= {required_version}. "
            "In docker-compose, update the image tag or the REQUIRES_VERSION "
            "environment variable to match the deployed version."
        ),
        "snippet": (
            "# '{source_service}' requires '{target_service}' >= {required_version}\n"
            "# but '{target_service}' is at {provided_version}\n"
            "#\n"
            "# Option A — downgrade the requirement in {source_service}:\n"
            "# In docker-compose.yaml:\n"
            "#   services:\n"
            "#     {source_service}:\n"
            "#       environment:\n"
            "#         - REQUIRES_VERSION={target_service}>={provided_version}\n"
            "#\n"
            "# Option B — upgrade {target_service}:\n"
            "# In docker-compose.yaml:\n"
            "#   services:\n"
            "#     {target_service}:\n"
            "#       image: eclipse/{target_service}:{required_version}"
        ),
    },
    "port-conflict": {
        "title": "Port Conflict",
        "explanation": (
            "Port {port} is claimed by multiple services, including {source_service}. "
            "Conflicting services: {claimants}. Only one binder succeeds at runtime — "
            "the second service to start will fail with 'address already in use'."
        ),
        "fix": (
            "Change the port assignment for {source_service} or one of the "
            "conflicting services: {claimants}. Assign each service a unique host port."
        ),
        "snippet": (
            "# Example: Update docker-compose.yaml\n"
            "# services:\n"
            "#   {source_service}:\n"
            "#     ports:\n"
            '#       - "55556:55556"  # choose an unused host port\n'
            "# Or update the lifecycle endpoint mapping if this is S-CORE."
        ),
    },
    "invalid-endpoint": {
        "title": "Localhost Endpoint",
        "explanation": (
            "Service '{source_service}' uses localhost endpoint '{endpoint}'. "
            "In a containerized SDV environment, services must reference each other "
            "by their service name (as defined in docker-compose or the container "
            "runtime), not localhost or 127.0.0.1. Using localhost ties the service "
            "to a single network namespace and fails in multi-container deployments."
        ),
        "fix": (
            "Replace 'localhost' or '127.0.0.1' with the target service name "
            "in '{source_service}' configuration. "
            "For example, if connecting to kuksa-databroker on port 55555, "
            "use 'kuksa-databroker:55555' instead of 'localhost:55555'."
        ),
        "snippet": (
            "# Instead of (broken):\n"
            "#   KUKSA_ADDR=localhost:55555\n"
            "# Use the service name:\n"
            "#   KUKSA_ADDR=kuksa-databroker:55555\n"
            "#\n"
            "# In systemd unit files:\n"
            "#   ExecStart=/usr/bin/sdv-sensor --databroker kuksa-databroker:55555\n"
            "#\n"
            "# In container manifests (kanto JSON):\n"
            "#   \"endpoint\": \"kuksa-databroker:55555\""
        ),
    },
    "missing-signal-provider": {
        "title": "Missing Signal Provider",
        "explanation": (
            "Service '{source_service}' subscribes to signal '{signal_name}', "
            "but no provider service in the workspace publishes this signal. "
            "The subscriber will never receive runtime data."
        ),
        "fix": (
            "Add a service that publishes '{signal_name}', "
            "or remove the subscription from '{source_service}'."
        ),
        "snippet": (
            "# Publish the missing signal in one known service config\n"
            '"published_signals": ["{signal_name}"]'
        ),
    },
    "missing-runtime-binding": {
        "title": "Missing Runtime Binding",
        "explanation": (
            "Service '{source_service}' declares runtime '{runtime}', "
            "but the workspace does not contain a binding that maps this runtime "
            "to an execution environment. "
            "The service will fail to start until that mapping exists."
        ),
        "fix": (
            "Add a runtime binding for '{runtime}' that selects a concrete target "
            "(for example Docker or another container runtime). "
            "Then validate the binding is referenced from '{source_service}'."
        ),
        "snippet": (
            "# Add runtime binding in the workspace config\n"
            '"runtime_bindings": [\n'
            '  {{"runtime": "{runtime}", "target": "docker"}}\n'
            ']'
        ),
    },
    "speculative-dependency": {
        "title": "Speculative Dependency (Unverified)",
        "explanation": (
            "Service '{source_service}' may depend on '{target_service}' based on a "
            "naming-pattern heuristic, but this dependency is not confirmed in any "
            "config file. Confidence is very low — treat this as a hint for manual "
            "review only."
        ),
        "fix": (
            "Verify whether '{source_service}' actually requires '{target_service}'. "
            "If confirmed, add an explicit dependency in the BUILD file or "
            "docker-compose. If not required, no action needed."
        ),
        "snippet": (
            "# If confirmed, add explicit dep in BUILD:\n"
            "# cc_binary(\n"
            "#     name = \"{source_service}\",\n"
            "#     deps = [\"//path/to:{target_service}\"],\n"
            "# )"
        ),
    },
    "unverified-endpoint": {
        "title": "Hardcoded IP Endpoint (Unverified)",
        "explanation": (
            "Service '{source_service}' has a hardcoded IP endpoint '{endpoint}'. "
            "Hardcoded IPs break in dynamic, multi-node, or cloud-native SDV "
            "deployments where service addresses are assigned at runtime."
        ),
        "fix": (
            "Replace the hardcoded IP in '{source_service}' with a DNS service name "
            "or a configurable environment variable resolved at runtime."
        ),
        "snippet": (
            "# Instead of hardcoded IP:\n"
            "#   unverified_endpoint: {endpoint}\n"
            "# Use a service name or env var:\n"
            "#   endpoint: {source_service}:7070\n"
            "#   ADDR=${SERVICE_HOST}:7070"
        ),
    },
    "deprecated-api": {
        "title": "Deprecated API Usage",
        "explanation": (
            "Service '{source_service}' references deprecated API '{target_service}'. "
            "Deprecated APIs may be removed in future releases, causing runtime failures."
        ),
        "fix": (
            "Migrate '{source_service}' from '{target_service}' to the current API "
            "version. Check the service changelog or API documentation for the "
            "replacement endpoint."
        ),
        "snippet": (
            "# Replace deprecated API reference:\n"
            "#   deprecated: {target_service}\n"
            "# With current version, e.g.:\n"
            "#   current: v2/diagnostics"
        ),
    },
    "parse-drift": {
        "title": "Configuration Parse Drift",
        "explanation": (
            "Parse failure rate ({error_rate:.0%}) exceeds the threshold. "
            "One or more configuration files in the workspace have syntax errors "
            "or incompatible formats."
        ),
        "fix": (
            "Review the following configuration files for syntax errors: "
            "{error_files}. Fix any structural issues and re-run the analysis."
        ),
        "snippet": (
            "# Typical fixes:\n"
            "  - Validate YAML/JSON syntax\n"
            "  - Check for missing required fields\n"
            "  - Ensure file encoding is UTF-8"
        ),
    },
}


def explain_issue(
    issue: Dict[str, Any],
    known_services: Optional[List[str]] = None,
) -> Dict[str, Any]:
    result = _try_llm(issue, known_services)
    if result is not None:
        return result
    return _fallback_template(issue)


def _try_llm(
    issue: Dict[str, Any],
    known_services: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    try:
        from src.llm.client import generate_explanation, llm_available
    except ImportError:
        return None

    if not llm_available():
        return None

    context = _build_context(issue, known_services)
    context["known_services"] = known_services or []

    try:
        llm_result = generate_explanation(issue, context)
    except Exception:
        return None

    if not isinstance(llm_result, dict):
        return None

    if "error" in llm_result:
        return None

    title_map = {
        "missing-service": "Missing Service Dependency",
        "version-mismatch": "Version Mismatch",
        "port-conflict": "Port Conflict",
        "invalid-endpoint": "Localhost Endpoint",
        "missing-signal-provider": "Missing Signal Provider",
        "missing-runtime-binding": "Missing Runtime Binding",
        "speculative-dependency": "Speculative Dependency (Unverified)",
        "unverified-endpoint": "Hardcoded IP Endpoint (Unverified)",
        "deprecated-api": "Deprecated API Usage",
        "parse-drift": "Configuration Parse Drift",
    }

    fix_text = llm_result.get("fix", "") or ""
    explanation_text = llm_result.get("explanation", "") or ""

    all_text = (fix_text + " " + explanation_text).lower()
    if any(keyword in all_text for keyword in ("block", "override")):
        return None

    return {
        "title": title_map.get(issue.get("type", ""), "Issue Explanation"),
        "explanation": llm_result.get("explanation", ""),
        "fix": fix_text,
        "snippet": llm_result.get("snippet", ""),
        "source": "llm",
    }


def _fallback_template(issue: Dict[str, Any]) -> Dict[str, Any]:
    issue_type = issue.get("type", "unknown")
    template = EXPLANATIONS.get(issue_type)
    if not template:
        return {
            "title": "Unknown Issue Type",
            "explanation": "No explanation available for this issue type.",
            "fix": "Review the issue details manually.",
            "snippet": "",
            "source": "template",
        }

    evidence = issue.get("evidence", "")
    src = issue.get("source_service", "?")
    tgt = issue.get("target_service", "?")
    claimants = "?"
    port_val = issue.get("port", "?")

    if isinstance(tgt, list):
        claimants = ", ".join(str(x) for x in tgt) if tgt else "?"
        tgt = tgt[0] if tgt else "?"
    elif tgt and str(tgt) not in {"?", ""}:
        claimants = str(tgt)

    context = {
        "source_service": src,
        "target_service": tgt,
        "required_version": issue.get("required_version", "?"),
        "provided_version": issue.get("provided_version", "?"),
        "port": port_val,
        "claimants": claimants,
        "alternative_port": issue.get("alternative_port", "?"),
        "endpoint": issue.get("endpoint", "?"),
        "error_rate": issue.get("error_rate", 0.0),
        "error_files": issue.get("error_files", "?"),
        "signal_name": issue.get("signal_name", "?"),
        "runtime": issue.get("runtime", "?"),
    }

    def _fmt(text: str) -> str:
        try:
            return text.format(**context)
        except (KeyError, ValueError):
            return text

    return {
        "title": template["title"],
        "explanation": _fmt(template["explanation"]) or evidence,
        "fix": _fmt(template["fix"]) or "Review the configuration manually.",
        "snippet": _fmt(template["snippet"]) or "# No automated fix example available.",
        "source": "template",
    }


def _build_context(
    issue: Dict[str, Any],
    known_services: Optional[List[str]] = None,
) -> Dict[str, Any]:
    tgt = issue.get("target_service", "?")
    claimants = "?"
    if isinstance(tgt, list):
        claimants = ", ".join(str(x) for x in tgt) if tgt else "?"
        tgt = tgt[0] if tgt else "?"
    elif tgt and str(tgt) not in {"?", ""}:
        claimants = str(tgt)

    return {
        "source_service": issue.get("source_service", "?"),
        "target_service": tgt,
        "claimants": claimants,
        "required_version": issue.get("required_version", "?"),
        "provided_version": issue.get("provided_version", "?"),
        "port": issue.get("port", "?"),
        "endpoint": issue.get("endpoint", "?"),
        "error_rate": issue.get("error_rate", 0.0),
        "error_files": issue.get("error_files", "?"),
        "signal_name": issue.get("signal_name", "?"),
        "runtime": issue.get("runtime", "?"),
        "known_services": known_services or [],
    }


def build_explain_context(issue: Dict[str, Any]) -> Dict[str, Any]:
    return _build_context(issue)
