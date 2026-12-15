"""Read the real CLI without starting a workflow or a project executable."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

COMMAND = Path(__file__).resolve().parents[1] / "scripts/review_companion.py"
SHA = "a" * 40
LOG = b"Ran 36 tests in 2.34s\n\nOK (skipped=2)\n"
REPO = "ActiveInferenceInstitute/gnn-models"


def check(folder, log=LOG, expected=0, **changes):
    digest = hashlib.sha256(LOG).hexdigest()
    run = {
        "repository": REPO,
        "revision": SHA,
        "python": "3.14.10",
        "command": "./run.sh check",
        "platform": "darwin",
        "exit": 0,
        "log_sha256": digest,
        "complete": True,
        **changes,
    }
    report = {
        "repos": {
            run["repository"]: {
                "commit": SHA,
                "criteria": {"CORE-CI-ON": {"status": "fail", "evidence": "private path"}},
            }
        }
    }
    for name, data in (("readiness", report), ("receipt", run)):
        (folder / name).write_text(json.dumps(data))
    (folder / "log").write_bytes(log)
    r = subprocess.run(
        [
            sys.executable,
            COMMAND,
            "--revision",
            SHA,
            folder / "readiness",
            folder / "receipt",
            folder / "log",
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert r.returncode == expected, r.stderr
    assert "private path" not in r.stderr + r.stdout
    if expected:
        assert not r.stdout and "cannot verify" in r.stderr
        return None
    return json.loads(r.stdout)


def test_skips_and_unobserved_hosted_status(tmp_path):
    result = check(tmp_path)
    assert result["tests"] == 36 and result["skipped"] == 2
    assert result["hosted"] == "unobserved"
    assert result["ci_criteria"] == {"CORE-CI-ON": "fail"}
    assert result["scope"] == "local-run"


@pytest.mark.parametrize(
    "values",
    [
        {"command": "./unrelated.sh"},
        {"revision": "b" * 40},
        {"complete": False},
        {"complete": 1},
        {"exit": 127},
        {"exit": False},
        {"log_sha256": "a" * 64},
        {"python": "3.10.1"},
        {"log": LOG + b"FAILED\n"},
        {"repository": "private path"},
        {"platform": "private path"},
    ],
)
def test_refuse_unbound_or_incomplete_runs(tmp_path, values):
    check(tmp_path, expected=2, **values)


@pytest.mark.parametrize(
    "text",
    [
        b"",
        b"OK",
        b"Ran 1 test in 0.1s\nOK",
        LOG + LOG,
        b"ImportError: absent",
        b"Ran 2 tests in 1.1s\nOK (skipped=2)",
    ],
)
def test_matching_digest_alone_is_insufficient(tmp_path, text):
    check(tmp_path, log=text, log_sha256=hashlib.sha256(text).hexdigest(), expected=2)


def test_pytest_and_linux(tmp_path):
    log = b"==================== 1526 passed in 25.80s ====================\nGate passed."
    result = check(
        tmp_path,
        log=log,
        log_sha256=hashlib.sha256(log).hexdigest(),
        command="bash scripts/gate.sh",
        repository="ActiveInferenceInstitute/gnn-categorical",
        platform="linux",
    )
    assert result["tests"] == 1526


def test_partial_run_with_its_own_digest(tmp_path):
    data = b"Ran 1 test in 0.1s\nOK"
    check(tmp_path, expected=2, log=data, log_sha256=hashlib.sha256(data).hexdigest())
