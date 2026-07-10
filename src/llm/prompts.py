"""Prompt templates for SDV-GraphIQ LLM integration."""

PROMPT_VERSION = "1.0"

SYSTEM_PROMPT = (
    "You are an SDV middleware configuration expert for Eclipse S-CORE. "
    "You analyze service dependency issues and generate concise, actionable "
    "fix instructions. Your output must be valid JSON with exactly three keys: "
    "explanation (what the issue means), fix (specific fix instruction), "
    "snippet (code/config example if applicable, or empty string). "
    "Do NOT include markdown code fences or extra commentary. "
    "Be specific: include file names, field names, and concrete values."
)


def build_prompt(issue, context):
    issue_type = issue.get("type", "unknown")
    src = issue.get("source_service", "?")
    tgt = context.get("target_service", "?")
    if isinstance(tgt, list):
        tgt = ", ".join(str(x) for x in tgt) if tgt else "?"
    evidence = issue.get("evidence", "")
    tier = issue.get("tier", "")
    blocks_ci = issue.get("blocks_ci", False)

    service_list = context.get("known_services", "")
    if isinstance(service_list, list):
        service_list = ", ".join(service_list)

    type_hints = {
        "missing-service": (
            "A service declares a dependency on another service that does "
            "not exist in the workspace. Suggest adding the missing service."
        ),
        "port-conflict": (
            "Multiple services claim the same port. Suggest changing one "
            "service's port assignment."
        ),
        "version-mismatch": (
            "A service requires a version that does not match what is "
            "deployed. Suggest aligning versions."
        ),
        "invalid-endpoint": (
            "A service uses localhost or 127.0.0.1 inside a containerized "
            "environment. Suggest using the service DNS name instead."
        ),
        "missing-signal-provider": (
            "A service subscribes to a signal that no service publishes. "
            "Suggest adding a publisher or removing the subscription."
        ),
        "missing-runtime-binding": (
            "A service declares a runtime that has no binding configuration. "
            "Suggest adding a runtime binding."
        ),
        "parse-drift": (
            "Parse failure rate exceeds threshold. Suggest fixing config "
            "file syntax errors."
        ),
    }

    hint = type_hints.get(issue_type, "Analyze this SDV configuration issue.")

    prompt_lines = [
        "Issue type: " + issue_type,
        "Source service: " + src,
        "Target service: " + tgt,
        "Evidence: " + evidence,
        "Hint: " + hint,
    ]
    if tier:
        prompt_lines.append("Policy tier: " + tier)
        prompt_lines.append("Blocks CI: " + str(blocks_ci))
    if service_list:
        prompt_lines.append("Known services: " + service_list)

    if issue.get("port"):
        prompt_lines.append("Port: " + str(issue.get("port")))
    if issue.get("endpoint"):
        prompt_lines.append("Endpoint: " + str(issue.get("endpoint")))
    if issue.get("required_version"):
        prompt_lines.append("Required version: " + str(issue.get("required_version")))
    if issue.get("provided_version"):
        prompt_lines.append("Provided version: " + str(issue.get("provided_version")))
    if issue.get("signal_name"):
        prompt_lines.append("Signal name: " + str(issue.get("signal_name")))
    if issue.get("runtime"):
        prompt_lines.append("Runtime: " + str(issue.get("runtime")))

    prompt_lines.append(
        "\nReturn ONLY valid JSON with keys: explanation, fix, snippet."
    )

    return "\n".join(prompt_lines)
