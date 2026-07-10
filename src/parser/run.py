#!/usr/bin/env python3
"""SDV-GraphIQ Parser — parse SDV workspace configs into structured service lists."""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.parser.parsers import parse_all
from src.parser.models import ParseResult
from src.json_validator import validate_workspace


def main():
    parser = argparse.ArgumentParser(description="Parse SDV workspace configs")
    parser.add_argument("workspace", help="Path to the SDV workspace directory")
    parser.add_argument("--output", "-o", default="/tmp/services.json",
                        help="Output JSON path (default: /tmp/services.json)")
    args = parser.parse_args()

    if not os.path.isdir(args.workspace):
        print(f"Error: workspace not found: {args.workspace}", file=sys.stderr)
        sys.exit(1)

    result = parse_all(args.workspace)

    schema_issues = validate_workspace(args.workspace)
    for si in schema_issues:
        result.errors.append(si["file"] + ": " + si["message"])

    if result.errors:
        for err in result.errors:
            print(f"Warning: {err}", file=sys.stderr)

    result.to_json(args.output)
    print(f"Parsed {len(result.services)} services -> {args.output}")
    for svc in result.services:
        print(f"  {svc.service_name:25s} ports={svc.exposed_ports}  deps={svc.required_services}")


if __name__ == "__main__":
    main()
