"""Report one recorded local GNN suite alongside its original readiness findings."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

from build_public_ledger import STATUSES
from check_readiness import ConfigError, load_standard
from review_local_gnn import read, record

OWNER = "ActiveInferenceInstitute/"
COMMANDS = {
    "gnn-models": "./run.sh check",
    "gnn-execute": "./run.sh",
    "gnn-router": "./run.sh",
    "gnn-orchestrate": "./run.sh",
    "gnn-viz": "./run.sh",
    "gnn-connector": "./run.sh all",
    "gnn-categorical": "bash scripts/gate.sh",
}
LINUX = {"gnn-execute", "gnn-router", "gnn-orchestrate", "gnn-viz"}
UNIT = re.compile(
    r"^Ran ([1-9][0-9]*) tests? in [0-9.]+s\s+OK(?: \(skipped=([0-9]+)\))?$",
    re.MULTILINE,
)
PYTEST = re.compile(
    r"^(?:=+ )?([1-9][0-9]*) passed(?:, ([0-9]+) skipped)?"
    r"(?:, [0-9]+ warnings?)? in [0-9.]+s(?: \([0-9:]+\))?(?: =+)?$",
    re.MULTILINE,
)


def minimum_suite(name: str) -> int:
    """Floor at the first reviewed suite. Review contractions explicitly."""
    return {
        "gnn-models": 36,
        "gnn-router": 25,
        "gnn-orchestrate": 46,
        "gnn-execute": 25,
        "gnn-viz": 29,
        "gnn-connector": 26,
        "gnn-categorical": 1400,
    }[name]


def counts(name: str, log: bytes) -> tuple[int, int]:
    text = log.decode()
    if re.search(
        r"^(?:FAILED|ERROR|Traceback|ModuleNotFoundError|ImportError)\b",
        text,
        re.MULTILINE,
    ):
        raise ValueError
    pytest = name in ("gnn-categorical", "gnn-connector")
    if (UNIT if pytest else PYTEST).search(text):
        raise ValueError
    [(total, skips)] = (PYTEST if pytest else UNIT).findall(text)
    skipped = int(skips or 0)
    tests = int(total) + (skipped if pytest else 0)
    if skipped >= tests or tests < minimum_suite(name):
        raise ValueError
    return tests, skipped


def review(
    revision: str, report: dict[str, Any], run: dict[str, Any], log: bytes
) -> dict[str, Any]:
    repo = run["repository"]
    name = repo.removeprefix(OWNER)
    if name not in COMMANDS or repo != OWNER + name:
        raise ValueError
    entry = report["repos"][repo]
    if (
        not re.fullmatch("[a-f0-9]{40}", revision)
        or run["revision"] != revision
        or entry["commit"] != revision
    ):
        raise ValueError
    if run["complete"] is not True or type(run["exit"]) is not int or run["exit"] != 0:
        raise ValueError
    digest = hashlib.sha256(log).hexdigest()
    if run["command"] != COMMANDS[name] or run["log_sha256"] != digest:
        raise ValueError
    if run["platform"] not in ("linux", "darwin") or (name in LINUX and run["platform"] != "linux"):
        raise ValueError
    minor = {"gnn-connector": "1[234]", "gnn-categorical": "14"}.get(name, "1[45]")
    if not re.fullmatch(rf"3\.{minor}\.[0-9]+", run["python"]):
        raise ValueError
    standard = load_standard(Path(__file__).resolve().parents[1] / "standards/tiers.yaml")
    ci = {
        k: v["status"]
        for k, v in entry["criteria"].items()
        if k in standard.criteria_by_id and (k.startswith("CORE-CI-") or k.endswith("-CI"))
    }
    if "CORE-CI-ON" not in ci or any(status not in STATUSES for status in ci.values()):
        raise ValueError
    total, skipped = counts(name, log)
    return {
        "schema": "aii-companion-review/v1",
        "scope": "local-run",
        "repository": repo,
        "revision": revision,
        "command": COMMANDS[name],
        "python": run["python"],
        "platform": run["platform"],
        "tests": total,
        "skipped": skipped,
        "log_sha256": digest,
        "ci_criteria": ci,
        "hosted": "unobserved",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    for name in ["readiness", "receipt", "log"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        result = review(
            args.revision, record(read(args.readiness)), record(read(args.receipt)), read(args.log)
        )
    except ValueError, TypeError, AttributeError, ConfigError, OSError, KeyError, RecursionError:
        print("cannot verify recorded companion run", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
