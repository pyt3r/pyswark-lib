#!/usr/bin/env python3
"""Copy a workspace package to build/stage/<package>, stamp its version, and print it.

Usage: python3 scripts/stage.py <package> <stamp>
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="scripts/stage.py",
        description=(
            "Copy a workspace package to build/stage/<package>, stamp its version, and print it."
        ),
    )
    parser.add_argument("package")
    parser.add_argument("stamp")
    args = parser.parse_args(argv)

    stamp = args.stamp
    if not re.fullmatch(r"\d{14}", stamp):
        print(f"Invalid version stamp {stamp}.", file=sys.stderr)
        return 1
    source = ROOT / args.package
    project = source / "pyproject.toml"
    if not project.is_file():
        print(f"Missing {project}.", file=sys.stderr)
        return 1
    dest = ROOT / "build" / "stage" / args.package
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source,
        dest,
        ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", "dist", ".venv"
        ),
    )
    text = (dest / "pyproject.toml").read_text()
    found = re.search(r'^version\s*=\s*"([^"]*)"', text, re.MULTILINE)
    if not found:
        print(f"{dest / 'pyproject.toml'} has no project version.", file=sys.stderr)
        return 1
    base = found.group(1)
    match = re.match(r"^(\d+)\.(\d+)(?:\.|$)", base)
    if not match:
        print(f"Invalid version base {base}.", file=sys.stderr)
        return 1
    version = f"{match.group(1)}.{match.group(2)}.{stamp}"
    updated, count = re.subn(
        r'^(version\s*=\s*)"[^"]*"',
        rf'\1"{version}"',
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        print(f"{dest / 'pyproject.toml'} has no project version.", file=sys.stderr)
        return 1
    (dest / "pyproject.toml").write_text(updated)
    print(version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
