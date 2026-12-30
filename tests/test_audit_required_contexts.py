"""Tests for the required-context audit.

The audit protects the one artifact this organization cannot repair: a required
status-check context.  These tests pin the four naming cases, the "never read a
working tree" rule, the matrix-leg rule, the capture comparison, and honest exit
codes (``unavailable`` is never a pass).

Run with ``uv run pytest -q`` from the repository root.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_required_contexts.py"
WORKFLOW = ".github/workflows/ci.yml"


def _load_audit() -> ModuleType:
    spec = importlib.util.spec_from_file_location("audit_required_contexts", SCRIPT)
    assert spec is not None and spec.loader is not None, f"cannot load {SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules["audit_required_contexts"] = module
    spec.loader.exec_module(module)
    return module


audit = _load_audit()


def _ruleset(*contexts: str, ruleset_id: int = 1) -> dict[str, object]:
    return {
        "id": ruleset_id,
        "name": "require-pr-check",
        "rules": [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [{"context": context} for context in contexts]
                },
            },
            {"type": "deletion"},
        ],
    }


def test_fetch_rulesets_reads_effective_branch_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    urls = []
    required = _ruleset("tests", ruleset_id=9)["rules"][0]
    required["ruleset_id"] = 9

    def fake_gh(path: str) -> list[dict[str, object]]:
        urls.append(path)
        return [{"type": "deletion", "ruleset_id": 3}, required]

    monkeypatch.setattr(audit, "gh_json", fake_gh)

    rulesets = audit.fetch_rulesets("ActiveInferenceInstitute/Example", "release/main")
    assert urls == [
        "repos/ActiveInferenceInstitute/Example/rules/branches/release%2Fmain?per_page=100"
    ]
    assert [ruleset["id"] for ruleset in rulesets] == [9]
    assert audit.required_contexts_from_ruleset(rulesets[0]) == ["tests"]


def test_requirement_spelling_is_not_normalized() -> None:
    required = _ruleset(" Tests ", "tests", "tests")
    assert audit.required_contexts_from_ruleset(required) == [" Tests ", "tests"]


def _workflow(text: str) -> object:
    return audit.derive_workflow(WORKFLOW, text)


def _displays(derived: object) -> list[tuple[str, str]]:
    return [
        (display.display, display.mechanism) for job in derived.jobs for display in job.displays
    ]


def _audit(text: str, *contexts: str, repo: str = "Example") -> tuple[object, list[object]]:
    return audit.audit_repo(
        repo,
        "main",
        [_ruleset(*contexts)],
        [_workflow(text)],
        "0" * 40,
    )


# ---------------------------------------------------------------------------
# Naming cases
# ---------------------------------------------------------------------------


def test_named_job_reports_its_name() -> None:
    derived = _workflow(
        """
jobs:
  lint:
    name: Lint & Type Check
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == [("Lint & Type Check", "name")]


def test_unnamed_job_reports_its_job_id() -> None:
    derived = _workflow(
        """
jobs:
  tests:
    runs-on: ubuntu-latest
    steps: []
  gnn-conformance:
    name: gnn conformance (pinned)
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert ("tests", "job_id") in _displays(derived)
    assert ("gnn conformance (pinned)", "name") in _displays(derived)
    tests_job = next(job for job in derived.jobs if job.job_id == "tests")
    assert tests_job.has_name is False
    assert tests_job.raw_name is None


def test_unnamed_matrix_job_reports_leg_suffix() -> None:
    derived = _workflow(
        """
jobs:
  validate:
    strategy:
      matrix:
        python-version: ["3.11", "3.14"]
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == [
        ("validate (3.11)", "matrix-job-id"),
        ("validate (3.14)", "matrix-job-id"),
    ]


def test_two_leg_matrix_preserves_key_order() -> None:
    derived = _workflow(
        """
jobs:
  probes:
    strategy:
      matrix:
        os: [ubuntu-latest, windows-latest]
        python: ["3.15", "3.11"]
    runs-on: ubuntu-latest
    steps: []
"""
    )
    displays = [display for display, _mechanism in _displays(derived)]
    assert "probes (ubuntu-latest, 3.15)" in displays
    assert "probes (windows-latest, 3.11)" in displays


def test_named_matrix_job_substitutes_direct_matrix_references() -> None:
    derived = _workflow(
        """
jobs:
  test:
    name: test (py${{ matrix.python-version }})
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == [
        ("test (py3.11)", "matrix-name"),
        ("test (py3.12)", "matrix-name"),
    ]


def test_matrix_include_adds_a_combination() -> None:
    derived = _workflow(
        """
jobs:
  build-and-check:
    strategy:
      matrix:
        node: ["22", "24"]
        python: ["3.12"]
        include:
          - node: "22"
            python: "3.15"
    runs-on: ubuntu-latest
    steps: []
"""
    )
    displays = [display for display, _mechanism in _displays(derived)]
    assert "build-and-check (24, 3.12)" in displays
    assert "build-and-check (22, 3.12)" in displays
    assert "build-and-check (22, 3.15)" in displays


def test_matrix_include_augment_does_not_create_a_job() -> None:
    derived = _workflow(
        """
jobs:
  test:
    strategy:
      matrix:
        python-version: ["3.10", "3.11"]
        include:
          - python-version: "3.11"
            extras: "dev,llm"
    runs-on: ubuntu-latest
    steps: []
"""
    )
    displays = [display for display, _mechanism in _displays(derived)]
    assert len(displays) == 2
    assert displays == ["test (3.10)", "test (3.11, dev,llm)"]


def test_matrix_include_updates_every_compatible_original_leg() -> None:
    derived = _workflow(
        """
jobs:
  example:
    strategy:
      matrix:
        fruit: [apple, pear]
        animal: [cat, dog]
        include:
          - color: green
          - color: pink
            animal: cat
          - fruit: apple
            shape: circle
          - fruit: banana
          - fruit: banana
            animal: cat
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert [display for display, _ in _displays(derived)] == [
        "example (apple, cat, pink, circle)",
        "example (apple, dog, green, circle)",
        "example (pear, cat, pink)",
        "example (pear, dog, green)",
        "example (banana)",
        "example (banana, cat)",
    ]
    assert derived.jobs[0].matrix_keys == ("fruit", "animal", "color", "shape")


def test_matrix_include_only_uses_entry_values() -> None:
    derived = _workflow(
        """
jobs:
  installed:
    strategy:
      matrix:
        include:
          - os: ubuntu-latest
            python: "3.11"
          - os: macos-latest
            python: "3.14"
    runs-on: ubuntu-latest
    steps: []
"""
    )
    displays = [display for display, _mechanism in _displays(derived)]
    assert "installed (ubuntu-latest, 3.11)" in displays
    assert "installed (macos-latest, 3.14)" in displays


def test_matrix_exclude_removes_a_leg() -> None:
    derived = _workflow(
        """
jobs:
  test:
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]
        exclude:
          - python-version: "3.11"
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == [("test (3.12)", "matrix-job-id")]


def test_unexpanded_expression_is_not_guessed() -> None:
    derived = _workflow(
        """
jobs:
  interchange:
    name: ${{ matrix.python == '3.12' && 'gnn conformance (pinned)' || 'other' }}
    strategy:
      matrix:
        python: ["3.11", "3.12"]
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == []
    assert derived.jobs[0].unexpanded is not None


@pytest.mark.parametrize(
    "fragment",
    [
        {"fruit": ["apple", "pear", "fruit-${{ inputs.fruit }}"]},
        {"exclude": [{"fruit": "${{ inputs.fruit }}"}]},
        {"include": [{"color": "green"}, {"fruit": "${{ inputs.fruit }}", "color": "pink"}]},
    ],
)
def test_unresolved_matrix_values_do_not_certify_literal_legs(fragment: dict[str, object]) -> None:
    matrix = {"fruit": ["apple", "pear"], **fragment}
    combos, keys, error = audit.enumerate_matrix(matrix)
    assert not combos and not keys
    assert "ambiguous" in (error or "")


def test_float_matrix_value_is_unmeasurable() -> None:
    derived = _workflow(
        """
jobs:
  test:
    strategy:
      matrix:
        python-version: [3.10, 3.11]
    runs-on: ubuntu-latest
    steps: []
"""
    )
    assert _displays(derived) == []
    assert "ambiguous" in (derived.jobs[0].unexpanded or "")


# ---------------------------------------------------------------------------
# Reusable workflow callers
# ---------------------------------------------------------------------------


def test_local_reusable_caller_reports_composite_name() -> None:
    contents = {
        ".github/workflows/callee.yml": """
jobs:
  conformance:
    name: gnn conformance (pinned)
    runs-on: ubuntu-latest
    steps: []
""",
        WORKFLOW: """
jobs:
  paired:
    name: paired-interchange
    uses: ./.github/workflows/callee.yml
""",
    }
    derived = audit.derive_repo_workflows(contents)
    caller = next(wf for wf in derived if wf.path == WORKFLOW)
    assert _displays(caller) == [
        ("paired-interchange / gnn conformance (pinned)", "reusable-caller")
    ]


@pytest.mark.parametrize(
    "trigger",
    [
        "on: workflow_call",
        "'on': [workflow_call]",
        "on: {workflow_call: {inputs: {}}}",
    ],
)
def test_matrix_caller_expands_includes_without_bare_callee_producers(trigger: str) -> None:
    callee = ".github/workflows/check.yml"
    contents = {
        callee: trigger + "\njobs: {lint: {}, tests: {name: Run tests}}",
        WORKFLOW: """
on: push
jobs:
  verify:
    name: ${{ matrix.fruit }} ${{ matrix.color }}
    strategy:
      matrix:
        fruit: [apple, pear]
        include:
          - color: green
          - fruit: pear
            color: pink
    uses: ./.github/workflows/check.yml
""",
    }
    workflows = audit.derive_repo_workflows(contents)
    report, findings = audit.audit_repo(
        "Example", "main", [_ruleset("pear pink / lint", "lint")], workflows, "a" * 40
    )
    assert report["workflows_read"] == sorted(contents)
    assert report["produced_contexts"] == [
        "apple green / Run tests",
        "apple green / lint",
        "pear pink / Run tests",
        "pear pink / lint",
    ]
    assert report["matches"][0]["matrix_values"] == {"fruit": "pear", "color": "pink"}
    assert report["missing_contexts"] == ["lint"]
    assert [item["code"] for item in findings] == ["context_missing"]


@pytest.mark.parametrize("as_caller", [False, True])
@pytest.mark.parametrize("fruit", ["[apple, pear, plum]", "[pear, plum, apple]"])
def test_partial_matrix_names_keep_known_legs_and_scope_unknown_ones(
    as_caller: bool, fruit: str
) -> None:
    workflow = """
jobs:
  verify:
    name: ${{ matrix.fruit }} ${{ matrix.color }}
    strategy:
      matrix:
        fruit: FRUIT
        include: [{fruit: apple, color: green}]
""".replace("FRUIT", fruit)
    contents = {WORKFLOW: workflow}
    if as_caller:
        contents[WORKFLOW] += "    uses: ./.github/workflows/check.yml\n"
        contents[".github/workflows/check.yml"] = "on: workflow_call\njobs: {lint: {}}"
    suffix = " / lint" if as_caller else ""
    required = [name + suffix for name in ("apple green", "apple pink", "pear pink", "plum red")]
    impossible = []
    if as_caller:
        # The space ending "pear " cannot double as the start of " / lint".
        impossible = ["pear pink", "pear pink / docs", "pear pink/lint", "pear / lint"]
    report, findings = audit.audit_repo(
        "Example",
        "main",
        [_ruleset(*required, *impossible)],
        audit.derive_repo_workflows(contents),
        "a" * 40,
    )
    assert report["produced_contexts"] == ["apple green" + suffix]
    assert report["matches"][0]["matrix_values"] == {"fruit": "apple", "color": "green"}
    assert report["unmeasured_contexts"] == ["pear pink" + suffix, "plum red" + suffix]
    assert {f["context"]: f["code"] for f in findings} == {
        "apple pink" + suffix: "context_missing",
        "pear pink" + suffix: "context_unmeasured",
        "plum red" + suffix: "context_unmeasured",
        **dict.fromkeys(impossible, "context_missing"),
    }


def test_quoted_closing_braces_do_not_become_a_literal_context_suffix() -> None:
    report, findings = _audit(
        """
jobs:
  verify:
    name: build ${{ format('{{It''s {0}!}}', matrix.fruit) }} done
    strategy:
      matrix:
        fruit: [apple]
""",
        "build {It's apple!} done",
        "build {It's apple!} lint",
    )
    assert report["unmeasured_contexts"] == ["build {It's apple!} done"]
    assert {finding["context"]: finding["code"] for finding in findings} == {
        "build {It's apple!} done": "context_unmeasured",
        "build {It's apple!} lint": "context_missing",
    }


def test_partial_caller_and_callee_preserve_every_literal_and_exact_witness() -> None:
    contents = {
        WORKFLOW: """
jobs:
  verify:
    name: ${{ matrix.fruit }} ${{ matrix.color }} (${{ matrix.os }})
    strategy:
      matrix: {fruit: [apple, pear], os: [mac], include: [{fruit: apple, color: green}]}
    uses: ./.github/workflows/check.yml
  independent:
    name: pear pink (mac) / test smoke [slow] done
""",
        ".github/workflows/check.yml": """
on: workflow_call
jobs:
  lint: {}
  test:
    name: test ${{ matrix.kind }} [${{ matrix.mode }}] done
    strategy:
      matrix: {kind: [unit, smoke], include: [{kind: unit, mode: fast}]}
""",
    }
    exact = [
        "apple green (mac) / lint",
        "apple green (mac) / test unit [fast] done",
        "pear pink (mac) / test smoke [slow] done",
    ]
    possible = [
        "apple green (mac) / test smoke [slow] done",
        "pear pink (mac) / lint",
        "pear pink (mac) / test smoke [quick] done",
        "pear pink (mac) / test unit [fast] done",
    ]
    impossible = [
        "apple green (mac) / test smoke [slow] later",
        "pear pink (linux) / test smoke [slow] done",
        "pear pink (mac) / test unit [slow] done",
        "pear pink (mac) / test smoke [slow] done extra",
        "pear pink (mac) test smoke [slow] done",
        "pear pink (mac) / docs [slow] done",
    ]
    report, findings = audit.audit_repo(
        "Example",
        "main",
        [_ruleset(*exact, *possible, *impossible)],
        audit.derive_repo_workflows(contents),
        "a" * 40,
    )
    assert report["produced_contexts"] == exact
    assert [row["context"] for row in report["matches"]] == exact
    assert report["matches"][-1]["job_id"] == "independent"
    assert report["unmeasured_contexts"] == possible
    assert {f["context"]: f["code"] for f in findings} == {
        **dict.fromkeys(possible, "context_unmeasured"),
        **dict.fromkeys(impossible, "context_missing"),
    }


def test_all_unresolved_caller_legs_retain_distinct_suffixes_in_capture() -> None:
    contents = {
        WORKFLOW: """
jobs:
  verify:
    name: check ${{ matrix.color }} [${{ matrix.fruit }}]
    strategy:
      matrix: {fruit: [apple, pear]}
    uses: ./.github/workflows/check.yml
""",
        ".github/workflows/check.yml": "on: workflow_call\njobs: {lint: {}}",
    }
    report, findings = audit.audit_repo(
        "Example", "main", [], audit.derive_repo_workflows(contents), "a" * 40
    )
    assert not findings
    assert report["produced_contexts"] == []
    assert {row["context_suffix"] for row in report["unexpanded_jobs"]} == {
        " [apple] / lint",
        " [pear] / lint",
    }
    # These historical claims are absent from current rules. Their uncertainty
    # must be derived from the serialized job constraints alone.
    claims = (
        "check red [apple] / lint",
        "check green [pear] / lint",
        "check green [pear] / docs",
        "check green [plum] / lint",
    )
    capture = audit.CaptureBaseline(
        None,
        None,
        {"Example": ()},
        tuple({"repo": "Example", "required": name, "claimed_emitted": "old"} for name in claims),
    )
    comparison, _ = audit.compare_capture(
        capture, {"Example": ()}, {"Example": json.loads(json.dumps(report))}
    )
    assert [item["resolved"] for item in comparison["historical"]] == [None, None, False, False]


def test_dynamic_caller_keeps_fixed_names_and_literals_between_unknowns() -> None:
    contents = {
        WORKFLOW: """
jobs:
  verify:
    name: fixed
    strategy:
      matrix: ${{ fromJSON(inputs.matrix) }}
    uses: ./.github/workflows/check.yml
  release:
    name: deploy ${{ inputs.region }} on ${{ matrix.os }} ${{ inputs.arch }} stable
    strategy:
      matrix: {os: [mac]}
    uses: ./.github/workflows/check.yml
""",
        ".github/workflows/check.yml": "on: workflow_call\njobs: {lint: {}}",
    }
    possible = ["deploy west on mac x64 stable / lint", "fixed / lint"]
    impossible = ["deploy west on linux x64 stable / lint", "fixed extra / lint", "fixed / docs"]
    report, findings = audit.audit_repo(
        "Example",
        "main",
        [_ruleset(*possible, *impossible)],
        audit.derive_repo_workflows(contents),
        "a" * 40,
    )
    assert report["produced_contexts"] == []
    assert report["unmeasured_contexts"] == possible
    assert {f["context"]: f["code"] for f in findings} == {
        **dict.fromkeys(possible, "context_unmeasured"),
        **dict.fromkeys(impossible, "context_missing"),
    }


def test_unnamed_matrix_caller_and_independently_triggered_callee() -> None:
    contents = {
        ".github/workflows/check.yml": "on: [workflow_call, push]\njobs: {lint: {}}",
        WORKFLOW: """
jobs:
  verify:
    strategy:
      matrix: {fruit: [apple, pear], include: [{color: green}]}
    uses: ./.github/workflows/check.yml
""",
    }
    workflows = audit.derive_repo_workflows(contents)
    report, findings = audit.audit_repo(
        "Example", "main", [_ruleset("verify (pear, green) / lint", "lint")], workflows, "a" * 40
    )
    assert not findings
    assert report["produced_contexts"] == [
        "lint",
        "verify (apple, green) / lint",
        "verify (pear, green) / lint",
    ]


def test_partial_reusable_callee_keeps_known_names_and_unmeasured_alternatives() -> None:
    contents = {
        ".github/workflows/check.yml": """
on: workflow_call
jobs:
  lint: {}
  test:
    strategy:
      matrix: ${{ fromJSON(inputs.matrix) }}
  build:
    name: build ${{ matrix.fruit }} ${{ matrix.color }}
    strategy:
      matrix: {fruit: [apple, pear], include: [{fruit: apple, color: green}]}
""",
        WORKFLOW: "jobs: {verify: {uses: ./.github/workflows/check.yml}}",
    }
    workflows = audit.derive_repo_workflows(contents)
    report, findings = audit.audit_repo(
        "Example",
        "main",
        [
            _ruleset(
                "verify / lint",
                "verify / lint (pear)",
                "verify / test (pear)",
                "verify / build apple green",
                "verify / build apple pink",
                "verify / build pear pink",
                "lint",
            )
        ],
        workflows,
        "a" * 40,
    )
    assert report["produced_contexts"] == ["verify / build apple green", "verify / lint"]
    assert {item["context_prefix"] for item in report["unexpanded_jobs"]} == {
        "verify / build pear ",
        "verify / test (",
    }
    assert {f["context"]: f["code"] for f in findings} == {
        "verify / build apple pink": "context_missing",
        "verify / build pear pink": "context_unmeasured",
        "verify / lint (pear)": "context_missing",
        "verify / test (pear)": "context_unmeasured",
        "lint": "context_missing",
    }


def test_unresolved_local_child_is_scoped_to_each_caller_leg() -> None:
    contents = {
        WORKFLOW: """
jobs:
  verify:
    strategy:
      matrix: {fruit: [apple, pear]}
    uses: ./.github/workflows/check.yml
""",
        ".github/workflows/check.yml": """
on: workflow_call
jobs:
  test:
    strategy:
      matrix: ${{ fromJSON(inputs.matrix) }}
""",
    }
    required = _ruleset("verify (apple)", "verify (apple) / test (x)", "verify (pear) / lint")
    report, findings = audit.audit_repo(
        "Example", "main", [required], audit.derive_repo_workflows(contents), "a" * 40
    )
    assert report["produced_contexts"] == []
    assert report["matrix_legs"] == []
    assert {item["context_prefix"] for item in report["unexpanded_jobs"]} == {
        "verify (apple) / test (",
        "verify (pear) / test (",
    }
    assert {f["context"]: f["code"] for f in findings} == {
        "verify (apple)": "context_missing",
        "verify (apple) / test (x)": "context_unmeasured",
        "verify (pear) / lint": "context_missing",
    }


def test_remote_reusable_caller_cannot_reproduce_a_bare_context() -> None:
    derived = _workflow(
        """
jobs:
  paired:
    name: gnn conformance (pinned)
    uses: ActiveInferenceInstitute/.github/.github/workflows/gnn-conformance.yml@abc
"""
    )
    displays = _displays(derived)
    assert len(displays) == 1
    assert displays[0][0] != "gnn conformance (pinned)"
    assert displays[0][0].endswith("/ <unresolved callee>")


# ---------------------------------------------------------------------------
# Requirement matching
# ---------------------------------------------------------------------------


def test_missing_context_is_high_severity() -> None:
    report, findings = _audit(
        """
jobs:
  lint:
    name: Lint & Type Check
    runs-on: ubuntu-latest
    steps: []
""",
        "Lint & Type Check",
        "test (3.12)",
    )
    assert report["missing_contexts"] == ["test (3.12)"]
    assert any(finding["code"] == "context_missing" for finding in findings)
    assert any(finding["severity"] == "high" for finding in findings)


def test_unexpanded_job_makes_missing_context_unavailable_not_a_mismatch() -> None:
    report, findings = _audit(
        """
jobs:
  interchange:
    name: ${{ matrix.python == '3.12' && 'gnn conformance (pinned)' || 'other' }}
    strategy:
      matrix:
        python: ["3.11", "3.12"]
    runs-on: ubuntu-latest
    steps: []
""",
        "gnn conformance (pinned)",
    )
    assert report["missing_contexts"] == ["gnn conformance (pinned)"]
    codes = {finding["code"] for finding in findings}
    assert "context_unmeasured" in codes
    assert "context_missing" not in codes
    assert all(finding["severity"] != "high" for finding in findings)


def test_gen24_unnamed_job_satisfies_the_context() -> None:
    report, findings = _audit(
        """
jobs:
  tests:
    runs-on: ubuntu-latest
    steps: []
  gnn-conformance:
    name: gnn conformance (pinned)
    runs-on: ubuntu-latest
    steps: []
""",
        "tests",
        repo="GEN24",
    )
    match = next(entry for entry in report["matches"] if entry["context"] == "tests")
    assert match["mechanism"] == "job_id"
    assert match["derived_from_job_id"] is True
    assert not any(finding["code"] == "gen24_job_gained_name" for finding in findings)


def test_gen24_job_that_gained_a_name_is_high_severity() -> None:
    _report, findings = _audit(
        """
jobs:
  tests:
    name: tests
    runs-on: ubuntu-latest
    steps: []
""",
        "tests",
        repo="GEN24",
    )
    codes = {finding["code"] for finding in findings}
    assert "gen24_job_gained_name" in codes
    assert "name_equals_job_id" in codes


def test_matrix_leg_audit_keeps_commas_in_included_values() -> None:
    report, findings = _audit(
        """
jobs:
  test:
    strategy:
      matrix:
        python-version: ["3.10", "3.11"]
        include:
          - extras: "dev,llm"
    runs-on: ubuntu-latest
    steps: []
""",
        "test (3.11, dev,llm)",
    )
    assert not findings
    candidate = report["matrix_legs"][0]["candidates"][0]
    assert candidate["legs"] == ["3.11", "dev,llm"]
    assert candidate["legs_present"] == [True, True]
    assert candidate["exact_combination"]


def test_matrix_leg_missing_is_high_severity() -> None:
    _report, findings = _audit(
        """
jobs:
  validate:
    strategy:
      matrix:
        python-version: ["3.14"]
    runs-on: ubuntu-latest
    steps: []
""",
        "validate (3.11)",
    )
    codes = {finding["code"] for finding in findings}
    assert "matrix_leg_missing" in codes
    assert "context_missing" in codes


@pytest.mark.parametrize(
    ("alternative", "expected"),
    [
        ("strategy: {matrix: {fruit: [pear]}}", []),
        ("name: test (${{ matrix.fruit }})\n    strategy: {matrix: {fruit: [pear]}}", []),
        ("name: test (pear)", []),
        ("strategy: {matrix: '${{ fromJSON(inputs.matrix) }}'}", ["context_unmeasured"]),
        ("strategy: {matrix: {fruit: [plum]}}", ["context_missing", "matrix_leg_missing"]),
    ],
)
def test_matrix_findings_consider_all_alternative_producers(
    alternative: str, expected: list[str]
) -> None:
    contents = {
        WORKFLOW: "jobs: {test: {strategy: {matrix: {fruit: [apple]}}}}",
        ".github/workflows/other.yml": f"jobs:\n  test:\n    {alternative}\n",
    }
    workflows = audit.derive_repo_workflows(contents)
    assert all(workflow.error is None for workflow in workflows)
    report, findings = audit.audit_repo(
        "Example", "main", [_ruleset("test (pear)")], workflows, "a" * 40
    )
    assert [item["code"] for item in findings] == expected
    assert bool(report["matches"]) == (not expected)
    assert report["matrix_legs"][0]["candidates"][0]["exact_combination"] is False


def test_unresolved_matrix_does_not_hide_a_different_jobs_missing_leg() -> None:
    report, findings = _audit(
        """
jobs:
  test:
    strategy:
      matrix: ${{ fromJSON(inputs.matrix) }}
  lint:
    strategy:
      matrix: {fruit: [apple]}
""",
        "test (pear)",
        "lint (pear)",
    )
    assert report["unmeasured_contexts"] == ["test (pear)"]
    assert {(item["context"], item["code"]) for item in findings} == {
        ("test (pear)", "context_unmeasured"),
        ("lint (pear)", "context_missing"),
        ("lint (pear)", "matrix_leg_missing"),
    }


def test_literal_name_context_has_no_matrix_leg_finding() -> None:
    _report, findings = _audit(
        """
jobs:
  notebooks:
    name: tests and notebooks (julia 1.13)
    runs-on: ubuntu-latest
    steps: []
""",
        "tests and notebooks (julia 1.13)",
    )
    assert not any(finding["code"] == "matrix_leg_missing" for finding in findings)
    assert (
        audit.matrix_leg_check(
            "tests and notebooks (julia 1.13)",
            [
                _workflow(
                    """
jobs:
  notebooks:
    name: tests and notebooks (julia 1.13)
    runs-on: ubuntu-latest
    steps: []
"""
                )
            ],
        )
        is None
    )


# ---------------------------------------------------------------------------
# Capture parsing and comparison
# ---------------------------------------------------------------------------

CAPTURE = """
# Required status-check contexts — CONTRACT

## Summary

- Repos with a required context: **2**
- Distinct context strings: **2**

## Contexts and their repositories

| Required context string | Count | Repositories |
|---|---|---|
| `Fast source checks` | 1 | `Active_Fedference` |
| `gnn conformance (pinned)` | 1 | `fundamentals` |

## Known unsatisfiable contexts (pre-existing, high severity)

| Repo | Ruleset requires | Workflow emits | Fix |
|---|---|---|---|
| `fundamentals` | `gnn conformance (pinned)` | `gnn conformance (pinned v5.0.3)` | fix |

## How a context string is produced — four cases

Do not parse the prose.
"""


def test_capture_parser_reads_the_table_and_history() -> None:
    capture = audit.parse_capture(CAPTURE)
    assert capture.declared_repos == 2
    assert capture.declared_distinct == 2
    assert capture.repo_contexts == {
        "Active_Fedference": ("Fast source checks",),
        "fundamentals": ("gnn conformance (pinned)",),
    }
    assert capture.historical == (
        {
            "repo": "fundamentals",
            "required": "gnn conformance (pinned)",
            "claimed_emitted": "gnn conformance (pinned v5.0.3)",
        },
    )


def test_capture_that_matches_live_has_no_differences() -> None:
    capture = audit.parse_capture(CAPTURE)
    live = {
        "Active_Fedference": ["Fast source checks"],
        "fundamentals": ["gnn conformance (pinned)"],
    }
    reports = {
        "fundamentals": {
            "required_contexts": ["gnn conformance (pinned)"],
            "produced_contexts": ["gnn conformance (pinned)"],
        }
    }
    comparison, findings = audit.compare_capture(capture, live, reports)
    assert comparison["matches_live"] is True
    assert comparison["differences"] == []
    assert comparison["historical"][0]["resolved"] is True
    assert comparison["historical"][0]["capture_was_stale"] is True
    assert findings == []


def test_capture_historical_claim_that_is_still_true_is_high_severity() -> None:
    capture = audit.parse_capture(CAPTURE)
    live = {"fundamentals": ["gnn conformance (pinned)"]}
    reports = {
        "fundamentals": {
            "required_contexts": ["gnn conformance (pinned)"],
            "produced_contexts": ["gnn conformance (pinned v5.0.3)"],
        }
    }
    _comparison, findings = audit.compare_capture(capture, live, reports)
    assert any(
        finding["code"] == "capture_historical_claim_still_true" and finding["severity"] == "high"
        for finding in findings
    )


@pytest.mark.parametrize("exact", [False, True])
def test_historical_claim_respects_unexpanded_alternatives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exact: bool
) -> None:
    scope = _fake_scope(tmp_path, [("Example", "Example")])
    (tmp_path / "Example").mkdir()
    capture = tmp_path / "capture.md"
    capture.write_text(
        CAPTURE.replace("Active_Fedference", "Example")
        .replace("fundamentals", "Example")
        .replace("Repos with a required context: **2**", "Repos with a required context: **1**")
        .replace("gnn conformance (pinned)", "test (pear)"),
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(
        audit,
        "fetch_rulesets",
        lambda _slug, _branch: [_ruleset("Fast source checks", "test (pear)")],
    )
    contents = {
        WORKFLOW: """
jobs:
  lint: {name: Fast source checks}
  test:
    strategy:
      matrix: ${{ fromJSON(inputs.matrix) }}
""",
        ".github/workflows/other.yml": "jobs: {test: {strategy: {matrix: {fruit: [apple]}}}}",
    }
    if exact:
        contents[".github/workflows/exact.yml"] = (
            "jobs: {test: {strategy: {matrix: {fruit: [pear]}}}}"
        )
    report = audit.build_report(
        scope,
        tmp_path,
        capture_path=capture,
        expect_repos=1,
        expect_distinct=2,
        fetch=False,
        git_reader=lambda *_args, **_kwargs: (contents, "a" * 40, None),
    )
    assert audit.report_exit_code(report) == (0 if exact else 3)
    assert report["summary"]["contexts_matched"] == (2 if exact else 1)
    assert report["summary"]["contexts_missing"] == 0
    assert report["summary"]["contexts_unmeasured"] == (0 if exact else 1)
    assert report["contract"]["unmeasured_repos"] == ([] if exact else ["Example"])
    assert "MISSING test (pear)" not in audit.render_human(report)
    history = report["capture"]["historical"][0]
    assert history["resolved"] is (True if exact else None)
    assert history["capture_was_stale"] is (True if exact else None)
    assert report["capture"]["matches_live"] is True
    assert all(item["severity"] == "unavailable" for item in report["findings"])


@pytest.mark.parametrize("rules_known", [False, True])
def test_unavailable_historical_evidence_is_not_a_capture_mismatch(rules_known: bool) -> None:
    capture = audit.parse_capture(CAPTURE)
    required = ["gnn conformance (pinned)"] if rules_known else []
    live = {"Active_Fedference": ["Fast source checks"], "fundamentals": required}
    reports = {"fundamentals": {"required_contexts": required, "unavailable": "read failed"}}
    comparison, findings = audit.compare_capture(capture, live, reports)
    assert comparison["historical"][0]["resolved"] is None
    assert comparison["matches_live"] is (True if rules_known else None)
    assert comparison["differences"] == []
    assert findings and all(item["severity"] == "unavailable" for item in findings)


def test_capture_table_disagreement_is_high_severity() -> None:
    capture = audit.parse_capture(CAPTURE)
    live = {"Active_Fedference": ["Fast source checks"]}
    comparison, findings = audit.compare_capture(capture, live, {})
    assert comparison["matches_live"] is False
    assert comparison["differences"][0]["repo"] == "fundamentals"
    assert any(
        finding["code"] == "capture_table_mismatch" and finding["severity"] == "high"
        for finding in findings
    )


# ---------------------------------------------------------------------------
# Default-branch reads and the working-tree trap
# ---------------------------------------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), "-c", "user.name=Test", "-c", "user.email=test@example.org", *args],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    return proc.stdout


def _init_repo(tmp_path: Path) -> tuple[Path, Path]:
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", str(origin), str(work))
    workflows = work / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "ci.yml").write_text(
        "jobs:\n  tests:\n    runs-on: ubuntu-latest\n    steps: []\n",
        encoding="utf-8",
    )
    _git(work, "add", ".github/workflows/ci.yml")
    _git(work, "commit", "-m", "initial")
    _git(work, "push", "-u", "origin", "main")
    return origin, work


def test_default_branch_read_ignores_a_stale_working_tree(tmp_path: Path) -> None:
    _origin, work = _init_repo(tmp_path)
    # The working tree drifts to a preserved branch's content; origin/main does not.
    (work / ".github" / "workflows" / "ci.yml").write_text(
        "jobs:\n  renamed:\n    runs-on: ubuntu-latest\n    steps: []\n",
        encoding="utf-8",
    )
    contents, source_commit, error = audit.read_default_workflows(work, "main", fetch=False)
    assert error is None
    assert len(source_commit) == 40
    assert "tests:" in contents[".github/workflows/ci.yml"]
    assert "renamed:" not in contents[".github/workflows/ci.yml"]


@pytest.mark.parametrize("fetch", [False, True])
def test_vanished_remote_branch_cannot_certify_stale_tracking_ref(
    tmp_path: Path, fetch: bool
) -> None:
    origin, work = _init_repo(tmp_path)
    _git(origin, "branch", "-m", "main", "renamed")
    assert _git(work, "ls-remote", "origin", "refs/heads/main") == ""
    contents, sha, error = audit.read_default_workflows(work, "main", fetch=fetch)
    assert error is not None and "refs/heads/main" in error
    assert not contents
    assert sha == _git(work, "rev-parse", "refs/remotes/origin/main").strip()


def test_different_remote_ref_with_matching_suffix_cannot_supply_default(tmp_path: Path) -> None:
    origin, work = _init_repo(tmp_path)
    _git(origin, "branch", "-m", "main", "nested/refs/heads/main")
    assert "nested" in _git(work, "ls-remote", "origin", "refs/heads/main")
    contents, _sha, error = audit.read_default_workflows(work, "main", fetch=False)
    assert error is not None and "refs/heads/main" in error
    assert not contents


def test_workflow_contents_stay_bound_to_the_verified_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _origin, work = _init_repo(tmp_path)
    verified = _git(work, "rev-parse", "HEAD").strip()
    (work / WORKFLOW).write_text("jobs: {other: {steps: []}}")
    _git(work, "commit", "-am", "local alternate")
    run = audit.git_text

    def advance_after_read(path: Path, *args: str, timeout: int = 30) -> object:
        response = run(path, *args, timeout=timeout)
        if args[0] == "ls-remote":
            _git(work, "update-ref", "refs/remotes/origin/main", "HEAD")
        return response

    monkeypatch.setattr(audit, "git_text", advance_after_read)
    contents, sha, error = audit.read_default_workflows(work, "main", fetch=False)
    assert error is None and sha == verified
    assert _git(work, "rev-parse", "refs/remotes/origin/main").strip() != verified
    assert "tests:" in contents[WORKFLOW]


def test_stale_origin_ref_is_unavailable_until_fetched(tmp_path: Path) -> None:
    origin, work = _init_repo(tmp_path)
    second = tmp_path / "second"
    _git(tmp_path, "clone", str(origin), str(second))
    (second / ".github" / "workflows" / "ci.yml").write_text(
        "jobs:\n  validate:\n    runs-on: ubuntu-latest\n    steps: []\n",
        encoding="utf-8",
    )
    _git(second, "add", ".github/workflows/ci.yml")
    _git(second, "commit", "-m", "advance origin")
    _git(second, "push", "origin", "main")

    _contents, _sha, error = audit.read_default_workflows(work, "main", fetch=False)
    assert error is not None
    assert "stale" in error and "--fetch" in error

    contents, _sha, error = audit.read_default_workflows(work, "main", fetch=True)
    assert error is None
    assert "validate:" in contents[".github/workflows/ci.yml"]


# ---------------------------------------------------------------------------
# Report determinism and exit codes
# ---------------------------------------------------------------------------


def _fake_scope(tmp_path: Path, rows: list[tuple[str, str]]) -> Path:
    scope = tmp_path / "scope.tsv"
    lines = ["repo\tvisibility\trel"]
    for repo, rel in rows:
        lines.append(f"{repo}\tPUBLIC\t{rel}")
    scope.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return scope


@pytest.mark.parametrize(
    "rule",
    [
        {},
        {"type": 1},
        {"type": " "},
        {"type": "required_status_checks", "ruleset_id": 9},
        {
            "type": "required_status_checks",
            "ruleset_id": True,
            "parameters": {"required_status_checks": [{"context": "tests"}]},
        },
        *[
            {
                "type": "required_status_checks",
                "ruleset_id": 9,
                "parameters": {"required_status_checks": checks},
            }
            for checks in [
                None,
                {},
                [],
                [None],
                [{}],
                [{"context": 5}],
                [{"context": " "}],
                [{"context": "tests"}, {}],
            ]
        ],
    ],
)
def test_incomplete_rules_never_establish_an_empty_or_partial_requirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rule: dict
) -> None:
    scope = _fake_scope(tmp_path, [("Example", "Example")])

    def response(path: str, timeout: int = 0) -> object:
        return [rule] if "/rules/branches/" in path else {"default_branch": "main"}

    monkeypatch.setattr(audit, "gh_json", response)
    report = audit.build_report(
        scope, tmp_path, capture_path=None, expect_repos=0, expect_distinct=0, fetch=False
    )
    assert audit.report_exit_code(report) == 3
    assert report["contract"]["repos_without_required_context"] == []
    assert report["contract"]["unmeasured_repos"] == ["Example"]
    assert [f["code"] for f in report["findings"]] == ["rulesets_unavailable"]


def test_empty_effective_rules_are_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = _fake_scope(tmp_path, [("Example", "Example")])

    def response(path: str, timeout: int = 0) -> object:
        return [] if "/rules/branches/" in path else {"default_branch": "main"}

    monkeypatch.setattr(audit, "gh_json", response)
    report = audit.build_report(
        scope, tmp_path, capture_path=None, expect_repos=0, expect_distinct=0, fetch=False
    )
    assert audit.report_exit_code(report) == 0
    assert report["contract"]["repos_without_required_context"] == ["Example"]


def test_report_is_deterministic_and_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    (root / "Example").mkdir(parents=True)
    scope = _fake_scope(tmp_path, [("Example", "Example")])
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(audit, "fetch_rulesets", lambda _slug, _branch: [_ruleset("tests")])

    def git_reader(
        _path: Path, _branch: str, *, fetch: bool, timeout: int
    ) -> tuple[dict[str, str], str, str | None]:
        return (
            {
                WORKFLOW: """
jobs:
  tests:
    runs-on: ubuntu-latest
    steps: []
"""
            },
            "a" * 40,
            None,
        )

    first = audit.build_report(
        scope,
        root,
        capture_path=None,
        expect_repos=1,
        expect_distinct=1,
        fetch=False,
        git_reader=git_reader,
    )
    second = audit.build_report(
        scope,
        root,
        capture_path=None,
        expect_repos=1,
        expect_distinct=1,
        fetch=False,
        git_reader=git_reader,
    )
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["summary"]["result"] == "pass"
    assert audit.report_exit_code(first) == 0


def test_report_fails_on_a_missing_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "root"
    (root / "Example").mkdir(parents=True)
    scope = _fake_scope(tmp_path, [("Example", "Example")])
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(audit, "fetch_rulesets", lambda _slug, _branch: [_ruleset("renamed")])

    def git_reader(
        _path: Path, _branch: str, *, fetch: bool, timeout: int
    ) -> tuple[dict[str, str], str, str | None]:
        return (
            {WORKFLOW: "jobs:\n  tests:\n    runs-on: ubuntu-latest\n    steps: []\n"},
            "a" * 40,
            None,
        )

    report = audit.build_report(
        scope,
        root,
        capture_path=None,
        expect_repos=1,
        expect_distinct=1,
        fetch=False,
        git_reader=git_reader,
    )
    assert report["summary"]["result"] == "fail"
    assert audit.report_exit_code(report) == 1


@pytest.mark.parametrize(
    ("definition", "context", "expected"),
    [
        ("runs-on: ubuntu-latest", "test (pear, green)", "context_unmeasured"),
        (
            "uses: org/other/.github/workflows/check.yml@main",
            "test (pear, green) / lint",
            "context_unmeasured",
        ),
        (
            "uses: org/other/.github/workflows/check.yml@main",
            "test (pear, green)",
            "context_missing",
        ),
        (
            "uses: org/other/.github/workflows/check.yml@main",
            "test (pear / lint",
            "context_missing",
        ),
    ],
)
def test_dynamic_matrix_only_masks_possible_names_in_the_full_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, definition: str, context: str, expected: str
) -> None:
    root = tmp_path / "root"
    (root / "Example").mkdir(parents=True)
    scope = _fake_scope(tmp_path, [("Example", "Example")])
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(audit, "fetch_rulesets", lambda _slug, _branch: [_ruleset(context)])
    workflow = """
jobs:
  test:
    strategy:
      matrix:
        fruit: [apple, pear]
        include:
          - color: green
          - fruit: "${{ inputs.fruit }}"
            color: pink
    DEFINITION
""".replace("DEFINITION", definition)

    def git_reader(
        _path: Path, _branch: str, *, fetch: bool, timeout: int
    ) -> tuple[dict[str, str], str, str | None]:
        return {WORKFLOW: workflow}, "a" * 40, None

    report = audit.build_report(
        scope,
        root,
        capture_path=None,
        expect_repos=1,
        expect_distinct=1,
        fetch=False,
        git_reader=git_reader,
    )
    assert [item["code"] for item in report["findings"]] == [expected]
    assert audit.report_exit_code(report) == (3 if expected == "context_unmeasured" else 1)


def test_alternative_matrix_producers_and_partial_measurements_are_counted_per_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = _fake_scope(tmp_path, [("Example", "Example")])
    (tmp_path / "Example").mkdir()
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(
        audit,
        "fetch_rulesets",
        lambda _slug, _branch: [_ruleset("validate (3.11)", "gate / lint", "lint")],
    )
    contents = {
        WORKFLOW: """
jobs:
  literal: {name: validate (3.11)}
  gate: {uses: org/other/.github/workflows/check.yml@main}
""",
        ".github/workflows/python.yml": """
jobs:
  validate:
    strategy:
      matrix: {python: ['3.11']}
""",
    }
    report = audit.build_report(
        scope,
        tmp_path,
        capture_path=None,
        expect_repos=1,
        expect_distinct=3,
        fetch=False,
        git_reader=lambda *_args, **_kwargs: (contents, "a" * 40, None),
    )
    assert audit.report_exit_code(report) == 1
    assert report["summary"]["contexts_matched"] == 1
    assert report["summary"]["contexts_missing"] == 1
    assert report["summary"]["contexts_unmeasured"] == 1
    assert report["repos"]["Example"]["produced_contexts"] == ["validate (3.11)"]
    assert {f["context"]: f["code"] for f in report["findings"]} == {
        "gate / lint": "context_unmeasured",
        "lint": "context_missing",
    }
    entry = next(c for c in report["matrix_contract"] if c["context"] == "validate (3.11)")
    assert entry["matrix_produced"] is True
    assert entry["legs_present"] is True


def test_report_is_unavailable_when_a_working_copy_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = _fake_scope(tmp_path, [("Example", "Missing")])
    monkeypatch.setattr(audit, "gh_json", lambda _path, timeout=0: {"default_branch": "main"})
    monkeypatch.setattr(audit, "fetch_rulesets", lambda _slug, _branch: [_ruleset("tests")])

    report = audit.build_report(
        scope,
        tmp_path / "root",
        capture_path=None,
        expect_repos=1,
        expect_distinct=1,
        fetch=False,
    )
    assert report["summary"]["result"] == "unavailable"
    assert audit.report_exit_code(report) == 3
