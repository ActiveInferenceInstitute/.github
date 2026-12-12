#!/usr/bin/env python3
"""Compare a readiness ledger with an explicit public GitHub inventory."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from build_public_ledger import LEDGER_SCHEMA

PUBLIC_REPO = re.compile(r"ActiveInferenceInstitute/[A-Za-z0-9_.-]+", re.IGNORECASE)


class ReconciliationError(Exception):
    """The inventory or ledger cannot be compared safely."""


def reconcile(ledger: bytes, inventory: bytes) -> dict[str, Any]:
    """Report membership and inventory identity without publishing unverified names."""
    records = json.loads(inventory)
    if not isinstance(records, list) or not records:
        raise ReconciliationError("the repository inventory must be a nonempty JSON array")

    public: dict[str, tuple[str, bool]] = {}
    for row in records:
        if not isinstance(row, dict):
            raise ReconciliationError(
                "the inventory must contain public Institute repository records"
            )
        name = row.get("full_name")
        archived = row.get("archived")
        if (
            not isinstance(name, str)
            or not PUBLIC_REPO.fullmatch(name)
            or not isinstance(archived, bool)
            or row.get("private") is not False
            or row.get("visibility") != "public"
        ):
            raise ReconciliationError(
                "the inventory must contain public Institute repository records"
            )
        key = name.casefold()
        if key in public:
            raise ReconciliationError("the inventory contains duplicate repository identities")
        public[key] = (name, archived)

    document = json.loads(ledger)
    if not isinstance(document, dict) or document.get("schema") != LEDGER_SCHEMA:
        raise ReconciliationError("expected an aii-readiness-ledger/v1 document")
    published = document.get("public")
    if not isinstance(published, dict):
        raise ReconciliationError("the ledger is missing its public section")
    repos = published.get("repos")
    count = published.get("count")
    if not isinstance(repos, dict) or type(count) is not int or count != len(repos):
        raise ReconciliationError("the ledger public repository count does not match its entries")
    keys = {name.casefold() for name in repos}
    if len(keys) != len(repos):
        raise ReconciliationError("the ledger contains duplicate repository identities")

    ordered_inventory = [public[key] for key in sorted(public)]
    inventory_content = json.dumps(ordered_inventory, separators=(",", ":")).encode()
    active = {key for key, (_, archived) in public.items() if not archived}
    archived = public.keys() - active
    return {
        "schema": "aii-public-ledger-reconciliation/v1",
        "inventory": {
            "sha256": hashlib.sha256(inventory_content).hexdigest(),
            "active_count": len(active),
            "archived_count": len(archived),
        },
        "ledger": {
            "sha256": hashlib.sha256(ledger).hexdigest(),
            "public_count": len(repos),
        },
        "coverage": {
            "active_present_count": len(active & keys),
            "active_missing": [public[key][0] for key in sorted(active - keys)],
            "archived_present": [public[key][0] for key in sorted(archived & keys)],
            "outside_public_inventory_count": len(keys - public.keys()),
        },
    }


def main(argv: list[str] | None = None) -> int:
    default_ledger = Path(__file__).resolve().parents[1] / "standards" / "public-ledger.json"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory", type=Path, required=True, help="public GitHub inventory JSON"
    )
    parser.add_argument(
        "--ledger", type=Path, default=default_ledger, help="ledger JSON to compare"
    )
    parser.add_argument(
        "--check", action="store_true", help="exit 1 unless ledger membership matches active public"
    )
    args = parser.parse_args(argv)

    try:
        report = reconcile(args.ledger.read_bytes(), args.inventory.read_bytes())
    except OSError, UnicodeError, json.JSONDecodeError:
        print("error: could not read the ledger or inventory JSON", file=sys.stderr)
        return 2
    except ReconciliationError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2, sort_keys=True))
    coverage = report["coverage"]
    if args.check and (
        coverage["active_missing"]
        or coverage["archived_present"]
        or coverage["outside_public_inventory_count"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
