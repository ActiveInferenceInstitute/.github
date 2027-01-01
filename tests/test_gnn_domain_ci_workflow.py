"""Structural contract for the reusable gnn-domain CI workflow."""

import re
from pathlib import Path
from typing import Any

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "gnn-domain-ci.yml"


def workflow() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return document


def trigger() -> dict[str, Any]:
    document = workflow()
    # PyYAML resolves the unquoted `on:` key to the boolean True (YAML 1.1).
    on = document.get("on", document.get(True))
    assert isinstance(on, dict)
    result: dict[str, Any] = on
    return result


def inputs() -> dict[str, Any]:
    result: dict[str, Any] = trigger()["workflow_call"]["inputs"]
    return result


def test_workflow_call_only_read_only_and_own_concurrency() -> None:
    assert set(trigger()) == {"workflow_call"}
    document = workflow()
    assert document["permissions"] == {"contents": "read"}
    concurrency = document["concurrency"]
    assert concurrency["cancel-in-progress"] is True
    group = concurrency["group"]
    assert group.startswith("gnn-domain-ci-${{ github.workflow }}-")
    assert "github.event_name == 'pull_request' && github.ref || github.sha" in group


def test_defaults_match_the_gnn_domain_template() -> None:
    defaults = {name: spec.get("default") for name, spec in inputs().items()}
    assert defaults["runner-label"] == "macos-latest"
    assert defaults["python-versions"] == '["3.14", "3.15"]'
    assert defaults["single-python-version"] == "3.15"
    assert defaults["uv-version"] == "0.13.12"
    assert defaults["enable-cache"] is True
    assert defaults["cache-dependency-glob"] == "**/uv.lock"
    assert defaults["working-directory"] == "."
    assert defaults["extra-setup-command"] == ""
    assert defaults["evidence-command"] == "sh run.sh evidence"
    assert defaults["check-command"] == "sh run.sh check"
    assert defaults["advisory-ubuntu"] is True
    assert defaults["enable-lean"] is False
    assert defaults["enable-julia"] is False
    assert defaults["julia-version"] == "1.13"
    assert defaults["julia-command"] == "sh run.sh check"


def test_reference_matrix_and_single_python_push_lane() -> None:
    jobs = workflow()["jobs"]
    assert list(jobs) == ["reference", "reference-push", "ubuntu-advisory", "julia-replay"]

    reference = jobs["reference"]
    assert reference["name"] == "reference (offline replay)"
    assert reference["if"] == "${{ github.event_name != 'push' }}"
    assert reference["runs-on"] == "${{ inputs.runner-label }}"
    assert reference["timeout-minutes"] == 15
    assert reference["strategy"]["fail-fast"] is True
    assert reference["strategy"]["max-parallel"] == "${{ inputs.max-parallel }}"
    assert reference["strategy"]["matrix"]["python-version"] == (
        "${{ fromJSON(inputs.python-versions) }}"
    )

    push = jobs["reference-push"]
    assert push["name"] == "reference push (offline replay)"
    assert push["if"] == "${{ github.event_name == 'push' }}"
    assert push["runs-on"] == "${{ inputs.runner-label }}"
    assert push["timeout-minutes"] == 15
    assert "strategy" not in push
    assert "timeout-minutes" in push


def test_advisory_lanes_are_ubuntu_and_continue_on_error() -> None:
    jobs = workflow()["jobs"]
    advisory = jobs["ubuntu-advisory"]
    assert advisory["name"] == "ubuntu advisory (non-blocking)"
    assert advisory["if"] == "${{ inputs.advisory-ubuntu }}"
    assert advisory["runs-on"] == "ubuntu-latest"
    assert advisory["continue-on-error"] is True
    assert advisory["timeout-minutes"] == 15

    julia = jobs["julia-replay"]
    assert julia["name"] == "julia replay (optional native lane)"
    assert julia["if"] == "${{ inputs.enable-julia }}"
    assert julia["runs-on"] == "ubuntu-latest"
    assert julia["continue-on-error"] is True
    assert julia["timeout-minutes"] == 15


def test_every_job_bounds_time_and_checks_out_without_persisting_credentials() -> None:
    for job_id, job in workflow()["jobs"].items():
        assert job["timeout-minutes"] == 15, job_id
        checkouts = [
            s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout@")
        ]
        assert checkouts, job_id
        assert all(s["with"]["persist-credentials"] is False for s in checkouts), job_id


def test_remote_actions_are_pinned_to_full_shas_with_version_comments() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)(.*)$", text, flags=re.MULTILINE)
    assert uses
    for target, rest in uses:
        name, _, ref = target.partition("@")
        assert re.fullmatch(r"[0-9a-f]{40}", ref), target
        assert re.search(r"# v\d", rest), target
        assert "/" in name and not name.startswith("./")


def test_setup_uv_enables_the_uv_lock_cache_and_exports_python() -> None:
    for job_id, job in workflow()["jobs"].items():
        setup = [
            s for s in job["steps"] if str(s.get("uses", "")).startswith("astral-sh/setup-uv@")
        ]
        assert len(setup) == 1, job_id
        with_ = setup[0]["with"]
        assert with_["version"] == "${{ inputs.uv-version }}"
        assert with_["enable-cache"] == "${{ inputs.enable-cache }}"
        assert with_["cache-dependency-glob"] == "${{ inputs.cache-dependency-glob }}"
        resolve = [s for s in job["steps"] if s.get("id") == "python"]
        assert len(resolve) == 1, job_id
        assert "uv python find" in resolve[0]["run"]
        assert "$GITHUB_OUTPUT" in resolve[0]["run"]
        commands = [
            s
            for s in job["steps"]
            if s.get("env", {}).get("PYTHON") == "${{ steps.python.outputs.path }}"
        ]
        assert commands, job_id


def test_python_lanes_run_evidence_then_check_with_the_optional_lean_lane() -> None:
    jobs = workflow()["jobs"]
    for job_id in ("reference", "reference-push", "ubuntu-advisory"):
        steps = jobs[job_id]["steps"]
        names = [s["name"] for s in steps]
        assert names.index("Evidence manifest check") < names.index("Unit and publication tests")
        assert names.index("Extra setup steps") < names.index("Evidence manifest check")
        evidence = steps[names.index("Evidence manifest check")]
        check = steps[names.index("Unit and publication tests")]
        assert evidence["if"] == "${{ inputs.evidence-command != '' }}"
        assert check["if"] == "${{ inputs.check-command != '' }}"
        assert evidence["run"] == "${{ inputs.evidence-command }}"
        assert check["run"] == "${{ inputs.check-command }}"
        lean = [s for s in steps if s["name"] == "Cache the elan toolchain"]
        assert len(lean) == 1 and lean[0]["if"] == "${{ inputs.enable-lean }}"
        assert "lean-toolchain" in lean[0]["with"]["key"]

    julia_steps = jobs["julia-replay"]["steps"]
    julia_names = [s["name"] for s in julia_steps]
    assert "Set up Julia" in julia_names
    assert "Cache Julia depot" in julia_names
    run = julia_steps[julia_names.index("Run the optional Julia lane")]
    assert run["run"] == "${{ inputs.julia-command }}"
    assert run["env"]["PYTHON"] == "${{ steps.python.outputs.path }}"
