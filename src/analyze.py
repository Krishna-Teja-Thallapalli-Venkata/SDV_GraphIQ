#!/usr/bin/env python3
"""SDV-GraphIQ Analyzer — detect issues from parsed service list."""

import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.rules.detection_rules import detect_all
from src.drift_detector import detect_drift
from src.parser.models import Service, ParseResult


def _deduplicate(services):
    seen = {}
    for svc in services:
        existing = seen.get(svc.service_name)
        if existing is None:
            seen[svc.service_name] = svc
        else:
            seen[svc.service_name] = Service(
                service_name=svc.service_name,
                required_services=list(set(existing.required_services + svc.required_services)),
                exposed_ports=list(set(existing.exposed_ports + svc.exposed_ports)),
                required_version=svc.required_version or existing.required_version,
                provided_version=svc.provided_version or existing.provided_version,
                endpoint=svc.endpoint or existing.endpoint,
                source_files=list(set(existing.source_files + svc.source_files)),
                runtime=svc.runtime or existing.runtime,
                speculative_deps=list(set(existing.speculative_deps + svc.speculative_deps)),
                unverified_endpoint=svc.unverified_endpoint or existing.unverified_endpoint,
                deprecated_apis=list(set(existing.deprecated_apis + svc.deprecated_apis)),
            )
    return list(seen.values())


def main():
    parser = argparse.ArgumentParser(description="Analyze parsed services for issues")
    parser.add_argument("input", help="Path to parsed services JSON")
    parser.add_argument("--output", "-o", default="/tmp/issues.json",
                        help="Output issues JSON path")
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"Error: input not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    result = ParseResult.from_json(args.input)
    result.services = _deduplicate(result.services)
    issues = detect_all(result.services)
    drift_issues = detect_drift(result.errors, len(result.services))
    issues.extend(drift_issues)

    with open(args.output, "w") as f:
        json.dump(issues, f, indent=2)

    print(f"Scanned {len(result.services)} services, found {len(issues)} issues -> {args.output}")
    for iss in issues:
        print(f"  [{iss['severity']:6s}] {iss['type']:20s}  {iss['source_service']} -> {iss['target_service']}  (conf={iss['confidence']})")


if __name__ == "__main__":
    main()
