#!/usr/bin/env python3
"""Write a shields.io endpoint file from a coverage.py JSON report.

Usage: python3 scripts/coverage_badge.py coverage-report.json coverage.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def color_for(percent: float) -> str:
    if percent >= 90:
        return "brightgreen"
    if percent >= 80:
        return "green"
    if percent >= 70:
        return "yellowgreen"
    if percent >= 60:
        return "yellow"
    if percent >= 50:
        return "orange"
    return "red"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    report = json.loads(Path(args[0]).read_text())
    percent = float(report["totals"]["percent_covered"])
    payload = {
        "schemaVersion": 1,
        "label": "coverage",
        "message": f"{percent:.0f}%",
        "color": color_for(percent),
    }
    Path(args[1]).write_text(json.dumps(payload) + "\n")
    print(f"{payload['message']} {payload['color']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
