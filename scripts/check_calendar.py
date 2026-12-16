"""Validate a release tag, optionally against an unpadded distribution version."""

import argparse
import re
import sys
import tomllib
from datetime import date
from pathlib import Path


def distribution(tag: str) -> str:
    """Return canonical numeric package spelling, validating the UTC calendar day."""
    parts = re.fullmatch(r"v([0-9]{4})\.([0-9]{2})\.([0-9]{2})(?:\.([1-9][0-9]*))?", tag)
    if parts is None:
        raise ValueError("Use vYYYY.MM.DD or vYYYY.MM.DD.N, with a positive revision")
    year, month, day, revision = parts.groups()
    stamp = date(int(year), int(month), int(day))
    return f"{stamp.year}.{stamp.month}.{stamp.day}" + ("." + revision if revision else "")


def check(tag: str, project: Path | None = None, previous: str | None = None) -> str:
    """Refuse mismatches, duplicate tags and non-monotone releases."""
    package = distribution(tag)
    if previous is not None:
        old = distribution(previous)
        if tuple(map(int, old.split("."))) >= tuple(map(int, package.split("."))):
            raise ValueError("Release must follow the previous tag")
    if project is not None:
        current = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
        if current != package:
            raise ValueError(f"Expected project.version {package!r}, found {current!r}")
    return package


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--previous")
    parser.add_argument("--project", type=Path, help="Path to a static Python pyproject.toml")
    args = parser.parse_args()
    try:
        print(check(args.tag, args.project, args.previous))
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"Calendar version rejected. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
