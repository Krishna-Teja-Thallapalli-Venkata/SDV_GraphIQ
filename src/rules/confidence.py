PROVENANCE_SCORES = {
    "explicit_config_field": 1.00,
    "env_var_pattern": 0.85,
    "source_code_inference": 0.70,
    "docs_inference": 0.50,
    "naming_pattern": 0.30,
    "unverified_heuristic": 0.01,
}


def compute_confidence(provenances, multi_signal=False):
    if not provenances:
        return 0.0
    scores = [PROVENANCE_SCORES.get(p, 0.3) for p in provenances]
    base = max(scores)
    if multi_signal and len(scores) > 1:
        base = min(base + 0.15, 0.95)
    return round(base, 2)
