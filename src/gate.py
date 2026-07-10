#!/usr/bin/env python3
"""SDV-GraphIQ CI Gate — evaluate issues against policy tiers and block if needed."""

import argparse
import json
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from policy import evaluate_tier


def main():
    parser = argparse.ArgumentParser(description="SDV-GraphIQ CI Gate")
    parser.add_argument("issues_file", help="Path to issues JSON")
    parser.add_argument("--block-tiers", default="T1,T3",
                        help="Comma-separated tiers that block CI (default: T1,T3)")
    parser.add_argument("--override", action="store_true",
                        help="Override block and exit 0 regardless")
    parser.add_argument("--json", metavar="PATH",
                        help="Write machine-readable gate report to PATH")
    args = parser.parse_args()

    if not os.path.isfile(args.issues_file):
        print(f"Error: file not found: {args.issues_file}", file=sys.stderr)
        sys.exit(1)

    with open(args.issues_file) as f:
        issues = json.load(f)

    block_set = set(args.block_tiers.split(","))
    results = [evaluate_tier(i) for i in issues]

    blocks = [r for r in results if r["blocks_ci"] and r["tier"] in block_set]
    reviews = [r for r in results if not r["blocks_ci"] and r["tier"] not in ("T5",)]
    displays = [r for r in results if r["tier"] == "T5"]

    print(f"Gate: {len(results)} issues evaluated")
    print(f"  BLOCK ({len(blocks)}): {[r['tier'] + ' ' + r['type'] for r in blocks]}")
    print(f"  REVIEW ({len(reviews)}): {[r['tier'] + ' ' + r['type'] for r in reviews]}")
    print(f"  DISPLAY ({len(displays)}): {[r['tier'] + ' ' + r['type'] for r in displays]}")

    blocked = bool(blocks) and not args.override

    if args.json:
        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total": len(results),
            "blocked": blocked,
            "override": args.override,
            "block_tiers": args.block_tiers,
            "blocking_issues": blocks,
            "review_issues": reviews,
        }
        with open(args.json, "w") as f:
            json.dump(report, f, indent=2)

    if args.override:
        print("Override flag set — exiting 0")
        sys.exit(0)

    if blocks:
        print(f"CI BLOCKED — {len(blocks)} issue(s) in blocking tiers {args.block_tiers}")
        sys.exit(1)

    print("Gate PASS — no blocking issues")
    sys.exit(0)


if __name__ == "__main__":
    main()
