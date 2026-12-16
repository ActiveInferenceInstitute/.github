"""Compare local GNN logs, execution metadata and a captured status. Read only."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

RABBIT = "ActiveInferenceInstitute/active_fractal_rabbit"
SKILLS = "ActiveInferenceInstitute/Active_Skillference"
UPSTREAM = "ActiveInferenceInstitute/Generalized_Notation_Notation"
CONTEXT = "gnn conformance (local)"
LIMIT = 8 * 1024 * 1024


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def invalid(_: str) -> None:
    raise ValueError


def read(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        value = stream.read(LIMIT + 1)
    if len(value) > LIMIT:
        raise ValueError
    return value


def record(data: bytes) -> dict[str, Any]:
    result = json.loads(data.decode(), object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(result, dict):
        raise TypeError
    return result


def passed_tests(data: bytes, repo: str, pin: str) -> int:
    """Accept one complete pytest session with just a positive pass count."""
    log = data.decode().strip()
    if repo == RABBIT:
        log, _, end = log.rpartition("\n")
        if not re.fullmatch(
            rf"gnn conformance: {pin[:12]} validated [1-9][0-9]* spec\(s\) "
            "with zero pointer findings and zero skips",
            end,
        ):
            return 0
    else:
        # Skillference extracts its source from a Git archive. A newer checkout
        # can contain the correct object, so read the result's actual revision.
        result, rest = json.JSONDecoder(
            object_pairs_hook=unique, parse_constant=invalid
        ).raw_decode(log)
        info = result["pin"]
        if info["commit"] != pin or info["repository"] != UPSTREAM:
            return 0
        log = log[rest:].strip()
    collected = re.findall(r"^collected ([1-9][0-9]*) items?$", log, re.MULTILINE)
    if log.count("test session starts") != 1 or len(collected) != 1:
        return 0
    match = re.fullmatch(
        r"=+ ([1-9][0-9]*) passed in [0-9]+(?:\.[0-9]+)?s(?: \([0-9:]+\))? =+",
        log.rpartition("\n")[2],
    )
    return int(match[1]) if match and match[1] == collected[0] else 0


def source_agrees(
    root: Path, head: str, repo: str, pin: str, log: bytes, hashes: dict[str, Any]
) -> bool:
    """Inspect the requested commit without executing code or reading its working tree."""

    def git(*args: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(root), *args],
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            timeout=15,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )

    def blob(name: str) -> bytes:
        entry = git("ls-tree", "-z", head, "--", name)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError
        ref = f"{head}:{name}"
        if int(git("cat-file", "-s", ref)) > LIMIT:
            raise ValueError
        return git("cat-file", "blob", ref)

    if git("cat-file", "-t", head) != b"commit\n":
        raise ValueError
    raw = blob(".github/gnn-pin.json" if repo == RABBIT else "gnn/upstream.json")
    hashes["pin_sha256"] = hashlib.sha256(raw).hexdigest()
    declared = record(raw)
    tag = declared["tag"]
    if not isinstance(tag, str) or not tag.strip() or declared["schema"] != "gnn-importer-pin/v1":
        return False
    text = log.decode().strip()
    if repo == RABBIT:
        files = declared["spec_files"]
        if not (
            isinstance(files, list)
            and files
            and all(isinstance(f, str) and f.strip() for f in files)
            and len(set(files)) == len(files)
        ):
            return False
        count = len(files)
        hashes["spec_count"] = count
        expected = [
            f"pin: .github/gnn-pin.json -> {tag} @ {pin[:10]} (schema gnn-importer-pin/v1)",
            f"specs: {count}",
            "pointer: .github/GNN.md -> ok",
            "verdict: ok",
            (
                f"gnn conformance: {pin[:12]} validated {count} spec(s) "
                "with zero pointer findings and zero skips"
            ),
        ]
        fields = ("pin:", "specs:", "pointer:", "verdict:", "gnn conformance:")
        observed = [line.strip() for line in text.splitlines() if line.strip().startswith(fields)]
        return bool(
            declared["revision"] == pin
            and declared["upstream_repository"] == f"https://github.com/{UPSTREAM}.git"
            and observed == expected
        )

    name = "gnn/discrete_active_inference_agent.gnn.md"
    hashes["spec_sha256"] = hashlib.sha256(blob(name)).hexdigest()
    result, _ = json.JSONDecoder(object_pairs_hook=unique, parse_constant=invalid).raw_decode(text)
    dimensions = result.get("dimensions")
    checks = result.get("checks")
    return bool(
        declared["repository"] == UPSTREAM
        and declared["commit"] == pin
        and result["pin"].get("tag") == tag
        and result.get("spec") == name
        and result.get("spec_sha256") == hashes["spec_sha256"]
        and result.get("model_kind") == "discrete"
        and isinstance(dimensions, dict)
        and set(dimensions) == {"num_states", "num_observations", "num_actions"}
        and all(type(x) is int and x == 2 for x in dimensions.values())
        and isinstance(checks, list)
        and checks
        and all(isinstance(check, str) and check.strip() for check in checks)
        and len(set(checks)) == len(checks)
    )


def junit_agrees(data: bytes, repo: str, count: int) -> bool:
    """Compare the single-suite pytest XML used by the two parser checks."""
    text = data.decode("utf-8")
    if "<!DOCTYPE" in text or "\0" in text:
        raise ValueError
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError from error
    if root.tag != "testsuites" or len(root) != 1 or root[0].tag != "testsuite":
        return False
    suite = root[0]
    if count <= 0 or len(suite) != count:
        return False
    counts = {"tests": str(count), "failures": "0", "errors": "0", "skipped": "0"}
    metadata = {"name", "time", "timestamp", "hostname"}
    if any(set(node.attrib) - metadata - counts.keys() for node in (root, suite)):
        return False
    if any((node.text or "").strip() or (node.tail or "").strip() for node in root.iter()):
        return False
    for field, expected in counts.items():
        if suite.get(field) != expected or root.get(field, expected) != expected:
            return False
    module = "tests.test_gnn_spec" if repo == RABBIT else "tests.test_gnn_conformance"
    names = set()
    for case in suite:
        name = case.get("name", "")
        if (
            case.tag != "testcase"
            or len(case)
            or set(case.attrib) - {"classname", "name", "time"}
            or case.get("classname") != module
            or not name.startswith("test_")
            or name in names
        ):
            return False
        names.add(name)
    return True


def zero(value: object) -> bool:
    return type(value) is int and value == 0


def execution_agrees(data: bytes, repo: str, head: str) -> bool:
    payload = record(data)["payload"]
    binding = payload["binding"]
    descendants = payload["descendants"]
    return bool(
        payload["classification"] == "test"
        and payload["outcome"] == "SUCCEEDED"
        and payload["source_unchanged"] is True
        and zero(payload["returncode"])
        and binding["source"] == repo
        and binding["revision"] == head
        and zero(descendants["sample_errors"])
        and descendants["remaining"] == []
    )


def review(args: argparse.Namespace) -> dict[str, Any]:
    if not all(re.fullmatch("[a-f0-9]{40}", s) for s in (args.head, args.pin)):
        raise ValueError
    missing = []
    mismatches = []
    log = read(args.log)
    count = passed_tests(log, args.repository, args.pin)
    if not count:
        mismatches.append("log")
    extra: dict[str, Any] = {}
    if args.source is not None and not source_agrees(
        args.source, args.head, args.repository, args.pin, log, extra
    ):
        mismatches.append("source")
    if args.junit is not None:
        xml = read(args.junit)
        extra["junit_sha256"] = hashlib.sha256(xml).hexdigest()
        if not junit_agrees(xml, args.repository, count):
            mismatches.append("junit")
    digest = None
    if args.execution is None:
        missing.append("execution")
    else:
        raw = read(args.execution)
        digest = hashlib.sha256(raw).hexdigest()
        if not execution_agrees(raw, args.repository, args.head):
            mismatches.append("execution")
    status_digest = None
    if args.status is None:
        missing.append("status")
    else:
        raw = read(args.status)
        status_digest = hashlib.sha256(raw).hexdigest()
        snapshot = record(raw)
        scope = snapshot["repository"]["full_name"]
        statuses = snapshot["statuses"]
        if not isinstance(scope, str) or not scope or not isinstance(statuses, list):
            raise ValueError
        local = [row for row in statuses if row["context"] == CONTEXT]
        if scope != args.repository or snapshot["sha"] != args.head or len(local) > 1:
            mismatches.append("status")
        elif not local:
            missing.append("status")
        elif local[0]["state"] != "success" or (
            digest is not None
            and local[0]["description"]
            != "Local pinned GNN checks passed. Receipt SHA-256 " + digest[:16]
        ):
            mismatches.append("status")
    return {
        "schema": "aii-gnn-consistency/v1",
        "repository": args.repository,
        "head": args.head,
        "pin": args.pin,
        "log_sha256": hashlib.sha256(log).hexdigest(),
        **extra,
        "tests": count,
        "execution_sha256": digest,
        "status_sha256": status_digest,
        "missing": missing,
        "mismatches": mismatches,
        "review": "mismatch" if mismatches else "incomplete" if missing else "consistent",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", choices=[RABBIT, SKILLS], required=True)
    parser.add_argument("--head", required=True, help="current PR commit")
    parser.add_argument("--pin", required=True, help="parser commit declared by the PR")
    parser.add_argument("--log", required=True, type=Path, help="combined output of the GNN arm")
    parser.add_argument("--source", type=Path, help="local Git repository containing the PR commit")
    parser.add_argument("--junit", type=Path, help="optional pytest XML for this parser suite")
    parser.add_argument("--execution", type=Path, help="governed exit.json from the same run")
    parser.add_argument("--status", type=Path, help="captured GitHub combined commit status")
    args = parser.parse_args()
    try:
        result = review(args)
    except ValueError, TypeError, KeyError, OSError, RecursionError, subprocess.SubprocessError:
        result = {"review": "invalid"}
    print(json.dumps(result, sort_keys=True, indent=2))
    return {"consistent": 0, "mismatch": 1, "invalid": 2, "incomplete": 3}[result["review"]]


if __name__ == "__main__":
    raise SystemExit(main())
