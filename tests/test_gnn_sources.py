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
    (tmp_path / "models").mkdir()
    for name in rabbit["spec_files"]:
        (tmp_path / name).write_text(name)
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


def compare(root, repo, log, *, exit_code, head=None, pin=PIN, options=()):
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
            *options,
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


@pytest.fixture
def native_rabbit(source):
    xml = source / "gnn-pytest.xml"
    xml.write_text(
        '<testsuites><testsuite tests="1" failures="0" skipped="0" errors="0">'
        '<testcase name="test_model" classname="tests.test_gnn_spec"/>'
        "</testsuite></testsuites>"
    )
    receipt = source / "gnn-result.json"
    receipt.write_text(
        json.dumps(
            {
                "source_head": git(source, "rev-parse", "HEAD"),
                "parser_head": PIN,
                "pin_sha256": hashlib.sha256(
                    (source / ".github/gnn-pin.json").read_bytes()
                ).hexdigest(),
                "report_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
                "tests": 1,
                "specifications": 2,
                "skipped": 0,
            }
        )
    )
    return ("--junit", xml, "--native-receipt", receipt)


def test_native_rabbit_binds_published_status_to_exact_result_bytes(source, native_rabbit):
    result = compare(source, RABBIT, RABBIT_LOG, options=native_rabbit, exit_code=3)
    assert result["missing"] == ["status"] and not result["mismatches"]
    digest = hashlib.sha256(native_rabbit[-1].read_bytes()).hexdigest()
    assert result["native_receipt_sha256"] == digest
    assert result["execution_sha256"] is None
    snapshot = source / "status.json"
    snapshot.write_text(
        json.dumps(
            {
                "repository": {"full_name": RABBIT},
                "sha": git(source, "rev-parse", "HEAD"),
                "statuses": [
                    {
                        "context": "gnn conformance (local)",
                        "state": "success",
                        "description": "Pinned GNN checks passed. Local receipt SHA-256 "
                        + digest[:16],
                    }
                ],
            }
        )
    )
    options = (*native_rabbit, "--status", snapshot)
    assert (
        compare(source, RABBIT, RABBIT_LOG, options=options, exit_code=0)["review"] == "consistent"
    )
    native_rabbit[-1].write_bytes(native_rabbit[-1].read_bytes() + b"\n")
    result = compare(source, RABBIT, RABBIT_LOG, options=options, exit_code=1)
    assert result["mismatches"] == ["status"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_head", "a" * 40),
        ("parser_head", PIN[:12] + "0" * 28),
        ("pin_sha256", "b" * 64),
        ("report_sha256", "c" * 64),
        ("specifications", 1),
        ("specifications", 2.0),
        ("tests", 2),
        ("tests", True),
        ("skipped", False),
        ("skipped", 1),
    ],
)
def test_native_rabbit_rejects_conflicting_fields(source, native_rabbit, field, value):
    receipt = native_rabbit[-1]
    receipt.write_text(json.dumps({**json.loads(receipt.read_bytes()), field: value}))
    result = compare(source, RABBIT, RABBIT_LOG, options=native_rabbit, exit_code=1)
    assert result["mismatches"] == ["native_receipt"]


def test_native_rabbit_requires_matching_source_and_report(source, native_rabbit):
    compare(source, RABBIT, RABBIT_LOG, options=native_rabbit[2:], exit_code=2)
    compare(source, SKILLS, skills_log(), options=native_rabbit, exit_code=2)
    native_rabbit[1].write_text(native_rabbit[1].read_text().replace("test_model", "test_other"))
    result = compare(source, RABBIT, RABBIT_LOG, options=native_rabbit, exit_code=1)
    assert result["mismatches"] == ["native_receipt"]


def test_rabbit_model_names_must_match_the_commit_even_if_the_count_agrees(source):
    git(source, "mv", "models/two.gnn.md", "models/other.gnn.md")
    git(
        source,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "--no-gpg-sign",
        "-qm",
        "Rename without updating pin",
    )
    result = compare(source, RABBIT, RABBIT_LOG, exit_code=1)
    assert result["mismatches"] == ["source"]


@pytest.fixture
def native_skills(source):
    xml = source / "gnn.xml"
    xml.write_text(
        '<testsuites><testsuite tests="2" failures="0" skipped="0" errors="0">'
        '<testcase name="test_spec" classname="tests.test_gnn_conformance"/>'
        '<testcase name="test_control" classname="tests.test_gnn_conformance"/>'
        "</testsuite></testsuites>"
    )
    log = skills_log(checks=[f"check {i}" for i in range(6)]).replace(
        "collected 1 item\n=== 1 passed", "collected 2 items\n=== 2 passed"
    )
    receipt = source / "native.json"
    receipt.write_text(
        json.dumps(
            {
                "schema": "skillference-local-gate-receipt/v1",
                "repository": SKILLS,
                "head": git(source, "rev-parse", "HEAD"),
                "tree": git(source, "rev-parse", "HEAD^{tree}"),
                "context": "gnn conformance (local)",
                "source_unchanged": True,
                "parser_unchanged": True,
                "validator": json.loads(log.splitlines()[0]),
                "focused": {
                    "collected": 2,
                    "passed": 2,
                    "skipped": 0,
                    "errors": 0,
                    "failures": 0,
                    "report_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
                },
                "stale_control": {"revision": "b" * 40, "expected_exit": 1},
                "clean_commands": [
                    {
                        "label": "focused",
                        "command": "./gates.sh gnn",
                        "exit": 0,
                        "log_sha256": hashlib.sha256(log.encode()).hexdigest(),
                    },
                    {"label": "stale", "exit": 1},
                ],
                "environment": {"private": "private-path"},
            }
        )
    )
    return log, ("--junit", xml, "--native-receipt", receipt)


def test_skillference_native_receipt_needs_a_matching_full_status_digest(source, native_skills):
    log, args = native_skills
    result = compare(source, SKILLS, log, options=args, exit_code=3)
    assert result["missing"] == ["status"]
    digest = hashlib.sha256(args[-1].read_bytes()).hexdigest()
    status = source / "status.json"
    status.write_text(
        json.dumps(
            {
                "repository": {"full_name": SKILLS},
                "sha": git(source, "rev-parse", "HEAD"),
                "statuses": [
                    {
                        "context": "gnn conformance (local)",
                        "state": "success",
                        "description": (
                            "Pinned GNN validated. 2 tests passed, 0 skipped. "
                            f"Native receipt SHA-256 {digest}"
                        ),
                    }
                ],
            }
        )
    )
    options = (*args, "--status", status)
    result = compare(source, SKILLS, log, options=options, exit_code=0)
    assert result["native_receipt_sha256"] == digest
    status.write_text(status.read_text().replace(digest, digest[:16]))
    assert compare(source, SKILLS, log, options=options, exit_code=1)["mismatches"] == ["status"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("repository", RABBIT),
        ("head", "a" * 40),
        ("tree", "c" * 40),
        ("source_unchanged", 1),
        ("parser_unchanged", False),
        ("context", "gnn conformance (pinned)"),
        ("validator.checks", ["other"]),
        ("focused.skipped", 1),
        ("focused.failures", False),
        ("focused.errors", 1),
        ("focused.passed", True),
        ("focused.collected", 3),
        ("focused.report_sha256", "0" * 64),
        ("stale_control.revision", PIN),
        ("stale_control.revision", "0" * 40),
        ("stale_control.expected_exit", 0),
        ("clean_commands.0.log_sha256", "b" * 64),
        ("clean_commands.0.command", "./gates.sh test"),
        ("clean_commands.0.exit", 1),
        ("clean_commands.1.exit", 0),
        ("clean_commands.1.label", "focused"),
    ],
)
def test_skillference_native_conflicts(source, native_skills, field, value):
    log, args = native_skills
    data = json.loads(args[-1].read_text())
    parent = data
    *parts, key = field.split(".")
    for part in parts:
        parent = parent[int(part) if part.isdecimal() else part]
    parent[key] = value
    args[-1].write_text(json.dumps(data))
    result = compare(source, SKILLS, log, options=args, exit_code=1)
    assert result["mismatches"] == ["native_receipt"]
