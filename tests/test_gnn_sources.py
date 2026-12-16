"""Compare retained parser logs with the declared Git objects, offline."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/review_local_gnn.py"
ORG = "ActiveInferenceInstitute/"
RABBIT = ORG + "active_fractal_rabbit"
SKILLS = ORG + "Active_Skillference"
UPSTREAM = ORG + "Generalized_Notation_Notation"
PIN = "1234567890ab" + "c" * 28
SPEC = "gnn/discrete_active_inference_agent.gnn.md"
MODEL = b"model bytes\n"
SESSION = "=== test session starts ===\ncollected 1 item\n=== 1 passed in 0.1s ==="
RABBIT_LOG = f"""importer: private-path
  pin: .github/gnn-pin.json -> v6.0.0 @ {PIN[:10]} (schema gnn-importer-pin/v1)
  specs: 2
  pointer: .github/GNN.md -> ok
  verdict: ok
{SESSION}
gnn conformance: {PIN[:12]} validated 2 spec(s) with zero pointer findings and zero skips"""


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


@pytest.fixture
def source(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / ".github").mkdir()
    (tmp_path / "gnn").mkdir()
    common = {"schema": "gnn-importer-pin/v1", "tag": "v6.0.0"}
    rabbit = {
        **common,
        "upstream_repository": f"https://github.com/{UPSTREAM}.git",
        "revision": PIN,
        "spec_files": ["models/one.gnn.md", "models/two.gnn.md"],
    }
    skills = {**common, "repository": UPSTREAM, "commit": PIN}
    (tmp_path / ".github/gnn-pin.json").write_text(json.dumps(rabbit))
    (tmp_path / "gnn/upstream.json").write_text(json.dumps(skills))
    (tmp_path / SPEC).write_bytes(MODEL)
    git(tmp_path, "add", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-q",
        "--no-gpg-sign",
        "-m",
        "Parser inputs",
    )
    return tmp_path


def compare(root, repo, log, *, exit_code, head=None, pin=PIN):
    path = root / "input.log"
    path.write_text(log)
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--repository",
            repo,
            "--head",
            head or git(root, "rev-parse", "HEAD"),
            "--pin",
            pin,
            "--source",
            str(root),
            "--log",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == exit_code, (result.stdout, result.stderr)
    assert (
        not result.stderr and str(root) not in result.stdout and "private-path" not in result.stdout
    )
    return json.loads(result.stdout)


def skills_log(**fields):
    receipt = {
        "pin": {"tag": "v6.0.0", "commit": PIN, "repository": UPSTREAM},
        "spec": SPEC,
        "spec_sha256": hashlib.sha256(MODEL).hexdigest(),
        "model_kind": "discrete",
        "dimensions": {"num_states": 2, "num_observations": 2, "num_actions": 2},
        "checks": ["dimensions", "sensor"],
        **fields,
    }
    return json.dumps(receipt) + "\n" + SESSION


def test_review_uses_committed_inputs_and_still_requires_execution_and_publication(source):
    pin = source / "gnn/upstream.json"
    digest = hashlib.sha256(pin.read_bytes()).hexdigest()
    pin.write_text("uncommitted")
    (source / SPEC).write_bytes(b"uncommitted")
    result = compare(source, SKILLS, skills_log(), exit_code=3)
    assert result["pin_sha256"] == digest
    assert result["spec_sha256"] == hashlib.sha256(MODEL).hexdigest()
    assert result["missing"] == ["execution", "status"]
    rabbit = compare(source, RABBIT, RABBIT_LOG, exit_code=3)
    assert rabbit["spec_count"] == 2 and rabbit["missing"] == result["missing"]


@pytest.mark.parametrize(
    "fields",
    [
        {"spec": "gnn/other.gnn.md"},
        {"spec_sha256": "0" * 64},
        {"pin": {"repository": UPSTREAM, "commit": PIN, "tag": "v1"}},
        {"model_kind": "continuous"},
        {"dimensions": {"num_states": True, "num_observations": 2, "num_actions": 2}},
        {"dimensions": {"num_states": 3, "num_observations": 2, "num_actions": 2}},
        {"dimensions": {"num_states": 2.0, "num_observations": 2, "num_actions": 2}},
        {"checks": []},
        {"checks": ["one", "one"]},
        {"checks": [" "]},
    ],
)
def test_reject_skillference_disagreement(source, fields):
    result = compare(source, SKILLS, skills_log(**fields), exit_code=1)
    assert result["mismatches"] == ["source"]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("verdict: ok", "verdict: FAILED"),
        ("pointer: .github/GNN.md -> ok", "pointer: .github/GNN.md -> FAILED"),
        ("v6.0.0", "v9.0.0"),
        (PIN[:10] + " (schema", "0" * 10 + " (schema"),
        ("specs: 2", "specs: 1"),
        ("validated 2", "validated 3"),
        ("specs: 2", "specs: 1\n  specs: 2"),
        ("verdict: ok", "verdict: FAILED\n  verdict: ok"),
    ],
)
def test_reject_rabbit_disagreement(source, old, new):
    result = compare(source, RABBIT, RABBIT_LOG.replace(old, new), exit_code=1)
    assert result["mismatches"] == ["source"]


def test_full_rabbit_pin_is_checked_beyond_the_logged_prefix(source):
    other = PIN[:12] + "0" * 28
    result = compare(source, RABBIT, RABBIT_LOG, pin=other, exit_code=1)
    assert result["mismatches"] == ["source"]


def test_unavailable_commit_or_non_commit_cannot_supply_sources(source):
    for head in ("d" * 40, git(source, "rev-parse", "HEAD^{tree}")):
        result = compare(source, RABBIT, RABBIT_LOG, head=head, exit_code=2)
        assert result == {"review": "invalid"}
