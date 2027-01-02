"""Tests for the AII readiness checker.

These tests are written against ``scripts/check_readiness.py`` and are the executable
form of the mission's readiness contract:

* every evaluation kind works (``file-exists``, ``file-contains``, ``yaml-path``,
  ``command``, ``github-api``);
* two ``--json`` runs on one commit produce byte-identical output;
* exit codes are honest: 0 all blocking pass, 1 blocking failure, 2 usage/config
  error, 3 a criterion could not be evaluated;
* ``unavailable`` is never reported as ``pass``;
* a waiver requires a non-empty reason;
* an unknown criterion kind is a hard error, never a silent skip.

Run with ``uv run pytest -q`` from the repository root.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_readiness.py"
SHIPPED_STANDARD = ROOT / "standards" / "tiers.yaml"

MARKER = "__SCRIPT_IMPORT_MARKER__"


def _load_checker() -> ModuleType:
    """Import the checker module from its script path."""
    spec = importlib.util.spec_from_file_location("check_readiness", SCRIPT)
    assert spec is not None and spec.loader is not None, f"cannot load {SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_readiness"] = module
    spec.loader.exec_module(module)
    return module


def _write_standard(
    tmp_path: Path,
    criteria: list[dict[str, Any]],
    *,
    tiers: dict[str, Any] | None = None,
    name: str = "tiers.yaml",
) -> Path:
    document = {
        "schema": "aii-readiness-standard/v1",
        "version": "1.0.0",
        "tiers": tiers
        or {
            "core": {"title": "Core"},
            "python-library": {"title": "Python library", "includes": ["core"]},
            "static-html": {"title": "Static HTML", "includes": ["core"]},
        },
        "criteria": criteria,
    }
    path = tmp_path / name
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


def _criterion(
    criterion_id: str,
    kind: str,
    *,
    blocking: bool = True,
    within: tuple[str, ...] = ("core",),
    **spec: Any,
) -> dict[str, Any]:
    return {
        "id": criterion_id,
        "title": criterion_id,
        "kind": kind,
        "blocking": blocking,
        "within": list(within),
        "spec": spec,
    }


def _make_repo(tmp_path: Path, files: dict[str, str], name: str = "repo") -> Path:
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def test_index_globs_keep_pathlib_matching_semantics(tmp_path: Path) -> None:
    checker = _load_checker()
    files = {
        "docs/README.md": "",
        "docs/.hidden.md": "",
        "docs/deep/topic.md": "",
        "docs/literal[1].md": "",
        ".github/workflows/ci.yml": "",
    }
    repo = _make_repo(tmp_path, files)
    index = checker.build_repo_index(repo)

    for patterns in (
        ["./docs//**/*.md", "docs/*.md"],
        ["docs/literal[[]1].md"],
        ["docs/*.MD"],
        [".github/workflows/*"],
        ["."],
    ):
        expected = sorted(
            path for path in files if any(PurePosixPath(path).full_match(pat) for pat in patterns)
        )
        assert [path.relative_to(repo).as_posix() for path in index.expand(patterns)] == expected


def _write_manifest(repo: Path, document: dict[str, Any]) -> None:
    aii = repo / ".aii"
    aii.mkdir(parents=True, exist_ok=True)
    (aii / "readiness.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _write_scope(tmp_path: Path, rows: list[tuple[str, str]]) -> Path:
    """Write a scope TSV with (repo name, relative path) rows."""
    lines = ["repo\tvisibility\tlanguage\tdefault_branch\tdisk_kb\trel\tlocal\tdot_aii\tworkflows"]
    for repo_name, relative in rows:
        lines.append(f"{repo_name}\tPUBLIC\tPython\t{{'name': 'main'}}\t1\t{relative}\tY\t-\t-")
    path = tmp_path / "scope.tsv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run_cli(*args: object, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT), *(str(arg) for arg in args)]
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=str(cwd) if cwd else None,
        timeout=180,
        check=False,
    )


def _repo_args(repo: Path, standard: Path, *extra: object) -> tuple[object, ...]:
    return (
        "--repo",
        "ActiveInferenceInstitute/example",
        "--path",
        repo,
        "--standard",
        standard,
        *extra,
    )


# ---------------------------------------------------------------------------
# The five evaluation kinds
# ---------------------------------------------------------------------------


def test_file_exists_pass_and_fail(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion("CORE-LICENSE", "file-exists", paths=["LICENSE", "LICENSE.md"]),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})

    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    criteria = report["repos"]["ActiveInferenceInstitute/example"]["criteria"]
    assert criteria["CORE-README"]["status"] == "pass"
    assert criteria["CORE-LICENSE"]["status"] == "fail"


@pytest.mark.parametrize("on_empty", ["fail", "pass", "unavailable", "not-applicable"])
def test_file_exists_honors_empty_policy_without_relaxing_match_all(
    tmp_path: Path, on_empty: str
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-ONE", "file-exists", path="missing.md", on_empty=on_empty),
            _criterion("CORE-GLOB", "file-exists", paths=["missing/*.md"], on_empty=on_empty),
            _criterion("CORE-ALL", "file-exists", paths=["a", "b"], match="all", on_empty=on_empty),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    module = _load_checker()
    report = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", repo
    )
    assert report["criteria"]["CORE-ONE"]["status"] == on_empty
    assert report["criteria"]["CORE-GLOB"]["status"] == on_empty
    assert report["criteria"]["CORE-ALL"]["status"] == "fail"


@pytest.mark.parametrize("on_empty", ["pass", "not-applicable"])
def test_file_exists_stat_failure_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, on_empty: str
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "JSON", "file-exists", paths=["docs/*.json"], parses="json", on_empty=on_empty
            )
        ],
    )
    repo = _make_repo(tmp_path, {"docs/data.json": "{}"})
    _git(repo, "init", "-q")
    _git(repo, "add", "docs/data.json")
    module = _load_checker()
    target = repo / "docs/data.json"
    original = Path.stat

    def inspect(path: Path, *args: Any, **kwargs: Any) -> os.stat_result:
        if path == target:
            raise PermissionError("metadata denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", inspect)
    monkeypatch.setattr(Path, "lstat", lambda path: inspect(path, follow_symlinks=False))
    report = module.build_single_report(
        module.load_standard(standard),
        "A/R",
        repo,
        tier=None,
        github=False,
        today=None,
        github_client=None,
    )
    entry = report["repos"]["A/R"]["criteria"]["JSON"]
    assert entry["status"] == "unavailable"
    assert entry["evidence"] == "docs/data.json: stat failed"
    assert module.gate_exit_code(report) == 3


@pytest.mark.parametrize(("blocked", "witness"), [("COPYING", "LICENSE"), ("LICENSE", "COPYING")])
@pytest.mark.parametrize("lookup", ["lstat", "stat"])
def test_file_exists_any_keeps_a_verified_alternative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blocked: str, witness: str, lookup: str
) -> None:
    repo = _make_repo(tmp_path, {blocked: "{}", witness: "{}", "empty": ""})
    _git(repo, "init", "-q")
    _git(repo, "add", blocked, witness, "empty")
    module = _load_checker()
    paths = ["LICENSE", "COPYING"]
    spec = {"paths": paths, "non_empty": lookup == "stat"}
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-LICENSE", "file-exists", **spec),
            _criterion("ALL", "file-exists", match="all", **spec),
            _criterion("PARSE", "file-exists", parses="json", **spec),
            _criterion(
                "NONE", "file-exists", paths=[blocked, "empty"], non_empty=True, on_empty="pass"
            ),
        ],
    )
    original = getattr(Path, lookup)

    def inspect(path: Path, *args: Any, **kwargs: Any) -> os.stat_result:
        if path == repo / blocked and kwargs.get("follow_symlinks", True):
            raise PermissionError("metadata denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, lookup, inspect)
    criteria = module.evaluate_repo(module.load_standard(standard), "A/R", repo)["criteria"]
    assert criteria["CORE-LICENSE"]["status"] == "pass"
    assert criteria["CORE-LICENSE"]["evidence"] == witness
    for key in ("ALL", "PARSE", "NONE"):
        assert criteria[key]["status"] == "unavailable"
        assert criteria[key]["evidence"] == f"{blocked}: stat failed"


@pytest.mark.parametrize(("kind", "invalid"), [("json", ""), ("yaml", "[")])
def test_file_exists_any_still_parses_every_match(tmp_path: Path, kind: str, invalid: str) -> None:
    repo = _make_repo(tmp_path, {"a": "{}", "b": invalid})
    rule = _criterion("PARSE", "file-exists", paths=["a", "b"], non_empty=True, parses=kind)
    module = _load_checker()
    standard = module.load_standard(_write_standard(tmp_path, [rule]))
    entry = module.evaluate_repo(standard, "A/R", repo)["criteria"]["PARSE"]
    assert entry["status"] == "fail"
    assert entry["evidence"] == f"b: invalid {kind.upper()}"


@pytest.mark.parametrize("kind", ["file-contains", "yaml-path"])
@pytest.mark.parametrize("match", ["any", "all"])
def test_stat_failure_keeps_independent_positive_witnesses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, match: str
) -> None:
    repo = _make_repo(tmp_path, {"a": "irrelevant", "b": "permissions: {}"})
    _git(repo, "init", "-q")
    _git(repo, "add", "a", "b")
    rule = (
        _criterion("TEXT", kind, paths=["a", "b"], regex="permissions", match=match)
        if kind == "file-contains"
        else _criterion("TEXT", kind, files=["a", "b"], require=["permissions"], match=match)
    )
    module = _load_checker()
    standard = module.load_standard(_write_standard(tmp_path, [rule]))
    lstat = Path.lstat

    def inspect(path: Path) -> os.stat_result:
        if path == repo / "a":
            raise PermissionError("metadata denied")
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", inspect)
    report = module.evaluate_repo(standard, "A/R", repo)
    assert report["criteria"]["TEXT"]["status"] == ("pass" if match == "any" else "unavailable")


def test_plain_directory_discovery_failure_is_not_an_empty_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_repo(tmp_path, {"blocked/data.json": "{}"})
    module = _load_checker()
    standard = _write_standard(
        tmp_path, [_criterion("JSON", "file-exists", paths=["blocked/*.json"], on_empty="pass")]
    )
    scandir = os.scandir

    def scan(path: Any) -> Any:
        if str(path) == str(repo / "blocked"):
            raise PermissionError("directory denied")
        return scandir(path)

    monkeypatch.setattr(os, "scandir", scan)
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"]["JSON"]["status"] == "unavailable"


def test_file_exists_glob_and_non_empty(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-DOC", "file-exists", paths=["docs/*.md"], non_empty=True)],
    )
    empty_repo = _make_repo(tmp_path, {"docs/empty.md": ""}, name="empty")
    filled_repo = _make_repo(tmp_path, {"docs/full.md": "content\n"}, name="filled")
    module = _load_checker()

    empty_report = module.evaluate_repo(
        module.load_standard(standard),
        "ActiveInferenceInstitute/example",
        empty_repo,
    )
    filled_report = module.evaluate_repo(
        module.load_standard(standard),
        "ActiveInferenceInstitute/example",
        filled_repo,
    )
    assert empty_report["criteria"]["CORE-DOC"]["status"] == "fail"
    assert filled_report["criteria"]["CORE-DOC"]["status"] == "pass"


def test_file_exists_match_all_non_empty_fails_on_any_empty_file(tmp_path: Path) -> None:
    """``match: all`` + ``non_empty`` fails when any matched path is empty.

    ``ORG-COMMUNITY-HEALTH`` is the shipped criterion using this combination:
    all ten community-health files must be present *and* non-empty, so an
    emptied file must fail rather than be silently dropped from the count.
    """
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "ORG-COMMUNITY-HEALTH",
                "file-exists",
                match="all",
                paths=["README.md", "SECURITY.md"],
                non_empty=True,
            )
        ],
    )
    empty = _make_repo(tmp_path, {"README.md": "", "SECURITY.md": "report\n"}, name="empty")
    filled = _make_repo(tmp_path, {"README.md": "readme\n", "SECURITY.md": "report\n"}, name="full")
    module = _load_checker()

    empty_result = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", empty
    )["criteria"]["ORG-COMMUNITY-HEALTH"]
    assert empty_result["status"] == "fail", empty_result["evidence"]
    assert empty_result["evidence"] == "empty files: README.md"

    filled_result = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", filled
    )["criteria"]["ORG-COMMUNITY-HEALTH"]
    assert filled_result["status"] == "pass", filled_result["evidence"]

    shipped = module.load_standard(SHIPPED_STANDARD).criteria_by_id["ORG-COMMUNITY-HEALTH"]
    assert shipped.spec.get("match") == "all"
    assert shipped.spec.get("non_empty") is True


def test_git_file_discovery_failure_is_unavailable_not_waivable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed ls-files must not admit the tempting untracked files on disk."""
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion("CORE-TEXT", "file-contains", paths=["README.md"], regex="proof"),
            _criterion("CORE-YAML", "yaml-path", files=["ci.yml"], require=["jobs"]),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "proof\n", "ci.yml": "jobs: {}\n"})
    _write_manifest(
        repo,
        {
            "tier": "core",
            "waivers": [
                {"criterion": "CORE-README", "reason": "cannot excuse unavailable discovery"}
            ],
        },
    )
    module = _load_checker()

    def git_output(path: Path, arguments: list[str], timeout: int = 30) -> str | None:
        if arguments == ["rev-parse", "--show-toplevel"]:
            return str(repo) + "\n"
        return None

    monkeypatch.setattr(module, "_git_output", git_output)
    report = module.build_single_report(
        module.load_standard(standard),
        "A/R",
        repo,
        tier=None,
        github=False,
        today=module.date(2026, 11, 13),
        github_client=None,
    )
    measured = report["repos"]["A/R"]
    assert measured["tier"] == "unknown"
    for entry in measured["criteria"].values():
        assert entry["status"] == "unavailable", entry["evidence"]
        assert "git ls-files" in entry["evidence"]
    assert module.gate_exit_code(report) == 3


def test_successful_empty_git_index_does_not_walk_untracked_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {"README.md": "not tracked\n"})
    module = _load_checker()

    def git_output(path: Path, arguments: list[str], timeout: int = 30) -> str | None:
        if arguments == ["rev-parse", "--show-toplevel"]:
            return str(repo) + "\n"
        if arguments == ["ls-files", "-z"]:
            return ""
        return None

    monkeypatch.setattr(module, "_git_output", git_output)
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"]["CORE-README"]["status"] == "fail"


@pytest.mark.parametrize("scenario", ["unreadable", "oversized", "null", "tilde", "malformed"])
def test_file_exists_yaml_distinguishes_unavailable_null_and_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-YAML",
                "file-exists",
                paths=["document.yml"],
                non_empty=True,
                parses="yaml",
                blocking=False,
            ),
            _criterion("CORE-MISSING", "file-exists", paths=["missing.txt"]),
        ],
    )
    content = {
        "unreadable": "null\n",
        "oversized": "null\n",
        "null": "null\n",
        "tilde": "~\n",
        "malformed": "[unclosed\n",
    }[scenario]
    repo = _make_repo(tmp_path, {"document.yml": content})
    module = _load_checker()
    target = repo / "document.yml"
    if scenario == "oversized":
        target.write_text("#" + "x" * module.MAX_TEXT_BYTES + "\n", encoding="utf-8")
    elif scenario == "unreadable":
        read_text = Path.read_text

        def read_or_deny(path: Path, *args: Any, **kwargs: Any) -> str:
            if path == target:
                raise PermissionError("fixture denies document read")
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read_or_deny)
    if scenario in ("unreadable", "oversized"):
        _write_manifest(
            repo,
            {"waivers": [{"criterion": "CORE-YAML", "reason": "cannot waive unavailable reads"}]},
        )
    report = module.build_single_report(
        module.load_standard(standard),
        "A/R",
        repo,
        tier=None,
        github=False,
        today=module.date(2026, 11, 13),
        github_client=None,
    )
    expected = {
        "unreadable": "unavailable",
        "oversized": "unavailable",
        "null": "pass",
        "tilde": "pass",
        "malformed": "fail",
    }[scenario]
    entry = report["repos"]["A/R"]["criteria"]["CORE-YAML"]
    assert entry["status"] == expected, entry["evidence"]
    assert module.gate_exit_code(report) == (3 if expected == "unavailable" else 1)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("package.json", '{"license": "MIT"}\n'),
        ("pyproject.toml", '[project]\nlicense = "MIT"\n'),
    ],
)
@pytest.mark.parametrize("admission", ["tracked", "untracked", "ignored"])
def test_manifest_license_uses_only_admitted_index_paths(
    tmp_path: Path, name: str, content: str, admission: str
) -> None:
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-LICENSE", "file-exists", paths=["LICENSE"], declared_in=[name])],
    )
    repo = _make_repo(
        tmp_path,
        {
            "README.md": "fixture\n",
            ".gitignore": name + "\n" if admission == "ignored" else "",
            name: content,
        },
    )
    _git(repo, "init", "-q")
    _git(repo, "add", "README.md", ".gitignore")
    if admission == "tracked":
        _git(repo, "add", name)
    module = _load_checker()
    entry = module.evaluate_repo(module.load_standard(standard), "A/R", repo)["criteria"][
        "CORE-LICENSE"
    ]
    assert entry["status"] == ("pass" if admission == "tracked" else "fail"), entry["evidence"]
    if admission == "tracked":
        assert entry["evidence"].startswith(name + ":")


@pytest.mark.parametrize(
    ("blocked", "witness"),
    [("package.json", "pyproject.toml"), ("pyproject.toml", "package.json")],
)
@pytest.mark.parametrize("failure", ["lstat", "read", "utf8", "oversized"])
def test_manifest_license_retains_a_witness_or_reports_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blocked: str, witness: str, failure: str
) -> None:
    module = _load_checker()
    shipped = module.load_standard(SHIPPED_STANDARD).criteria_by_id["CORE-LICENSE"]
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-LICENSE", "file-exists", **shipped.spec),
            _criterion(
                "UNKNOWN",
                "file-exists",
                path="LICENSE",
                declared_in=[blocked, "empty.json"],
                on_empty="pass",
            ),
            _criterion(
                "EMPTY",
                "file-exists",
                path="LICENSE",
                declared_in=["empty.json"],
                on_empty="not-applicable",
            ),
        ],
    )
    repo = _make_repo(
        tmp_path,
        {
            "package.json": '{"license": "MIT"}\n',
            "pyproject.toml": '[project]\nlicense = "MIT"\n',
            "empty.json": "{}",
        },
    )
    _git(repo, "init", "-q")
    _git(repo, "add", blocked, witness, "empty.json")
    target = repo / blocked
    if failure == "lstat":
        lstat = Path.lstat

        def inspect(path: Path) -> os.stat_result:
            if path == target:
                raise PermissionError("metadata denied")
            return lstat(path)

        monkeypatch.setattr(Path, "lstat", inspect)
    elif failure == "read":
        read_text = Path.read_text

        def read(path: Path, *args: Any, **kwargs: Any) -> str:
            if path == target:
                raise PermissionError("read denied")
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read)
    elif failure == "utf8":
        target.write_bytes(target.read_bytes().replace(b"MIT", b"MIT\xff"))
    else:
        monkeypatch.setattr(module, "MAX_TEXT_BYTES", 100)
        target.write_bytes(target.read_bytes() + b" " * 101)

    report = module.build_single_report(
        module.load_standard(standard),
        "A/R",
        repo,
        tier="core",
        github=False,
        today=None,
        github_client=None,
    )
    criteria = report["repos"]["A/R"]["criteria"]
    assert criteria["CORE-LICENSE"]["status"] == "pass"
    assert criteria["CORE-LICENSE"]["evidence"] == f"{witness}:license"
    assert criteria["UNKNOWN"]["status"] == "unavailable"
    assert criteria["UNKNOWN"]["evidence"].startswith(blocked + ":")
    assert criteria["EMPTY"]["status"] == "not-applicable"
    assert module.gate_exit_code(report) == 3


def test_manifest_license_can_only_replace_an_optional_inaccessible_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_repo(tmp_path, {"LICENSE": "{}", "package.json": '{"license":"MIT"}'})
    _git(repo, "init", "-q")
    _git(repo, "add", "LICENSE", "package.json")
    module = _load_checker()
    spec = {"path": "LICENSE", "declared_in": ["package.json"]}
    standard = _write_standard(
        tmp_path,
        [
            _criterion("ANY", "file-exists", **spec),
            _criterion("ALL", "file-exists", match="all", **spec),
            _criterion("PARSE", "file-exists", parses="json", **spec),
        ],
    )
    lstat = Path.lstat

    def inspect(path: Path) -> os.stat_result:
        if path == repo / "LICENSE":
            raise PermissionError("metadata denied")
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", inspect)
    criteria = module.evaluate_repo(module.load_standard(standard), "A/R", repo)["criteria"]
    assert criteria["ANY"]["status"] == "pass"
    assert criteria["ANY"]["evidence"] == "package.json:license"
    for key in ("ALL", "PARSE"):
        assert criteria[key]["status"] == "unavailable"
        assert criteria[key]["evidence"] == "LICENSE: stat failed"


@pytest.mark.parametrize(
    ("manifest", "tier", "error"),
    [
        ({"tier": "unknown"}, None, "declares unknown tier"),
        (
            {"waivers": [{"criterion": "CORE-README", "reason": ""}]},
            None,
            "requires a non-empty reason",
        ),
        ({}, "unknown", "unknown tier"),
    ],
)
def test_unavailable_git_index_does_not_hide_configuration_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    manifest: dict[str, Any],
    tier: str | None,
    error: str,
) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {"README.md": "untracked\n"})
    _write_manifest(repo, manifest)
    module = _load_checker()

    def git_output(path: Path, arguments: list[str], timeout: int = 30) -> str | None:
        return str(repo) + "\n" if arguments == ["rev-parse", "--show-toplevel"] else None

    monkeypatch.setattr(module, "_git_output", git_output)
    args = _repo_args(repo, standard, "--json", "--check")
    if tier is not None:
        args += ("--tier", tier)
    assert module.main([str(arg) for arg in args]) == 2
    output = capsys.readouterr()
    assert error in output.err
    assert output.out == ""


def test_file_contains_reports_relative_path_and_line(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-COMMANDS", "file-contains", paths=["README.md"], all_of=["pytest"])],
    )
    repo = _make_repo(tmp_path, {"README.md": "# Title\n\nRun with pytest.\n"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-COMMANDS"
    ]
    assert criterion["status"] == "pass"
    assert criterion["evidence"] == "README.md:3"
    assert str(tmp_path) not in criterion["evidence"]


def test_file_contains_match_all_reports_path_and_line(tmp_path: Path) -> None:
    """The ``match: all`` pass keeps the documented ``path:line`` evidence."""
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-COMMANDS",
                "file-contains",
                match="all",
                paths=["docs/*.md"],
                all_of=["pytest"],
            )
        ],
    )
    repo = _make_repo(
        tmp_path,
        {"docs/a.md": "# A\n\nRun with pytest.\n", "docs/b.md": "pytest\n"},
    )
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-COMMANDS"
    ]
    assert criterion["status"] == "pass"
    assert criterion["evidence"] == "docs/a.md:3"
    assert str(tmp_path) not in criterion["evidence"]


@pytest.mark.parametrize("unknown_first", [True, False])
@pytest.mark.parametrize("case", ["text", "yaml-path", "json", "yaml", "empty", "missing"])
def test_unavailable_across_required_files_cannot_be_waived(
    tmp_path: Path, case: str, unknown_first: bool
) -> None:
    """Order of a definite failure and an unmeasurable input cannot certify the gate."""
    module = _load_checker()
    unknown, failed = ("a", "b") if unknown_first else ("b", "a")
    files = {unknown: "x" * (module.MAX_TEXT_BYTES + 1)}
    if case != "missing":
        files[failed] = {"empty": "", "yaml-path": "jobs: {}"}.get(case, "[")
    repo = _make_repo(tmp_path, files)
    paths = ["a", "b"]
    if case == "text":
        rule = _criterion("BOTH", "file-contains", match="all", paths=paths, regex="required")
    elif case == "yaml-path":
        rule = _criterion("BOTH", "yaml-path", files=paths, require=["permissions"])
    else:
        rule = _criterion(
            "BOTH",
            "file-exists",
            match="all",
            paths=paths,
            non_empty=True,
            parses="json" if case == "json" else "yaml",
        )
    standard = _write_standard(tmp_path, [rule])
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "BOTH", "reason": "transition period"}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, (result.stdout, result.stderr)
    report = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]
    assert report["criteria"]["BOTH"]["status"] == "unavailable"
    assert report["criteria"]["BOTH"]["evidence"].startswith(unknown + ":")
    assert report["summary"]["waived"] == 0


@pytest.mark.parametrize("kind", ["json", "yaml", "text"])
def test_undecodable_bytes_are_not_successful_evidence(tmp_path: Path, kind: str) -> None:
    repo = _make_repo(tmp_path, {})
    (repo / "data").write_bytes(b'{"key":"required\xff"}')
    rule = (
        _criterion("VALID", "file-contains", path="data", regex="required")
        if kind == "text"
        else _criterion("VALID", "file-exists", path="data", parses=kind)
    )
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, (result.stdout, result.stderr)


@pytest.mark.parametrize("kind", ["json", "yaml"])
def test_readable_malformed_file_still_fails(tmp_path: Path, kind: str) -> None:
    repo = _make_repo(tmp_path, {"data": "["})
    rule = _criterion("VALID", "file-exists", path="data", parses=kind)
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 1, (result.stdout, result.stderr)


def test_any_valid_document_still_supplies_evidence(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path, {"a": "[", "b": "permissions: {}"})
    rule = _criterion("ANY", "yaml-path", match="any", files=["a", "b"], require=["permissions"])
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 0, (result.stdout, result.stderr)


def test_file_contains_absent_path_is_fail_and_waivable(tmp_path: Path) -> None:
    """An absent path is a definite ``fail``, never ``unavailable``.

    ``standards/README.md`` documents this, and the waiver path depends on it: a
    waiver only converts ``fail`` to ``waived``. Reporting ``unavailable`` would
    make an absent file permanently unwaivable.
    """
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-READINESS", "file-contains", paths=[".aii/readiness.json"], regex="x")],
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    module = _load_checker()

    absent = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", repo
    )["criteria"]["CORE-READINESS"]
    assert absent["status"] == "fail", absent["evidence"]

    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "CORE-READINESS", "reason": "not adopted yet"}],
        },
    )
    waived = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", repo
    )["criteria"]["CORE-READINESS"]
    assert waived["status"] == "waived", waived["evidence"]
    assert "not adopted yet" in waived["evidence"]


def test_file_contains_forbid_rejects_forbidden_pattern(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "PY-RUFF-EXTEND",
                "file-contains",
                paths=["pyproject.toml"],
                all_of=[r"extend-select\s*="],
                forbid=r"(?m)^\s*select\s*=",
            )
        ],
    )
    bad = _make_repo(
        tmp_path,
        {"pyproject.toml": '[tool.ruff]\nselect = ["E"]\nextend-select = ["B"]\n'},
        name="bad",
    )
    good = _make_repo(
        tmp_path,
        {"pyproject.toml": '[tool.ruff]\nextend-select = ["B"]\n'},
        name="good",
    )
    module = _load_checker()
    bad_report = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", bad
    )
    good_report = module.evaluate_repo(
        module.load_standard(standard), "ActiveInferenceInstitute/example", good
    )
    assert bad_report["criteria"]["PY-RUFF-EXTEND"]["status"] == "fail"
    assert good_report["criteria"]["PY-RUFF-EXTEND"]["status"] == "pass"


def test_file_contains_floor_in_ci(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "PY-PYTHON-FLOOR", "file-contains", paths=["pyproject.toml"], floor_in_ci=True
            )
        ],
    )
    files = {
        "pyproject.toml": '[project]\nrequires-python = ">=3.12"\n',
        ".github/workflows/ci.yml": "python-version: ['3.12']\n",
    }
    matching = _make_repo(tmp_path, files, name="matching")
    mismatched = _make_repo(
        tmp_path,
        {
            "pyproject.toml": '[project]\nrequires-python = ">=3.12"\n',
            ".github/workflows/ci.yml": "python-version: ['3.11']\n",
        },
        name="mismatched",
    )
    module = _load_checker()
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", matching)["criteria"][
            "PY-PYTHON-FLOOR"
        ]["status"]
        == "pass"
    )
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", mismatched)["criteria"][
            "PY-PYTHON-FLOOR"
        ]["status"]
        == "fail"
    )


@pytest.mark.parametrize("witness", [True, False])
@pytest.mark.parametrize(("blocked", "bad_read"), [("a.yml", False), ("z.yaml", True)])
def test_cross_file_witnesses_survive_workflow_metadata_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, witness: bool, blocked: str, bad_read: bool
) -> None:
    module = _load_checker()
    standard = _write_standard(
        tmp_path,
        [
            _criterion("FLOOR", "file-contains", path="pyproject.toml", floor_in_ci=True),
            _criterion("HOST", "file-contains", path="CNAME", cname_match=True),
            _criterion("NODE", "file-contains", path=".nvmrc", node_pin=True),
            _criterion(
                "COVER", "file-contains", path="pyproject.toml", coverage_threshold_match=True
            ),
        ],
    )
    declarations = (
        "python: '3.12'\nnode: '22'\nhost: example.org\nrun: pytest --cov-fail-under=90\n"
    )
    denied = f".github/workflows/{blocked}"
    repo = _make_repo(
        tmp_path,
        {
            "pyproject.toml": 'requires-python = ">=3.12"\nfail_under = 90\n',
            "CNAME": "example.org\n",
            ".nvmrc": "22\n",
            denied: declarations,
            ".github/workflows/ci.yml": declarations if witness else "run: pytest\n",
        },
    )
    if bad_read:
        (repo / ".github/workflows/bad.yml").write_bytes(b"\xff")
    lstat = Path.lstat

    def inspect(path: Path) -> os.stat_result:
        if path == repo / denied:
            raise PermissionError("metadata denied")
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", inspect)
    criteria = module.evaluate_repo(module.load_standard(standard), "A/R", repo)["criteria"]
    for key in ("FLOOR", "HOST", "NODE"):
        assert criteria[key]["status"] == ("pass" if witness else "unavailable")
    assert criteria["COVER"]["status"] == "unavailable"
    assert denied in criteria["COVER"]["evidence"]
    if bad_read:
        assert ".github/workflows/bad.yml" in criteria["COVER"]["evidence"]


@pytest.mark.parametrize(
    ("declared", "enforced", "expected"),
    [
        ("90", "90", "pass"),
        ("90", "89", "fail"),
        ("90.5", "90.9", "fail"),
        ("90", "90.0", "pass"),
        ("90.500", "90.5", "pass"),
        ("90.5", "90.05", "fail"),
        ("90.5", "9.05e1", "pass"),
        ("90.00000000000000001", "90.00000000000000002", "fail"),
        ("9_0", "80", "fail"),
        ("9_0", "90", "pass"),
        ("9_0.5_0", "90.5", "pass"),
        ("9_0.5", "90.9", "fail"),
        ("9.0e+1_0", "9e10", "pass"),
        ("90", "9_0", "pass"),
        (None, None, "not-applicable"),
        ("90.5", None, "not-applicable"),
        (None, "90.5", "not-applicable"),
        ("9_0", None, "not-applicable"),
        (None, "9_0", "not-applicable"),
    ],
)
@pytest.mark.parametrize(
    "ci_template",
    [
        "run: pytest --cov-fail-under={threshold}\n",
        "run: pytest --cov-fail-under {threshold}\n",
        "fail_under = {threshold}\n",
    ],
)
def test_coverage_threshold_match(
    tmp_path: Path,
    declared: str | None,
    enforced: str | None,
    expected: str,
    ci_template: str,
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "PY-COVERAGE-MATCH",
                "file-contains",
                paths=["pyproject.toml"],
                coverage_threshold_match=True,
            )
        ],
    )
    declaration = f"fail_under = {declared}\n" if declared is not None else ""
    enforcement = (
        ci_template.format(threshold=enforced) if enforced is not None else "run: pytest\n"
    )
    repo = _make_repo(
        tmp_path,
        {
            "pyproject.toml": "[tool.coverage.report]\n" + declaration,
            ".github/workflows/ci.yml": enforcement,
        },
    )
    module = _load_checker()
    report = module.build_single_report(
        module.load_standard(standard),
        "A/R",
        repo,
        tier=None,
        github=False,
        today=None,
        github_client=None,
    )
    entry = report["repos"]["A/R"]["criteria"]["PY-COVERAGE-MATCH"]
    assert entry["status"] == expected, entry["evidence"]
    assert module.gate_exit_code(report) == (1 if expected == "fail" else 0)
    if expected == "fail":
        assert entry["evidence"] == f"pyproject.toml says {declared}; CI enforces {enforced}"


def test_yaml_path_resolves_workflow_trigger(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-CI-ON",
                "yaml-path",
                files=[".github/workflows/*.yml"],
                require=["on.pull_request"],
            )
        ],
    )
    repo = _make_repo(
        tmp_path,
        {
            ".github/workflows/ci.yml": (
                "on: [push, pull_request]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
            )
        },
    )
    module = _load_checker()
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"]["CORE-CI-ON"]["status"] == "pass"
    assert report["criteria"]["CORE-CI-ON"]["evidence"].startswith(".github/workflows/ci.yml")


def test_yaml_path_wildcard_requires_every_job_timeout(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-CI-TIMEOUT",
                "yaml-path",
                files=[".github/workflows/*.yml"],
                require=["jobs.*.timeout-minutes"],
            )
        ],
    )
    missing = _make_repo(
        tmp_path,
        {
            ".github/workflows/ci.yml": (
                "on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n  b:\n"
                "    runs-on: ubuntu-latest\n    timeout-minutes: 10\n"
            )
        },
        name="missing",
    )
    complete = _make_repo(
        tmp_path,
        {
            ".github/workflows/ci.yml": (
                "on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    timeout-minutes: 10\n"
                "  b:\n    runs-on: ubuntu-latest\n    timeout-minutes: 10\n"
            )
        },
        name="complete",
    )
    module = _load_checker()
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", missing)["criteria"][
            "CORE-CI-TIMEOUT"
        ]["status"]
        == "fail"
    )
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", complete)["criteria"][
            "CORE-CI-TIMEOUT"
        ]["status"]
        == "pass"
    )


def test_yaml_path_malformed_document_is_unavailable_not_pass(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-CI-ON", "yaml-path", files=[".github/workflows/*.yml"], require=["on"])],
    )
    repo = _make_repo(tmp_path, {".github/workflows/ci.yml": "on: [unclosed\n"})
    module = _load_checker()
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"]["CORE-CI-ON"]["status"] == "unavailable"


def test_yaml_path_dependabot_ecosystem(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-DEPENDABOT-ECOSYSTEM",
                "yaml-path",
                files=[".github/dependabot.yml"],
                ecosystems={"uv.lock": "uv", "package-lock.json": "npm"},
            )
        ],
    )
    wrong = _make_repo(
        tmp_path,
        {
            "uv.lock": "version = 1\n",
            ".github/dependabot.yml": (
                "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n"
            ),
        },
        name="wrong",
    )
    right = _make_repo(
        tmp_path,
        {
            "uv.lock": "version = 1\n",
            ".github/dependabot.yml": (
                "version: 2\nupdates:\n  - package-ecosystem: uv\n    directory: /\n"
            ),
        },
        name="right",
    )
    module = _load_checker()
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", wrong)["criteria"][
            "CORE-DEPENDABOT-ECOSYSTEM"
        ]["status"]
        == "fail"
    )
    assert (
        module.evaluate_repo(module.load_standard(standard), "A/R", right)["criteria"][
            "CORE-DEPENDABOT-ECOSYSTEM"
        ]["status"]
        == "pass"
    )


DEPENDABOT_HEADER = "version: 2\nupdates:\n"


def _dependabot(*ecosystems: str) -> str:
    return DEPENDABOT_HEADER + "".join(
        f"  - package-ecosystem: {ecosystem}\n    directory: /\n" for ecosystem in ecosystems
    )


def _ecosystem_standard(
    tmp_path: Path,
    ecosystems: dict[str, str],
    precedence: list[list[str]] | None = None,
    *,
    name: str = "tiers.yaml",
) -> Path:
    spec: dict[str, Any] = {
        "files": [".github/dependabot.yml"],
        "ecosystems": ecosystems,
    }
    if precedence is not None:
        spec["precedence"] = precedence
    return _write_standard(
        tmp_path,
        [_criterion("CORE-DEPENDABOT-ECOSYSTEM", "yaml-path", **spec)],
        name=name,
    )


def _ecosystem_status(standard: Path, repo: Path) -> dict[str, str]:
    module = _load_checker()
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    return report["criteria"]["CORE-DEPENDABOT-ECOSYSTEM"]


PYTHON_LOCKS = {"uv.lock": "uv", "requirements.txt": "pip"}
PYTHON_PRECEDENCE = [["uv.lock"], ["requirements.txt"]]


def test_dependabot_ecosystem_prefers_package_manager_lockfile_over_requirements(
    tmp_path: Path,
) -> None:
    """requirements.txt is legacy: uv.lock decides when both are present."""
    standard = _ecosystem_standard(tmp_path, PYTHON_LOCKS, PYTHON_PRECEDENCE)
    files = {
        "uv.lock": "version = 1\n",
        "requirements.txt": "# generated from pyproject.toml; uv.lock is authoritative\n",
    }
    uv_watched = _make_repo(
        tmp_path, {**files, ".github/dependabot.yml": _dependabot("github-actions", "uv")}, "uv"
    )
    pip_only = _make_repo(
        tmp_path, {**files, ".github/dependabot.yml": _dependabot("github-actions", "pip")}, "pip"
    )

    watched = _ecosystem_status(standard, uv_watched)
    assert watched["status"] == "pass", watched["evidence"]
    assert "uv.lock is watched as uv" in watched["evidence"]
    assert "requirements.txt" in watched["evidence"]

    unwatched = _ecosystem_status(standard, pip_only)
    assert unwatched["status"] == "fail", unwatched["evidence"]
    assert "uv.lock needs ecosystem uv" in unwatched["evidence"]


def test_dependabot_ecosystem_requires_every_real_lockfile(tmp_path: Path) -> None:
    """package-lock.json and uv.lock are both real; npm-only must not pass."""
    ecosystems = {"uv.lock": "uv", "package-lock.json": "npm"}
    standard = _ecosystem_standard(
        tmp_path,
        ecosystems,
        [["uv.lock", "package-lock.json"]],
    )
    files = {"uv.lock": "version = 1\n", "package-lock.json": "{}\n"}
    npm_only = _make_repo(
        tmp_path, {**files, ".github/dependabot.yml": _dependabot("npm")}, "npm-only"
    )
    both = _make_repo(
        tmp_path, {**files, ".github/dependabot.yml": _dependabot("uv", "npm")}, "both"
    )

    unwatched = _ecosystem_status(standard, npm_only)
    assert unwatched["status"] == "fail", unwatched["evidence"]
    assert "uv.lock needs ecosystem uv" in unwatched["evidence"]

    watched = _ecosystem_status(standard, both)
    assert watched["status"] == "pass", watched["evidence"]
    assert "package-lock.json is watched as npm" in watched["evidence"]
    assert "uv.lock is watched as uv" in watched["evidence"]


def test_dependabot_ecosystem_single_lockfile_repository(tmp_path: Path) -> None:
    """A repository with one lockfile still requires exactly that ecosystem."""
    standard = _ecosystem_standard(tmp_path, PYTHON_LOCKS, PYTHON_PRECEDENCE)
    requirements_only = _make_repo(
        tmp_path,
        {
            "requirements.txt": "numpy\n",
            ".github/dependabot.yml": _dependabot("pip"),
        },
        "requirements",
    )
    dropped = _make_repo(
        tmp_path,
        {
            "requirements.txt": "numpy\n",
            ".github/dependabot.yml": _dependabot("uv"),
        },
        "requirements-uv",
    )
    uv_only = _make_repo(
        tmp_path,
        {"uv.lock": "version = 1\n", ".github/dependabot.yml": _dependabot("uv")},
        "uv",
    )

    assert _ecosystem_status(standard, requirements_only)["status"] == "pass"
    assert _ecosystem_status(standard, dropped)["status"] == "fail"
    assert _ecosystem_status(standard, uv_only)["status"] == "pass"


def test_dependabot_ecosystem_reads_lockfiles_from_the_tracked_index(tmp_path: Path) -> None:
    """A gitignored lockfile on disk is not a lockfile GitHub can see.

    Presence follows the same tracked-index rule as every other kind. ``pymdp``
    keeps an untracked ``uv.lock`` on disk; it must never be cited as watched,
    and a repository with no tracked lockfile fails with that fact stated.
    """
    standard = _ecosystem_standard(tmp_path, PYTHON_LOCKS, PYTHON_PRECEDENCE)

    legacy = _make_repo(
        tmp_path,
        {
            ".gitignore": "uv.lock\n",
            "uv.lock": "version = 1\n",
            "requirements.txt": "numpy\n",
            ".github/dependabot.yml": _dependabot("pip"),
        },
        "legacy",
    )
    ignored_only = _make_repo(
        tmp_path,
        {
            ".gitignore": "uv.lock\n",
            "uv.lock": "version = 1\n",
            ".github/dependabot.yml": _dependabot("uv"),
        },
        "ignored",
    )
    for repo in (legacy, ignored_only):
        _git(repo, "init", "-q")
        _git(repo, "add", ".")

    selected = _ecosystem_status(standard, legacy)
    assert selected["status"] == "pass", selected["evidence"]
    assert "requirements.txt is watched as pip" in selected["evidence"]
    assert "uv.lock is watched" not in selected["evidence"]

    absent = _ecosystem_status(standard, ignored_only)
    assert absent["status"] == "fail", absent["evidence"]
    assert "no tracked lock file matches a known ecosystem" in absent["evidence"]
    assert "untracked on disk: uv.lock" in absent["evidence"]


@pytest.mark.parametrize(
    "order",
    [
        ("uv.lock", "requirements.txt"),
        ("requirements.txt", "uv.lock"),
    ],
)
def test_dependabot_ecosystem_never_selects_by_sort_or_declaration_order(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    """Selection follows precedence, so neither alphabetical nor file order decides."""
    ecosystems = {lockfile: PYTHON_LOCKS[lockfile] for lockfile in order}
    standard = _ecosystem_standard(tmp_path, ecosystems, PYTHON_PRECEDENCE)
    repo = _make_repo(
        tmp_path,
        {
            "uv.lock": "version = 1\n",
            "requirements.txt": "# legacy\n",
            ".github/dependabot.yml": _dependabot("pip"),
        },
        "repo-" + "-".join(order),
    )

    result = _ecosystem_status(standard, repo)
    assert result["status"] == "fail", (order, result["evidence"])
    assert "uv.lock needs ecosystem uv" in result["evidence"]


@pytest.mark.parametrize(
    "spec",
    [
        {"ecosystems": PYTHON_LOCKS, "precedence": [["uv.lock"], ["unknown.lock"]]},
        {"ecosystems": PYTHON_LOCKS, "precedence": [["uv.lock"]]},
        {"ecosystems": PYTHON_LOCKS, "precedence": [["uv.lock"], ["uv.lock", "requirements.txt"]]},
        {"ecosystems": PYTHON_LOCKS, "precedence": []},
        {"ecosystems": PYTHON_LOCKS, "precedence": [["uv.lock"], ["requirements.txt"], []]},
        {"ecosystems": {"uv.lock": ""}, "precedence": None},
    ],
)
def test_dependabot_ecosystem_precedence_is_validated(tmp_path: Path, spec: dict[str, Any]) -> None:
    """A precedence that does not cover the declared lockfiles exactly is exit 2."""
    criterion_spec = {key: value for key, value in spec.items() if value is not None}
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-DEPENDABOT-ECOSYSTEM", "yaml-path", files=["dependabot.yml"], **criterion_spec
            )
        ],
    )
    module = _load_checker()
    with pytest.raises(module.ConfigError):
        module.load_standard(standard)


def test_command_pass_fail_and_missing_tool(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CMD-TRUE", "command", command=["true"]),
            _criterion("CMD-FALSE", "command", command=["false"]),
            _criterion(
                "CMD-MISSING",
                "command",
                command=["definitely-not-an-installed-tool-xyz", "--version"],
            ),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, result.stderr
    criteria = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"]
    assert criteria["CMD-TRUE"]["status"] == "pass"
    assert criteria["CMD-FALSE"]["status"] == "fail"
    assert criteria["CMD-MISSING"]["status"] == "unavailable"
    assert criteria["CMD-MISSING"]["status"] != "pass"


def test_github_api_without_flag_is_unavailable_not_pass(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-INHERIT-SECURITY",
                "github-api",
                blocking=True,
                endpoints=["repos/{repo}/contents/SECURITY.md"],
            )
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    module = _load_checker()

    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"]["CORE-INHERIT-SECURITY"]["status"] == "unavailable"
    assert report["criteria"]["CORE-INHERIT-SECURITY"]["status"] != "pass"

    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-INHERIT-SECURITY"
    ]
    assert criterion["status"] == "unavailable"


def test_github_api_with_fake_client(tmp_path: Path) -> None:
    class FakeClient:
        def __init__(self, statuses: dict[str, int]) -> None:
            self.statuses = statuses

        def get(self, endpoint: str) -> int:
            return self.statuses.get(endpoint, 404)

    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-INHERIT-SECURITY",
                "github-api",
                endpoints=["repos/{repo}/contents/SECURITY.md"],
            )
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    module = _load_checker()
    loaded = module.load_standard(standard)

    passing = module.evaluate_repo(
        loaded,
        "A/R",
        repo,
        github=True,
        github_client=FakeClient({"repos/A/R/contents/SECURITY.md": 200}),
    )
    missing = module.evaluate_repo(loaded, "A/R", repo, github=True, github_client=FakeClient({}))
    forbidden = module.evaluate_repo(
        loaded,
        "A/R",
        repo,
        github=True,
        github_client=FakeClient({"repos/A/R/contents/SECURITY.md": 403}),
    )
    assert passing["criteria"]["CORE-INHERIT-SECURITY"]["status"] == "pass"
    assert missing["criteria"]["CORE-INHERIT-SECURITY"]["status"] == "fail"
    assert forbidden["criteria"]["CORE-INHERIT-SECURITY"]["status"] == "unavailable"


class _StatusClient:
    def __init__(self, statuses: dict[str, int]) -> None:
        self.statuses = statuses

    def get(self, endpoint: str) -> int:
        return self.statuses.get(endpoint, 404)


@pytest.mark.parametrize(
    ("criterion_id", "endpoint"),
    [
        (
            "CORE-INHERIT-SECURITY",
            "repos/ActiveInferenceInstitute/example/contents/.github/SECURITY.md",
        ),
        (
            "CORE-INHERIT-CONTRIBUTING",
            "repos/ActiveInferenceInstitute/example/contents/docs/CONTRIBUTING.md",
        ),
        (
            "CORE-INHERIT-SECURITY",
            "repos/ActiveInferenceInstitute/.github/contents/.github/SECURITY.md",
        ),
        (
            "CORE-INHERIT-CONTRIBUTING",
            "repos/ActiveInferenceInstitute/.github/contents/docs/CONTRIBUTING.md",
        ),
    ],
)
def test_supported_community_health_locations_satisfy_inheritance(
    tmp_path: Path, criterion_id: str, endpoint: str
) -> None:
    """GitHub's .github/ and docs/ default locations are accepted."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    report = module.evaluate_repo(
        standard,
        "ActiveInferenceInstitute/example",
        repo,
        github=True,
        github_client=_StatusClient({endpoint: 200}),
    )
    assert report["criteria"][criterion_id]["status"] == "pass"


def test_org_default_codeowners_does_not_satisfy_a_repository(tmp_path: Path) -> None:
    """CODEOWNERS is repository-scoped and is never inherited from .github."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    report = module.evaluate_repo(
        standard,
        "ActiveInferenceInstitute/example",
        repo,
        github=True,
        github_client=_StatusClient(
            {"repos/ActiveInferenceInstitute/.github/contents/.github/CODEOWNERS": 200}
        ),
    )
    assert report["criteria"]["CORE-INHERIT-CODEOWNERS"]["status"] == "fail"


# ---------------------------------------------------------------------------
# Determinism
# ---------------------------------------------------------------------------


def test_determinism_two_json_runs_are_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion("CORE-GITIGNORE", "file-exists", paths=[".gitignore"]),
        ],
    )
    repo_a = _make_repo(tmp_path, {"README.md": "a\n", ".gitignore": "*.pyc\n"}, name="repo-a")
    repo_b = _make_repo(tmp_path, {"README.md": "b\n"}, name="repo-b")
    scope = _write_scope(tmp_path, [("zeta", "repo-b"), ("alpha", "repo-a")])

    first = _run_cli(
        "--all", "--scope", scope, "--root", tmp_path, "--standard", standard, "--json"
    )
    monkeypatch.chdir(tmp_path)
    second = _run_cli("--all", "--scope", scope, "--standard", standard, "--json")
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert first.stdout == second.stdout
    assert str(tmp_path) not in first.stdout
    assert str(repo_a) not in first.stdout
    assert str(repo_b) not in first.stdout

    report = json.loads(first.stdout)
    assert list(report["repos"]) == [
        "ActiveInferenceInstitute/alpha",
        "ActiveInferenceInstitute/zeta",
    ]
    canonical = json.dumps(report, indent=2, sort_keys=True) + "\n"
    assert first.stdout == canonical


# ---------------------------------------------------------------------------
# Exit codes
# ---------------------------------------------------------------------------


def test_exit_code_zero_when_all_blocking_pass(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion("CORE-DOC", "file-exists", paths=["missing.md"], blocking=False),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--check"))
    assert result.returncode == 0, result.stderr


def test_exit_code_one_when_blocking_fails(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    result = _run_cli(*_repo_args(repo, standard, "--check"))
    assert result.returncode == 1, result.stderr


def test_exit_code_three_when_blocking_is_unavailable(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion(
                "CMD-MISSING",
                "command",
                command=["definitely-not-an-installed-tool-xyz"],
            ),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--check"))
    assert result.returncode == 3, result.stderr


def test_exit_code_three_when_a_non_blocking_criterion_is_unavailable(tmp_path: Path) -> None:
    """``--check`` certifies measurement as well as compliance.

    An unevaluable *non-blocking* criterion still leaves the run uncertifiable
    (exit 3): ``blocking`` decides whether a definite failure is fatal, never
    whether an unmeasurable criterion can be certified.  This is why an offline
    ``--check`` on the org repository returns 3 for its non-blocking
    ``CORE-INHERIT-*`` github-api criteria.
    """
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion(
                "CMD-MISSING",
                "command",
                command=["definitely-not-an-installed-tool-xyz"],
                blocking=False,
            ),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--check"))
    assert result.returncode == 3, result.stderr


def test_report_mode_exits_zero_and_still_records_failures(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-README"
    ]
    assert criterion["status"] == "fail"


def test_exit_code_two_on_usage_error(tmp_path: Path) -> None:
    """Usage errors reach argparse (missing path) or argument validation (absent path).

    The standard is valid on purpose: an empty catalogue would fail early in
    ``load_standard`` and never exercise the argument handling these cases own.
    """
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    assert repo.is_dir()

    missing_path = _run_cli(
        "--repo", "ActiveInferenceInstitute/example", "--standard", standard, "--check"
    )
    assert missing_path.returncode == 2, missing_path.stderr
    assert "--path" in missing_path.stderr

    nonexistent = _run_cli(
        "--repo",
        "ActiveInferenceInstitute/example",
        "--path",
        tmp_path / "does-not-exist",
        "--standard",
        standard,
        "--check",
    )
    assert nonexistent.returncode == 2, nonexistent.stderr
    assert "repository path not found" in nonexistent.stderr

    nothing_selected = _run_cli("--standard", standard)
    assert nothing_selected.returncode == 2


def test_unknown_kind_is_a_hard_error_not_a_skip(tmp_path: Path) -> None:
    standard = _write_standard(tmp_path, [_criterion("BOGUS", "telepathy", paths=["README.md"])])
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 2, result.stderr
    assert "telepathy" in result.stderr
    assert "unknown" in result.stderr.lower()


def test_unknown_kind_in_shipped_standard_is_never_skipped(tmp_path: Path) -> None:
    document = {
        "schema": "aii-readiness-standard/v1",
        "version": "1.0.0",
        "tiers": {"core": {"title": "Core"}},
        "criteria": [
            {
                "id": "BOGUS",
                "title": "Bogus",
                "kind": "not-a-kind",
                "blocking": True,
                "within": ["core"],
                "spec": {},
            }
        ],
    }
    path = tmp_path / "bogus.yaml"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    module = _load_checker()
    with pytest.raises(module.ConfigError):
        module.load_standard(path)


# ---------------------------------------------------------------------------
# Waivers
# ---------------------------------------------------------------------------


def test_waiver_with_reason_turns_fail_into_waived(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "CORE-README", "reason": "generated by the org"}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 0, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-README"
    ]
    assert criterion["status"] == "waived"
    assert "generated by the org" in criterion["evidence"]


def test_waiver_without_reason_is_an_error(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "CORE-README"}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 2, result.stderr
    assert "reason" in result.stderr.lower()


def test_waiver_with_blank_reason_is_an_error(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "CORE-README", "reason": "   "}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 2, result.stderr
    assert "reason" in result.stderr.lower()


def test_expired_waiver_does_not_apply(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [
                {"criterion": "CORE-README", "reason": "temporary", "expires": "2020-01-01"}
            ],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check", "--today", "2026-11-07"))
    assert result.returncode == 1, result.stderr
    criterion = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-README"
    ]
    assert criterion["status"] == "fail"


def test_waiver_for_unknown_criterion_is_an_error(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {".gitignore": "*.pyc\n"})
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "NOPE", "reason": "typo"}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 2, result.stderr
    assert "NOPE" in result.stderr


# ---------------------------------------------------------------------------
# Tier applicability and classification
# ---------------------------------------------------------------------------


def test_criterion_outside_selected_tier_is_not_applicable(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion(
                "PY-UVLOCK",
                "file-exists",
                paths=["uv.lock"],
                within=("python-library",),
            ),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n", "index.html": "<html></html>\n"})
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "static-html"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    criteria = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"]
    assert criteria["PY-UVLOCK"]["status"] == "not-applicable"
    assert criteria["CORE-README"]["status"] == "pass"


def test_manifest_tier_is_reported_and_used(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion("CORE-README", "file-exists", paths=["README.md"]),
            _criterion("PY-UVLOCK", "file-exists", paths=["uv.lock"], within=("python-library",)),
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n", "uv.lock": "version = 1\n"})
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "python-library"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    report = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]
    assert report["tier"] == "python-library"
    assert report["tier_source"] == "manifest"
    assert report["criteria"]["PY-UVLOCK"]["status"] == "pass"


def test_classification_uses_tracked_files(tmp_path: Path) -> None:
    module = _load_checker()
    python_repo = _make_repo(
        tmp_path,
        {"pyproject.toml": "[project]\nname = 'x'\n", "x.py": "print(1)\n"},
        name="python",
    )
    _git(python_repo, "init", "-q")
    _git(python_repo, "add", ".")
    assert module.classify_tier(python_repo) == "python-library"

    bun_repo = _make_repo(
        tmp_path,
        {
            "package.json": '{"name": "x", "scripts": {"test": "bun test"}}\n',
            "bun.lock": "",
            "index.ts": "export {};\n",
        },
        name="bun",
    )
    _git(bun_repo, "init", "-q")
    _git(bun_repo, "add", ".")
    assert module.classify_tier(bun_repo) == "typescript-bun"

    assert (
        module.classify_tier(
            python_repo, repo_id="ActiveInferenceInstitute/.github", files=("pyproject.toml",)
        )
        == "org"
    )
    assert (
        module.classify_tier(python_repo, repo_id="OtherOwner/.github", files=("pyproject.toml",))
        == "python-library"
    )
    assert (
        module.classify_tier(
            python_repo, repo_id="OtherOwner/.github", files=("pyproject.toml",), org="OtherOwner"
        )
        == "org"
    )


def test_missing_working_copy_is_unavailable_in_all_mode(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    scope = _write_scope(tmp_path, [("ghost", "does-not-exist")])
    result = _run_cli(
        "--all", "--scope", scope, "--root", tmp_path, "--standard", standard, "--json"
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    row = report["repos"]["ActiveInferenceInstitute/ghost"]
    assert row["criteria"]["CORE-README"]["status"] == "unavailable"

    checked = _run_cli(
        "--all", "--scope", scope, "--root", tmp_path, "--standard", standard, "--check"
    )
    assert checked.returncode == 3


# ---------------------------------------------------------------------------
# Tier exclusions
# ---------------------------------------------------------------------------


def _excluded_standard(tmp_path: Path, *, reason: str = "workflow_call-only standard") -> Path:
    tiers = {
        "core": {"title": "Core"},
        "org": {
            "title": "Org",
            "includes": ["core"],
            "excludes": [{"criterion": "CORE-CI-ON", "reason": reason}],
        },
    }
    return _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-CI-ON",
                "yaml-path",
                files=[".github/workflows/*.yml"],
                match="any",
                require=["on.pull_request", "on.push"],
                on_empty="fail",
            )
        ],
        tiers=tiers,
    )


def test_tier_exclusion_reports_not_applicable_with_its_reason(tmp_path: Path) -> None:
    standard = _excluded_standard(tmp_path)
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "org"})

    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    entry = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-CI-ON"
    ]
    assert entry["status"] == "not-applicable"
    assert "workflow_call-only standard" in entry["evidence"]

    checked = _run_cli(*_repo_args(repo, standard, "--check"))
    assert checked.returncode == 0, checked.stderr


def test_tier_exclusion_does_not_apply_to_a_sibling_tier(tmp_path: Path) -> None:
    standard = _excluded_standard(tmp_path)
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "core"})

    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 0, result.stderr
    entry = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]["criteria"][
        "CORE-CI-ON"
    ]
    assert entry["status"] == "fail"


def test_tier_exclusion_requires_a_non_empty_reason(tmp_path: Path) -> None:
    module = _load_checker()
    standard = _excluded_standard(tmp_path, reason="   ")
    with pytest.raises(module.ConfigError):
        module.load_standard(standard)


def test_tier_exclusion_of_an_unknown_criterion_is_an_error(tmp_path: Path) -> None:
    module = _load_checker()
    tiers = {
        "core": {"title": "Core"},
        "org": {
            "title": "Org",
            "includes": ["core"],
            "excludes": [{"criterion": "CORE-NOT-A-CRITERION", "reason": "typo"}],
        },
    }
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-README", "file-exists", paths=["README.md"])],
        tiers=tiers,
    )
    with pytest.raises(module.ConfigError):
        module.load_standard(standard)


def test_shipped_org_tier_measures_core_ci_on() -> None:
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    for tier in standard.tiers:
        assert "CORE-CI-ON" not in standard.exclusions(tier), tier


# ---------------------------------------------------------------------------
# Catalogue vocabulary
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "spec"),
    [
        ("file-contains", {"paths": ["README.md"], "regex": "x", "match": "All"}),
        ("file-contains", {"paths": ["README.md"], "regex": "x", "on_empty": "n/a"}),
        ("file-contains", {"paths": ["README.md"], "regex": ["x"]}),
        ("file-contains", {"paths": ["README.md"], "forbid": None}),
        ("file-contains", {"paths": ["README.md"], "all_of": [1]}),
        ("file-contains", {"paths": ["README.md"], "any_of": {"x": "y"}}),
        ("file-exists", {"paths": ["README.md"], "non_empty": "yes"}),
        ("file-exists", {"paths": ["README.md"], "parses": "Yaml"}),
        ("yaml-path", {"files": ["ci.yml"], "require": ["jobs"], "match": "Any"}),
        ("command", {"command": ["true"], "timeout": "abc"}),
        ("command", {"command": ["true"], "timeout": True}),
        ("command", {"command": []}),
        ("command", {"command": ["true", 1]}),
        ("github-api", {"endpoints": ["repos/{oops}/contents"]}),
    ],
)
def test_catalogue_vocabulary_is_validated(tmp_path: Path, kind: str, spec: dict[str, Any]) -> None:
    """A spec value the evaluators would silently reinterpret is a catalogue error.

    ``match: All`` would read as "any", ``on_empty: n/a`` as ``fail``, ``parses:
    Yaml`` as no parse check at all, and a non-numeric ``timeout`` would raise
    inside the runner instead of reporting a configuration error. Each of those
    changes what the criterion measures without failing it, so the checker
    refuses the value at load time rather than measuring something else.
    """
    module = _load_checker()
    standard = _write_standard(tmp_path, [_criterion("CORE-X", kind, **spec)])
    with pytest.raises(module.ConfigError):
        module.load_standard(standard)


def test_catalogue_vocabulary_error_is_exit_2(tmp_path: Path) -> None:
    """A rejected spec value is a configuration error (exit 2), not a report."""
    standard = _write_standard(
        tmp_path,
        [_criterion("CORE-X", "file-contains", paths=["README.md"], regex="x", match="All")],
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 2, result.stderr
    assert "match" in result.stderr


@pytest.mark.parametrize("key", ["regex", "forbid", "all_of", "any_of"])
@pytest.mark.parametrize("matching_path", [False, True])
@pytest.mark.parametrize("invalid_pattern", ["[", "x{999999999999999999999999999999}"])
def test_invalid_catalogue_regex_is_exit_2_even_without_matching_files(
    tmp_path: Path, key: str, matching_path: bool, invalid_pattern: str
) -> None:
    value: Any = invalid_pattern if key in ("regex", "forbid") else ["valid", invalid_pattern]
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-BAD-REGEX",
                "file-contains",
                paths=["README.md"],
                on_empty="not-applicable",
                **{key: value},
            )
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "valid\n"} if matching_path else {})
    module = _load_checker()
    with pytest.raises(module.ConfigError, match=f"CORE-BAD-REGEX: invalid {key} regex"):
        module.load_standard(standard)
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 2, result.stderr
    assert f"CORE-BAD-REGEX: invalid {key} regex" in result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("key", ["all_of", "any_of"])
@pytest.mark.parametrize("matching_path", [False, True])
def test_null_catalogue_pattern_collection_is_exit_2(
    tmp_path: Path, key: str, matching_path: bool
) -> None:
    standard = _write_standard(
        tmp_path,
        [
            _criterion(
                "CORE-NULL-RULE",
                "file-contains",
                paths=["README.md"],
                on_empty="not-applicable",
                **{key: None},
            )
        ],
    )
    repo = _make_repo(tmp_path, {"README.md": "content\n"} if matching_path else {})
    module = _load_checker()
    error = f"CORE-NULL-RULE: {key} must be a string or a list of strings"
    with pytest.raises(module.ConfigError, match=error):
        module.load_standard(standard)
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 2, result.stderr
    assert error in result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


# ---------------------------------------------------------------------------
# The shipped catalogue
# ---------------------------------------------------------------------------


def test_shipped_standard_declares_every_tier_and_known_kinds() -> None:
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    expected_tiers = {
        "core",
        "python-library",
        "python-service",
        "typescript-node",
        "typescript-bun",
        "static-html",
        "julia",
        "notebook",
        "content-data",
        "org",
    }
    assert expected_tiers <= set(standard.tiers)
    assert len(standard.criteria) >= 70
    for criterion in standard.criteria:
        assert criterion.kind in module.KNOWN_KINDS, criterion.id
        assert criterion.within, criterion.id
        for tier in criterion.within:
            assert tier in standard.tiers, (criterion.id, tier)


def test_standard_documents_every_catalogue_tier() -> None:
    """The tier table in ``standards/README.md`` lists every declared tier.

    A tier that exists in the catalogue but not in the human contract is
    invisible to the person reviewing the standard, and the count in the version
    history drifts from the table when a row is missing.
    """
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    contract = (ROOT / "standards" / "README.md").read_text(encoding="utf-8")
    documented = [
        row.split("`")[1]
        for row in contract.splitlines()
        if row.startswith("| `") and row.split("`")[1] in standard.tiers
    ]
    assert sorted(documented) == sorted(standard.tiers)


def test_standard_documents_every_spec_key_the_catalogue_uses() -> None:
    """The "Spec keys" table names every key a shipped criterion uses.

    The catalogue is data, so its vocabulary is the contract's vocabulary; a key
    the human contract does not name is a gap in the standard, and a value
    outside the enumerated sets would change the measurement silently.
    """
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    contract = (ROOT / "standards" / "README.md").read_text(encoding="utf-8")
    used: set[str] = set()
    for criterion in standard.criteria:
        used.update(criterion.spec)
        for key, allowed in (
            ("match", module.MATCH_VALUES),
            ("on_empty", module.ON_EMPTY_VALUES),
            ("parses", module.PARSE_VALUES),
        ):
            if key in criterion.spec:
                assert criterion.spec[key] in allowed, (criterion.id, key, criterion.spec[key])
    for key in sorted(used):
        assert f"`{key}`" in contract, f"standards/README.md does not document spec key {key}"


def test_shipped_standard_contains_the_catalogue_ids() -> None:
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    identifiers = {criterion.id for criterion in standard.criteria}
    required = {
        "CORE-README",
        "CORE-READINESS",
        "CORE-ACTIONLINT",
        "CORE-INHERIT-CONTRIBUTING",
        "CORE-INHERIT-SECURITY",
        "CORE-INHERIT-CODEOWNERS",
        "PY-PYPROJECT",
        "PY-UVLOCK",
        "PY-COVERAGE-RUN",
        "PY-COVERAGE-MATCH",
        "PYSVC-HEALTH",
        "TS-TSCONFIG",
        "BUN-LOCK",
        "HTML-VALIDATE",
        "HTML-NO-COVERAGE-GATE",
        "JL-TEST-CI",
        "NB-EXCLUDED-FROM-TYPECHECK",
        "CD-LINKS",
        "CD-NO-TESTFRAMEWORK-REQUIRED",
        "ORG-COMMUNITY-HEALTH",
        "ORG-CODEOWNERS",
        "ORG-FUNDING",
        "ORG-TIERS-YAML",
        "ORG-CHECKER-DETERMINISTIC",
        "ORG-CHECKER-TESTS",
        "ORG-CHECKER-EXIT-CODES",
        "ORG-REUSABLE-WORKFLOWS",
        "ORG-LEDGER-PUBLIC-ONLY",
        "ORG-LEDGER-SCHEMA",
        "ORG-STANDARD-README",
    }
    assert required <= identifiers


def test_shipped_ledger_schema_criterion_is_non_blocking() -> None:
    """A new criterion enters with ``blocking: false`` and ratchets only after
    its tranche is green (standards/README.md, "The ratchet").  The ledger's
    shape is guarded by exactly that kind of criterion."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    criterion = standard.criteria_by_id["ORG-LEDGER-SCHEMA"]

    assert criterion.blocking is False
    assert criterion.spec["paths"] == ["standards/public-ledger.json"]
    assert criterion.within == ("org",)


def test_shipped_catalogue_documents_lockfile_precedence() -> None:
    """The catalogue, not Python, states that legacy requirements.txt ranks last."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    spec = standard.criteria_by_id["CORE-DEPENDABOT-ECOSYSTEM"].spec
    ecosystems = spec["ecosystems"]
    precedence = spec["precedence"]

    flattened = [lockfile for group in precedence for lockfile in group]
    assert sorted(flattened) == sorted(ecosystems), "precedence must cover every lockfile once"
    assert precedence[-1] == ["requirements.txt"], precedence[-1]
    package_manager_group = set(precedence[0])
    assert {
        "uv.lock",
        "poetry.lock",
        "Pipfile.lock",
        "package-lock.json",
        "bun.lock",
        "pnpm-lock.yaml",
        "yarn.lock",
        "Manifest.toml",
    } <= package_manager_group


def test_shipped_readiness_patterns_match_a_valid_manifest(tmp_path: Path) -> None:
    """The shipped CORE-READINESS regexes must match a real manifest.

    The patterns are YAML single-quoted scalars, where escapes are literal. A
    doubled backslash (`\\\\s`) would compile to "a literal backslash then s*"
    and could never match `"schema": "aii-readiness/v1"`, so every repository
    with a valid manifest would fail the blocking criterion.
    """
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    criterion = standard.criteria_by_id["CORE-READINESS"]

    def evaluate() -> Any:
        context = module.EvalContext(
            repo_id="ActiveInferenceInstitute/example",
            repo_path=tmp_path,
            org="ActiveInferenceInstitute",
            github=False,
            github_client=None,
            default_branch="main",
            index=module.build_repo_index(tmp_path),
        )
        return module.evaluate_criterion(criterion, context)

    _write_manifest(
        tmp_path,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "baseline": {"commit": "a" * 40, "measured_at": "2026-11-07"},
            "waivers": [],
        },
    )
    passing = evaluate()
    assert passing.status == "pass", passing.evidence
    assert passing.evidence.startswith(".aii/readiness.json:"), passing.evidence

    _write_manifest(
        tmp_path,
        {"schema": "aii-readiness/v2", "baseline": {"commit": "not-a-sha"}},
    )
    failing = evaluate()
    assert failing.status == "fail", failing.evidence


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("uv sync --frozen", "pass"),
        ("uv sync --locked", "pass"),
        ("uv sync", "fail"),
    ],
)
def test_shipped_py_frozen_accepts_frozen_and_locked_sync(
    tmp_path: Path, command: str, expected: str
) -> None:
    """--locked asserts the lockfile is current and installs exact pins, so it is
    at least as strict as --frozen and must satisfy the shipped PY-FROZEN rule."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    criterion = standard.criteria_by_id["PY-FROZEN"]
    repo = _make_repo(tmp_path, {".github/workflows/ci.yml": f"run: {command}\n"})
    context = module.EvalContext(
        repo_id="ActiveInferenceInstitute/example",
        repo_path=repo,
        org="ActiveInferenceInstitute",
        github=False,
        github_client=None,
        default_branch="main",
        index=module.build_repo_index(repo),
    )
    result = module.evaluate_criterion(criterion, context)
    assert result.status == expected, result.evidence


@pytest.mark.parametrize("path", [".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"])
def test_shipped_org_codeowners_accepts_every_github_location(tmp_path: Path, path: str) -> None:
    """GitHub resolves CODEOWNERS in .github/, the root and docs/; the shipped org
    criterion must agree with CORE-INHERIT-CODEOWNERS and accept all three."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    criterion = standard.criteria_by_id["ORG-CODEOWNERS"]
    repo = _make_repo(tmp_path, {path: "* @docxology\n"})
    context = module.EvalContext(
        repo_id="ActiveInferenceInstitute/.github",
        repo_path=repo,
        org="ActiveInferenceInstitute",
        github=False,
        github_client=None,
        default_branch="main",
        index=module.build_repo_index(repo),
    )
    result = module.evaluate_criterion(criterion, context)
    assert result.status == "pass", result.evidence


def test_shipped_standard_waiverless_unavailable_never_passes(tmp_path: Path) -> None:
    """No github-api criterion in the shipped catalogue may resolve to pass offline."""
    module = _load_checker()
    standard = module.load_standard(SHIPPED_STANDARD)
    repo = _make_repo(
        tmp_path,
        {
            "README.md": "hello\n",
            "AGENTS.md": "commands\n",
            "LICENSE": "MIT\n",
            ".gitignore": "*.pyc\n",
            "uv.lock": "version = 1\n",
        },
    )
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "python-library"})
    report = module.evaluate_repo(standard, "A/R", repo)
    for criterion_id, result in report["criteria"].items():
        criterion = standard.criteria_by_id[criterion_id]
        if criterion.kind == "github-api":
            assert result["status"] == "unavailable", criterion_id


def test_unknown_tier_in_manifest_is_an_error(tmp_path: Path) -> None:
    standard = _write_standard(
        tmp_path, [_criterion("CORE-README", "file-exists", paths=["README.md"])]
    )
    repo = _make_repo(tmp_path, {"README.md": "hello\n"})
    _write_manifest(repo, {"schema": "aii-readiness/v1", "tier": "made-up-tier"})
    result = _run_cli(*_repo_args(repo, standard, "--json"))
    assert result.returncode == 2, result.stderr
    assert "made-up-tier" in result.stderr


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize("case", ["yaml", "json", "yaml-path"])
def test_document_construction_errors_keep_the_report(
    tmp_path: Path, first: bool, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed value construction must not discard an earlier report or become waivable."""
    monkeypatch.setenv("PYTHONINTMAXSTRDIGITS", "4300")
    unknown, other = ("a", "b") if first else ("b", "a")
    value = {
        "yaml": "d: 2026-02-30",
        "yaml-path": "d: 2026-02-30",
        "json": "7" * 4800,
    }[case]
    partner = "x" * (_load_checker().MAX_TEXT_BYTES + 1) if case == "yaml" else "["
    repo = _make_repo(tmp_path, {unknown: value, other: partner})
    rule = (
        _criterion("INPUTS", "yaml-path", files=["a", "b"], require=["permissions"])
        if case == "yaml-path"
        else _criterion(
            "INPUTS",
            "file-exists",
            paths=["a", "b"],
            match="all",
            parses="yaml" if case == "yaml" else "json",
        )
    )
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, result.stderr
    report = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]
    assert report["criteria"]["INPUTS"]["status"] == "unavailable"
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("error", [RecursionError, OverflowError])
def test_parser_limits_are_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    """Decoder depth limits vary between Python implementations."""
    module = _load_checker()
    target = tmp_path / "data.json"
    target.write_text("null", encoding="utf-8")

    def at_limit(text: str) -> None:
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(module.json, "loads", at_limit)
        result = module._parse_result(target, "json")
    assert result.status == "unavailable"


@pytest.mark.parametrize(
    ("check", "path", "contents", "workflow"),
    [
        ("floor_in_ci", "pyproject.toml", 'requires-python = ">=3.12"', "python-version: 3.12"),
        (
            "coverage_threshold_match",
            "pyproject.toml",
            "fail_under = 91",
            "run: pytest --cov-fail-under=91",
        ),
        ("cname_match", "CNAME", "site.example.org", "url: https://site.example.org"),
        ("node_pin", ".nvmrc", "22.11.0", "node-version: 22.11.0"),
        ("node_pin", "package.json", '{"engines":{"node":"^22"}}', "node-version: ^22"),
    ],
)
@pytest.mark.parametrize("broken", ["input", "workflow"])
def test_cross_file_unavailable_cannot_be_waived(
    tmp_path: Path, check: str, path: str, contents: str, workflow: str, broken: str
) -> None:
    ci = ".github/workflows/ci.yml"
    repo = _make_repo(tmp_path, {path: contents, ci: workflow})
    damaged = path if broken == "input" else ci
    with (repo / damaged).open("ab") as stream:
        stream.write(b"\n# bad byte \xff")
    rule = _criterion("PAIR", "file-contains", paths=[path], **{check: True})
    standard = _write_standard(tmp_path, [rule])
    _write_manifest(
        repo,
        {
            "schema": "aii-readiness/v1",
            "tier": "core",
            "waivers": [{"criterion": "PAIR", "reason": "migration"}],
        },
    )
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 3, (result.stdout, result.stderr)
    report = json.loads(result.stdout)["repos"]["ActiveInferenceInstitute/example"]
    assert report["criteria"]["PAIR"]["status"] == "unavailable"
    assert damaged in report["criteria"]["PAIR"]["evidence"]
    assert report["summary"]["waived"] == 0


@pytest.mark.parametrize("check", ["floor_in_ci", "coverage_threshold_match"])
def test_cross_file_partial_workflow_set(tmp_path: Path, check: str) -> None:
    manifest = "pyproject.toml"
    repo = _make_repo(
        tmp_path,
        {
            manifest: 'requires-python = ">=3.12"\nfail_under=90',
            ".github/workflows/a.yml": "run: pytest --cov-fail-under=90 # 3.12",
        },
    )
    (repo / ".github/workflows/b.yml").write_bytes(b"\xff")
    rule = _criterion("PAIR", "file-contains", paths=[manifest], **{check: True})
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == (0 if check == "floor_in_ci" else 3)


def test_cross_file_ignores_untracked_node_pin(tmp_path: Path) -> None:
    repo = _make_repo(
        tmp_path, {".nvmrc": "22.0", ".github/workflows/ci.yaml": "node-version: 22.0"}
    )
    _git(repo, "init", "-q")
    _git(repo, "add", ".github")
    rule = _criterion("PAIR", "file-contains", paths=[".nvmrc"], node_pin=True)
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == 1, (result.stdout, result.stderr)


@pytest.mark.parametrize("other", ["8.9e1", "90.5"])
def test_cross_file_coverage_compares_each_workflow(tmp_path: Path, other: str) -> None:
    repo = _make_repo(
        tmp_path,
        {
            "pyproject.toml": "fail_under=90.5",
            ".github/workflows/a.yml": "run: pytest --cov-fail-under=90.50",
            ".github/workflows/b.yml": f"run: pytest --cov-fail-under={other}",
        },
    )
    rule = _criterion(
        "PAIR", "file-contains", paths=["pyproject.toml"], coverage_threshold_match=True
    )
    standard = _write_standard(tmp_path, [rule])
    result = _run_cli(*_repo_args(repo, standard, "--json", "--check"))
    assert result.returncode == (1 if other == "8.9e1" else 0)


@pytest.mark.parametrize(
    ("job", "expected"),
    [
        ("uses: ./.github/workflows/check.yml", "not-applicable"),
        ("uses: org/repo/.github/workflows/check.yaml@v2", "not-applicable"),
        ("uses: org/repo/.github/workflows/check.yaml", "fail"),
        ("uses: actions/checkout@main", "fail"),
        ("uses: ./.github/workflows/check.yml\n    runs-on: ubuntu-latest", "fail"),
        ("uses: ./.github/workflows/check.yml\n    steps: []", "fail"),
        ("steps: [{uses: actions/checkout@main}]", "fail"),
        ("runs-on: ubuntu-latest", "fail"),
        ("runs-on: ubuntu-latest\n    timeout-minutes: 5", "pass"),
        ("steps: [", "unavailable"),
    ],
)
def test_runner_jobs_preview(tmp_path: Path, job: str, expected: str) -> None:
    module = _load_checker()
    repo = _make_repo(
        tmp_path,
        {
            ".github/workflows/ci.yml": (
                "jobs:\n  delegate:\n    uses: ./.github/workflows/check.yml\n  test:\n    " + job
            )
        },
    )
    standard = module.load_standard(SHIPPED_STANDARD)
    rule = standard.criteria_by_id["CORE-CI-TIMEOUT"]
    one_rule = _write_standard(
        tmp_path, [_criterion(rule.id, rule.kind, **{**rule.spec, "runner_jobs_only": True})]
    )
    report = module.evaluate_repo(module.load_standard(one_rule), "A/R", repo)
    assert report["criteria"][rule.id]["status"] == expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("jobs: {}", "fail"),
        ("jobs: []", "fail"),
        ("jobs: {test: {runs-on: ubuntu-latest}}", "fail"),
        ("jobs: {test: {runs-on: ubuntu-latest, timeout-minutes: 10}}", "pass"),
        ("jobs: [", "unavailable"),
    ],
)
def test_local_reusable_workflow_must_bound_its_own_jobs(
    tmp_path: Path, body: str, expected: str
) -> None:
    module = _load_checker()
    repo = _make_repo(
        tmp_path,
        {
            ".github/workflows/caller.yml": "jobs: {test: {uses: ./.github/workflows/test.yml}}",
            ".github/workflows/test.yml": "on: workflow_call\n" + body,
        },
    )
    rule = module.load_standard(SHIPPED_STANDARD).criteria_by_id["CORE-CI-TIMEOUT"]
    standard = _write_standard(
        tmp_path, [_criterion(rule.id, rule.kind, **{**rule.spec, "runner_jobs_only": True})]
    )
    report = module.evaluate_repo(module.load_standard(standard), "A/R", repo)
    assert report["criteria"][rule.id]["status"] == expected


@pytest.mark.parametrize("options", [{"runner_jobs_only": "true"}, {"runner_jobs_only": True}])
def test_runner_job_scope_rejects_invalid_config(
    tmp_path: Path, options: dict[str, object]
) -> None:
    module = _load_checker()
    standard = _write_standard(
        tmp_path,
        [_criterion("Y", "yaml-path", file="ci.yml", require=["permissions"], **options)],
    )
    with pytest.raises(module.ConfigError, match="runner_jobs_only"):
        module.load_standard(standard)
