"""Publish only reviewed, pinned reader routes for public archived repositories."""

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from reconcile_public_ledger import PUBLIC_REPO

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {
    "repository",
    "commit",
    "tree",
    "guides",
    "relative_targets",
    "affected_pages",
    "reader_page",
    "reader_sha256",
    "anonymous_http",
    "missing",
}


def valid(row: dict[str, Any]) -> bool:
    affected = row.get("affected_pages")
    return (
        set(row) == FIELDS
        and isinstance(affected, dict)
        and all(
            type(row[k]) is int for k in ("guides", "relative_targets", "anonymous_http", "missing")
        )
        and row["guides"] >= max(1, len(affected))
        and row["relative_targets"] >= 0
        and row["missing"] == 0
        and row["anonymous_http"] == 200
        and all(re.fullmatch("[a-f0-9]{40}", row[k]) for k in ("commit", "tree"))
        and all(
            re.fullmatch("[a-f0-9]{64}", value)
            for value in [row["reader_sha256"], *affected.values()]
        )
        and all(re.fullmatch(r"(?:[.]?[\w-]+/)*[\w-]+\.md", name) for name in affected)
        and row["reader_page"] == (".aii/docs/INTEGRATION.md" if affected else "README.md")
    )


def render(raw: bytes) -> str:
    review = json.loads(raw)
    inventory = json.loads((ROOT / "standards/public-inventory.json").read_bytes())
    archives = sorted(
        r["full_name"]
        for r in inventory
        if r["archived"] is True and r["visibility"] == "public" and r["private"] is False
    )
    observed = date.fromisoformat(review["reviewed"]).isoformat()
    rows = sorted(review["archives"], key=lambda r: r["repository"])
    if (
        set(review) != {"reviewed", "archives"}
        or not archives
        or not all(PUBLIC_REPO.fullmatch(name) for name in archives)
        or [r["repository"] for r in rows] != archives
        or not all(valid(r) for r in rows)
    ):
        raise ValueError("Incomplete archive review")

    guides = sum(row["guides"] for row in rows)
    targets = sum(row["relative_targets"] for row in rows)
    affected = sum(len(row["affected_pages"]) for row in rows)
    lines = [
        "# Read the archived repositories",
        "",
        "If a link in an older guide asks for access, open the project's public integration",
        "notes below. They describe the archived version. The source link opens the same",
        "revision for inspecting code and citing the original work.",
        "",
        "| Public reading route | Source revision | Historical pages with restricted links |",
        "| --- | --- | --- |",
    ]
    for row in rows:
        repo = row["repository"]
        base = f"https://github.com/{repo}"
        revision = row["commit"]
        pages = sorted(row["affected_pages"])
        label = "integration notes" if pages else "README"
        title = f"{repo.split('/')[-1]} {label}"
        source = f"[{revision[:12]}]({base}/tree/{revision})"
        reader = f"[{title}]({base}/blob/{revision}/{row['reader_page']})"
        findings = ", ".join(f"`{page}`" for page in pages) or "None found in checked guides"
        lines.append(f"| {reader} | {source} | {findings} |")

    lines.extend(
        [
            "",
            "## What the review covers",
            "",
            f"On {observed}, the review covered {guides} selected guides across the",
            f"{len(rows)} archived repositories in the",
            "[public inventory](../../standards/public-inventory.json).",
            f"All {targets} local targets resolved in Git. We found {affected} pages linking",
            "to a restricted destination. Each public reading route above opened without",
            "signing in. Historical notes may still name dependencies that require access.",
            "",
            "The [review record](archive-review.json) gives the commit, tree and file digests.",
            "Use the [review procedure](ledger.md#review-archived-reading-routes) to compare",
            "a saved copy. These observations concern a dated selection of links only.",
            "They establish no current software support, scientific validation or readiness score.",
            "",
            f"Review record SHA-256 `{hashlib.sha256(raw).hexdigest()}`",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=ROOT / "docs/reference/archive-review.json")
    parser.add_argument("--check", type=Path, help="Compare with a saved guide instead of printing")
    args = parser.parse_args()
    try:
        guide = render(args.review.read_bytes())
        if args.check:
            if args.check.read_bytes() != guide.encode():
                print("Archive guide differs from the dated review.", file=sys.stderr)
                return 1
        else:
            sys.stdout.write(guide)
    except KeyError, OSError, TypeError, ValueError:
        print("Invalid archive inputs or incomplete public coverage.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
