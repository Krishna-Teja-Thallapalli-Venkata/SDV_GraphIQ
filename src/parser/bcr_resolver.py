import re
from src.parser.version_utils import meets_requirement


BCR_REGISTRY = {
    "bazel_features": {"version": "1.0.0"},
    "rules_license": {"version": "1.0.0"},
    "rules_python": {"version": "0.30.0"},
    "rules_java": {"version": "7.1.0"},
    "rules_cc": {"version": "0.0.9"},
    "platforms": {"version": "0.0.8"},
    "bazel_skylib": {"version": "1.6.1"},
    "stardoc": {"version": "0.6.2"},
    "protobuf": {"version": "24.3"},
    "rules_proto": {"version": "6.0.0"},
    "rules_go": {"version": "0.46.0"},
    "gazelle": {"version": "0.35.0"},
    "rules_rust": {"version": "0.40.0"},
}


def resolve_bcr_dependency(dep_name, version_constraint=None):
    entry = BCR_REGISTRY.get(dep_name)
    if not entry:
        return None
    if version_constraint:
        if meets_requirement(entry["version"], version_constraint):
            return entry["version"]
        return None
    return entry["version"]


def is_bcr_dependency(dep_name):
    return dep_name in BCR_REGISTRY


def get_all_bcr_versions():
    return dict(BCR_REGISTRY)
