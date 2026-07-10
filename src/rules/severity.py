SEVERITY_TABLE = {
    "missing-service": "HIGH",
    "port-conflict": "HIGH",
    "version-mismatch": "MEDIUM",
    "invalid-endpoint": "MEDIUM",
    "missing-signal-provider": "MEDIUM",
    "missing-runtime-binding": "MEDIUM",
    "speculative-dependency": "HIGH",
    "unverified-endpoint": "MEDIUM",
    "deprecated-api": "LOW",
}


def assign_severity(issue_type):
    return SEVERITY_TABLE.get(issue_type, "LOW")
