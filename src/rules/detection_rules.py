import re
from src.parser.normalizer import canonicalize
from src.parser.version_utils import meets_requirement
from src.rules.confidence import compute_confidence
from src.rules.severity import assign_severity


def detect_all(services):
    issues = []
    service_map = {s.service_name: s for s in services}
    all_names = set(service_map.keys())

    issues += detect_missing_services(services, all_names)
    issues += detect_port_conflicts(services)
    issues += detect_version_mismatches(services, service_map)
    issues += detect_invalid_endpoints(services)
    issues += detect_missing_signal_providers(services, all_names)
    issues += detect_missing_runtime_bindings(services)
    issues += detect_speculative_dependencies(services, all_names)
    issues += detect_unverified_endpoints(services)
    issues += detect_deprecated_apis(services)

    return issues


def detect_missing_services(services, all_names):
    issues = []
    for svc in services:
        for dep in svc.required_services:
            if dep not in all_names:
                issues.append({
                    "type": "missing-service",
                    "severity": assign_severity("missing-service"),
                    "confidence": compute_confidence(["explicit_config_field", "source_code_inference"], multi_signal=True),
                    "source_service": svc.service_name,
                    "target_service": dep,
                    "evidence": f"Service '{svc.service_name}' requires '{dep}' but no config defines it",
                    "source_files": svc.source_files,
                    "provenance": ["explicit_config_field", "source_code_inference"],
                })
    return issues


def detect_port_conflicts(services):
    issues = []
    port_map = {}
    for svc in services:
        for port in svc.exposed_ports:
            port_map.setdefault(port, []).append(svc.service_name)

    for port, claimants in port_map.items():
        if len(claimants) > 1:
            for name in claimants:
                svc = _find_service(services, name)
                issues.append({
                    "type": "port-conflict",
                    "severity": assign_severity("port-conflict"),
                    "confidence": compute_confidence(["explicit_config_field"], multi_signal=False),
                    "source_service": name,
                    "target_service": [c for c in claimants if c != name],
                    "port": port,
                    "evidence": f"Port {port} claimed by: {', '.join(claimants)}",
                    "source_files": svc.source_files if svc else [],
                    "provenance": ["explicit_config_field"],
                })
    return issues


def detect_version_mismatches(services, service_map):
    issues = []
    for svc in services:
        if svc.required_version:
            for dep in svc.required_services:
                target = service_map.get(dep)
                if target and target.provided_version:
                    if not meets_requirement(target.provided_version, svc.required_version):
                        issues.append({
                            "type": "version-mismatch",
                            "severity": assign_severity("version-mismatch"),
                            "confidence": compute_confidence(["explicit_config_field", "env_var_pattern"], multi_signal=True),
                            "source_service": svc.service_name,
                            "target_service": dep,
                            "required_version": svc.required_version,
                            "provided_version": target.provided_version,
                            "evidence": f"'{svc.service_name}' requires {dep}>={svc.required_version}, but {dep} is {target.provided_version}",
                            "source_files": svc.source_files + target.source_files,
                            "provenance": ["explicit_config_field", "env_var_pattern"],
                        })
    return issues


def detect_invalid_endpoints(services):
    issues = []
    for svc in services:
        if svc.endpoint and ("localhost" in svc.endpoint or "127.0.0.1" in svc.endpoint):
            issues.append({
                "type": "invalid-endpoint",
                "severity": assign_severity("invalid-endpoint"),
                "confidence": compute_confidence(["env_var_pattern", "docs_inference"], multi_signal=True),
                "source_service": svc.service_name,
                "target_service": svc.endpoint.split(":")[0] if ":" in svc.endpoint else "unknown",
                "endpoint": svc.endpoint,
                "evidence": f"'{svc.service_name}' uses localhost endpoint '{svc.endpoint}' — should use service name",
                "source_files": svc.source_files,
                "provenance": ["env_var_pattern", "docs_inference"],
            })
    return issues


def detect_missing_signal_providers(services, all_names):
    issues = []
    all_published = set()
    for svc in services:
        for sig in svc.published_signals:
            all_published.add(sig)

    for svc in services:
        for sig in svc.subscribed_signals:
            if sig not in all_published:
                issues.append({
                    "type": "missing-signal-provider",
                    "severity": assign_severity("missing-signal-provider"),
                    "confidence": compute_confidence(["explicit_config_field"], multi_signal=False),
                    "source_service": svc.service_name,
                    "target_service": [],
                    "signal_name": sig,
                    "evidence": f"Service '{svc.service_name}' subscribes to signal '{sig}' but no service publishes it",
                    "source_files": svc.source_files,
                    "provenance": ["explicit_config_field"],
                })
    return issues


def detect_missing_runtime_bindings(services):
    issues = []
    for svc in services:
        if svc.runtime and svc.runtime != "native":
                issues.append({
                    "type": "missing-runtime-binding",
                    "severity": assign_severity("missing-runtime-binding"),
                    "confidence": compute_confidence(["explicit_config_field"], multi_signal=False),
                    "source_service": svc.service_name,
                    "target_service": [],
                    "runtime": svc.runtime,
                    "evidence": f"Service '{svc.service_name}' declares runtime '{svc.runtime}' but no binding defined",
                    "source_files": svc.source_files,
                    "provenance": ["explicit_config_field"],
                })
    return issues


def _find_service(services, name):
    for svc in services:
        if svc.service_name == name:
            return svc
    return None


def detect_speculative_dependencies(services, all_names):
    issues = []
    for svc in services:
        for dep in getattr(svc, "speculative_deps", []):
            if dep and dep not in all_names:
                issues.append({
                    "type": "speculative-dependency",
                    "severity": assign_severity("speculative-dependency"),
                    "confidence": compute_confidence(["unverified_heuristic"], multi_signal=False),
                    "source_service": svc.service_name,
                    "target_service": dep,
                    "evidence": f"Service '{svc.service_name}' may depend on '{dep}' (naming heuristic — unverified)",
                    "source_files": svc.source_files,
                    "provenance": ["naming_pattern"],
                })
    return issues


def detect_unverified_endpoints(services):
    issues = []
    for svc in services:
        ep = getattr(svc, "unverified_endpoint", None)
        if ep:
            issues.append({
                "type": "unverified-endpoint",
                "severity": assign_severity("unverified-endpoint"),
                "confidence": compute_confidence(["unverified_heuristic"], multi_signal=False),
                "source_service": svc.service_name,
                "target_service": ep,
                "endpoint": ep,
                "evidence": f"Service '{svc.service_name}' has hardcoded IP endpoint '{ep}' — may break in dynamic environments",
                "source_files": svc.source_files,
                "provenance": ["unverified_heuristic"],
            })
    return issues


def detect_deprecated_apis(services):
    issues = []
    for svc in services:
        for api in getattr(svc, "deprecated_apis", []):
            issues.append({
                "type": "deprecated-api",
                "severity": assign_severity("deprecated-api"),
                "confidence": compute_confidence(["explicit_config_field"], multi_signal=False),
                "source_service": svc.service_name,
                "target_service": api,
                "evidence": f"Service '{svc.service_name}' references deprecated API '{api}'",
                "source_files": svc.source_files,
                "provenance": ["explicit_config_field"],
            })
    return issues
