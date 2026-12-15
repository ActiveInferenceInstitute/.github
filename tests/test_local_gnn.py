"""Synthetic execution and status fields model consistency, never authorization."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/review_local_gnn.py"
REPO = "ActiveInferenceInstitute/active_fractal_rabbit"
HEAD = "1" * 40
PIN = "2" * 40
SUMMARY = "=== test session starts ===\ncollected 2 items\n=== 2 passed in 0.42s ==="
RUN = (
    SUMMARY + "\ngnn conformance: 222222222222 validated 2 spec(s)"
    " with zero pointer findings and zero skips"
)
STATUS = "gnn conformance (local)"


@pytest.fixture
def records(tmp_path: Path) -> Path:
    execution = {
        "payload": {
            "classification": "test",
            "outcome": "SUCCEEDED",
            "source_unchanged": True,
            "returncode": 0,
            "binding": {"source": REPO, "revision": HEAD},
            "descendants": {"sample_errors": 0, "remaining": []},
        }
    }
    path = tmp_path / "execution.json"
    path.write_text(json.dumps(execution))
    prefix = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    result = {
        "repository": {"full_name": REPO},
        "sha": HEAD,
        "statuses": [
            {
                "context": STATUS,
                "state": "success",
                "description": "Local pinned GNN checks passed. Receipt SHA-256 " + prefix,
            }
        ],
    }
    (tmp_path / "status.json").write_text(json.dumps(result))
    (tmp_path / "gate.log").write_text(RUN)
    return tmp_path


def run(root, expected, *, standalone=False, repo=REPO, junit=False):
    args = [
        sys.executable,
        str(SCRIPT),
        "--repository",
        repo,
        "--head",
        HEAD,
        "--pin",
        PIN,
        "--log",
        str(root / "gate.log"),
    ]
    if junit:
        args.extend(["--junit", str(root / "tests.xml")])
    if not standalone:
        args.extend(
            ["--execution", str(root / "execution.json"), "--status", str(root / "status.json")]
        )
    p = subprocess.run(args, capture_output=True, text=True, check=False)
    assert p.returncode == expected, (p.stdout, p.stderr)
    assert str(root) not in p.stdout + p.stderr and "sensitive" not in p.stdout + p.stderr
    return json.loads(p.stdout)


def test_distinguish_checks_from_publication(records):
    assert run(records, 3, standalone=True)["missing"] == ["execution", "status"]
    result = run(records, 0)
    assert result["tests"] == 2 and result["review"] == "consistent"
    assert (
        result["execution_sha256"]
        == hashlib.sha256((records / "execution.json").read_bytes()).hexdigest()
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_unchanged", False),
        ("source_unchanged", 1),
        ("classification", "build"),
        ("returncode", False),
        ("returncode", 2),
        ("outcome", "FAILED"),
        ("binding.revision", "0" * 40),
        ("binding.source", "other"),
        ("descendants.sample_errors", 1),
        ("descendants.sample_errors", False),
        ("descendants.remaining", [1]),
    ],
)
def test_inconsistent_execution(records, field, value):
    file = records / "execution.json"
    data = json.loads(file.read_text())
    target = data["payload"]
    *scope, key = field.split(".")
    if scope:
        target = target[scope[0]]
    target[key] = value
    file.write_text(json.dumps(data))
    assert "execution" in run(records, 1)["mismatches"]


def test_status_from_another_repository_conflicts_even_at_same_commit(records):
    path = records / "status.json"
    status = json.loads(path.read_text())
    status["repository"]["full_name"] = "fork/active_fractal_rabbit"
    path.write_text(json.dumps(status))
    assert run(records, 1)["mismatches"] == ["status"]


@pytest.mark.parametrize("scope", [None, {}, {"full_name": 123}, {"full_name": ""}])
def test_malformed_status_repository_is_invalid(records, scope):
    path = records / "status.json"
    status = json.loads(path.read_text())
    status["repository"] = scope
    path.write_text(json.dumps(status))
    assert run(records, 2) == {"review": "invalid"}


def test_status_without_repository_is_invalid(records):
    path = records / "status.json"
    status = json.loads(path.read_text())
    del status["repository"]
    path.write_text(json.dumps(status))
    assert run(records, 2) == {"review": "invalid"}


@pytest.mark.parametrize("change", ["head", "twice", "state", "description", "hosted", "missing"])
def test_status_is_specific_to_one_commit_and_receipt(records, change):
    path = records / "status.json"
    status = json.loads(path.read_text())
    entry = status["statuses"][0]
    if change == "head":
        status["sha"] = "3" * 40
    if change == "twice":
        status["statuses"].append(entry)
    if change == "state":
        entry["state"] = "failure"
    if change == "description":
        entry["description"] += "0"
    if change == "hosted":
        entry["context"] = "gnn conformance (pinned)"
    if change == "missing":
        status["statuses"] = []
    path.write_text(json.dumps(status))
    result = run(records, 3 if change in {"hosted", "missing"} else 1)
    assert "status" in result["mismatches"] + result["missing"]


@pytest.mark.parametrize(
    "message",
    [
        RUN.replace("collected 2", "collected 3"),
        RUN.replace("2 passed", "0 passed"),
        RUN + "\n" + RUN,
        RUN.replace("2 passed", "2 passed, 1 skipped"),
        RUN.replace("2 passed", "1 failed, 2 passed"),
        RUN + "\nfailed",
        RUN.replace("222222222222", "444444444444"),
        "sensitive",
        "",
    ],
)
def test_test_summary_is_strict(records, message):
    (records / "gate.log").write_text(message)
    assert "log" in run(records, 1)["mismatches"]


def test_parser_commit_is_visible_in_skillference_log(records):
    repo = "ActiveInferenceInstitute/Active_Skillference"
    model = {
        "pin": {
            "commit": PIN,
            "repository": "ActiveInferenceInstitute/Generalized_Notation_Notation",
        }
    }
    path = records / "gate.log"
    path.write_text(json.dumps(model, indent=2) + "\n" + SUMMARY)
    assert run(records, 3, standalone=True, repo=repo)["tests"] == 2
    path.write_text(path.read_text().replace(PIN, "a" * 40))
    assert run(records, 1, standalone=True, repo=repo)["mismatches"] == ["log"]


def test_duplicate_fields_are_invalid(records):
    (records / "execution.json").write_text('{"payload":1,"payload":"sensitive"}')
    assert run(records, 2)["review"] == "invalid"


JUNIT = (
    '<testsuites name="pytest tests">'
    '<testsuite tests="2" failures="0" skipped="0" errors="0" hostname="sensitive">'
    '<testcase classname="tests.test_gnn_spec" name="test_first"/>'
    '<testcase classname="tests.test_gnn_spec" name="test_second"/>'
    "</testsuite></testsuites>"
)


def test_junit_cannot_substitute_for_publication(records):
    (records / "tests.xml").write_text(JUNIT)
    standalone = run(records, 3, standalone=True, junit=True)
    assert standalone["missing"] == ["execution", "status"]
    assert standalone["junit_sha256"] == hashlib.sha256(JUNIT.encode()).hexdigest()
    assert run(records, 0, junit=True)["review"] == "consistent"
    assert "junit_sha256" not in run(records, 0)


@pytest.mark.parametrize(
    "report",
    [
        JUNIT.replace('tests="2"', 'tests="0"'),
        JUNIT.replace('tests="2"', 'tests="3"'),
        JUNIT.replace('errors="0"', 'errors="1"'),
        JUNIT.replace('tests="2"', 'tests="2" status="failed"'),
        JUNIT.replace("/>", ">skipped</testcase>", 1),
        JUNIT.replace('failures="0"', 'failures="1"'),
        JUNIT.replace('skipped="0"', 'skipped="1"'),
        JUNIT.replace('skipped="0"', ""),
        JUNIT.replace("<testsuites ", '<testsuites skipped="1" '),
        JUNIT.replace("/>", "><failure/></testcase>", 1),
        JUNIT.replace("/>", "><error/></testcase>", 1),
        JUNIT.replace("/>", "><skipped/></testcase>", 1),
        JUNIT.replace("/>", ' status="skipped"/>', 1),
        JUNIT.replace("test_first", "test_second"),
        JUNIT.replace("test_first", ""),
        JUNIT.replace("tests.test_gnn_spec", "tests.test_gnn_conformance"),
        JUNIT.replace("</testsuites>", "<testsuite/></testsuites>"),
    ],
)
def test_junit_disagreement_overrides_otherwise_matching_inputs(records, report):
    (records / "tests.xml").write_text(report)
    assert run(records, 1, junit=True)["mismatches"] == ["junit"]


@pytest.mark.parametrize("report", ["", "<xml", "<!DOCTYPE testsuites>" + JUNIT, "\0" + JUNIT])
def test_junit_unreadable_or_unsupported_xml_is_invalid(records, report):
    (records / "tests.xml").write_text(report)
    assert run(records, 2, junit=True) == {"review": "invalid"}


def test_skillference_xml_compares_the_expected_module(records):
    repo = "ActiveInferenceInstitute/Active_Skillference"
    pin = {"commit": PIN, "repository": "ActiveInferenceInstitute/Generalized_Notation_Notation"}
    (records / "gate.log").write_text(json.dumps({"pin": pin}) + "\n" + SUMMARY)
    check = records / "tests.xml"
    check.write_text(JUNIT)
    assert run(records, 1, standalone=True, repo=repo, junit=True)["mismatches"] == ["junit"]
    check.write_text(JUNIT.replace("test_gnn_spec", "test_gnn_conformance"))
    assert run(records, 3, standalone=True, repo=repo, junit=True)["tests"] == 2
