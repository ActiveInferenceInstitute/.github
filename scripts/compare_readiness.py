#!/usr/bin/env python3
"""Compare two revision-reconciled public ledgers. Never emit names from departed rows."""

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from build_public_ledger import STATUSES
from check_readiness import ConfigError, Standard, load_standard
from reconcile_public_ledger import ReconciliationError, reconcile

CATALOG = Path(__file__).resolve().parents[1] / "standards/tiers.yaml"
FIELDS = {
    "checker": r"[a-f0-9]{40}",
    "rules": r"[a-f0-9]{64}",
    "waiver_date": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
    **dict.fromkeys(("python", "shellcheck", "actionlint", "uv"), r"[0-9]+(?:\.[0-9]+){1,3}"),
}


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    doc = dict(pairs)
    if len(doc) != len(pairs):
        raise ValueError
    return doc


def read(data: bytes) -> Any:
    return json.loads(data, object_pairs_hook=unique)


def context(raw: bytes) -> dict[str, str | None]:
    values = read(raw)
    if not isinstance(values, dict) or values.keys() - FIELDS.keys():
        raise ValueError
    record = {}
    for key, pattern in FIELDS.items():
        value = values.get(key)
        if value is not None:
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ValueError
            if key == "waiver_date":
                date.fromisoformat(value)
        record[key] = value
    return record


def private_counts(data: dict[str, Any]) -> dict[str, Any]:
    summary = data["summary"]
    if not isinstance(summary, dict) or summary.keys() - {*STATUSES, "total"}:
        raise ValueError
    if any(type(v) is not int or v < 0 for v in [data["count"], *summary.values()]):
        raise ValueError
    return {"count": data["count"], "summary": summary}


def observation(folder: Path, standard: Standard) -> tuple[dict[str, Any], dict[str, Any]]:
    ledger = (folder / "ledger.json").read_bytes()
    inventory = (folder / "inventory.json").read_bytes()
    data = read(ledger)
    members = read(inventory)
    report = reconcile(ledger, inventory, check_revisions=True)
    if (
        report["inventory"]["active_count"] != report["ledger"]["public_count"]
        or report["revisions"]["matched_count"] != report["ledger"]["public_count"]
    ):
        raise ValueError
    names = {r["full_name"].casefold(): r["full_name"] for r in members if not r["archived"]}
    rows = {}
    unavailable = 0
    for name, entry in data["public"]["repos"].items():
        criteria = entry["criteria"]
        if entry["tier"] not in standard.tiers or criteria.keys() != standard.criteria_by_id.keys():
            raise ValueError
        for item in criteria.values():
            if item["status"] not in STATUSES or type(item["blocking"]) is not bool:
                raise ValueError
            unavailable += int(item["status"] == "unavailable")
        key = name.casefold()
        rows[key] = {**entry, "name": names[key]}
    meta = {
        "context": context((folder / "context.json").read_bytes()),
        "unavailable": unavailable,
        "private": private_counts(data["private"]),
        "ledger": report["ledger"],
        "inventory": report["inventory"],
        "revisions_sha256": report["revisions"]["sha256"],
    }
    return rows, meta


def compare(before: Path, after: Path) -> dict[str, Any]:
    standard = load_standard(CATALOG)
    a, left = observation(before, standard)
    b, right = observation(after, standard)
    changes: dict[str, list[dict[str, Any]]] = {
        key: [] for key in ("revisions", "tiers", "outcomes", "blocking")
    }
    for key in sorted(a.keys() & b.keys()):
        old, new = a[key], b[key]
        name = new["name"]
        if (old["commit"], old["default_branch"]) != (new["commit"], new["default_branch"]):
            changes["revisions"].append(
                {
                    "repository": name,
                    "before": old["commit"],
                    "after": new["commit"],
                    "branch_changed": old["default_branch"] != new["default_branch"],
                }
            )
        if old["tier"] != new["tier"]:
            changes["tiers"].append(
                {"repository": name, "before": old["tier"], "after": new["tier"]}
            )
        for code in sorted(standard.criteria_by_id):
            for field, group in (("status", "outcomes"), ("blocking", "blocking")):
                x, y = old["criteria"][code][field], new["criteria"][code][field]
                if x != y:
                    changes[group].append(
                        {"repository": name, "criterion": code, "before": x, "after": y}
                    )
    return {
        "schema": "aii-readiness-comparison/v1",
        "catalog_sha256": hashlib.sha256(CATALOG.read_bytes()).hexdigest(),
        "before": left,
        "after": right,
        "context_changes": sorted(k for k in FIELDS if left["context"][k] != right["context"][k]),
        "unknown_context": sorted(
            k for k in FIELDS if None in (left["context"][k], right["context"][k])
        ),
        "added": [b[k]["name"] for k in sorted(b.keys() - a.keys())],
        "departed_count": len(a.keys() - b.keys()),
        **changes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.before, args.after)
    except (
        AttributeError,
        ConfigError,
        KeyError,
        OSError,
        ReconciliationError,
        TypeError,
        ValueError,
        RecursionError,
    ):
        print(
            "Invalid public observation or incompatible criteria. Check inputs locally.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
