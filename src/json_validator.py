import json
import os

LIFECYCLE_SCHEMA = {
    "required": ["components"],
    "optional": ["schema_version", "defaults", "run_targets", "initial_run_target",
                 "alive_supervision", "fallback_run_target"],
}


def validate_lifecycle_config(path):
    issues = []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        return [{"type": "schema-error", "severity": "HIGH", "file": path,
                 "message": f"Invalid JSON: {e}"}]

    if not isinstance(data, dict):
        return [{"type": "schema-error", "severity": "HIGH", "file": path,
                 "message": "Expected JSON object at root"}]

    for req in LIFECYCLE_SCHEMA["required"]:
        if req not in data:
            issues.append({"type": "schema-error", "severity": "MEDIUM",
                           "file": path,
                           "message": f"Missing required field '{req}'"})

    components = data.get("components", {})
    if not isinstance(components, dict):
        issues.append({"type": "schema-error", "severity": "HIGH",
                       "file": path,
                       "message": "'components' must be a JSON object"})
    else:
        for cname, cinfo in components.items():
            if not isinstance(cinfo, dict):
                issues.append({"type": "schema-error", "severity": "HIGH",
                               "file": path,
                               "message": f"Component '{cname}' must be a JSON object"})

    return issues


def validate_known_good(path):
    issues = []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        return [{"type": "schema-error", "severity": "HIGH", "file": path,
                 "message": f"Invalid JSON: {e}"}]

    if not isinstance(data, dict) or "modules" not in data:
        return [{"type": "schema-error", "severity": "MEDIUM", "file": path,
                 "message": "Expected 'modules' key at root"}]

    modules = data["modules"]
    if not isinstance(modules, dict):
        return [{"type": "schema-error", "severity": "MEDIUM", "file": path,
                 "message": "'modules' must be a JSON object"}]

    return issues


def validate_workspace(workspace_dir):
    issues = []
    for root, _dirs, files in os.walk(workspace_dir):
        if ".git" in root.split(os.sep):
            continue
        for fname in files:
            path = os.path.join(root, fname)
            if "launch_manager" in fname.lower() and fname.endswith(".json"):
                issues.extend(validate_lifecycle_config(path))
            if fname == "known_good.json":
                issues.extend(validate_known_good(path))
    return issues
