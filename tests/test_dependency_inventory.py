"""Offline checks on real commits. Working-copy, private and unsupported inputs stay distinct."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "dependency_inventory.py"
PIN = "5b" * 20


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def commit(root: Path, files: dict[str, str]) -> str:
    git(root, "init", "-q")
    for name, value in files.items():
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(value)
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Inventory",
        "-c",
        "user.email=i@example.org",
        "commit",
        "-qm",
        "fixture",
    )
    return git(root, "rev-parse", "HEAD")


def read(root: Path, rev: str, status: int = 0) -> dict:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--path", str(root), "--commit", rev],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == status, result.stderr
    assert "private-key" not in result.stdout + result.stderr
    return json.loads(result.stdout)


def test_dirty_checkout_and_duplicate_names(tmp_path: Path) -> None:
    uv = """version=1
[[package]]
name="torch"
version="2.8.0+cpu"
source={registry="https://private-key@example.org/simple"}
[[package]]
name="torch"
version="2.8.0+cu128"
source={registry="https://example.org/simple"}
[[package]]
name="local"
version="1.0"
source={editable="."}
"""
    rev = commit(tmp_path, {"nested dir/uv.lock": uv})
    before = read(tmp_path, rev)
    (tmp_path / "nested dir/uv.lock").write_text("edited")
    (tmp_path / "requirements.txt").write_text("untracked")
    assert before == read(tmp_path, rev)
    assert before["commit"] == rev
    (f,) = before["files"]
    assert f["sha256"] == hashlib.sha256(uv.encode()).hexdigest()
    assert [r["version"] for r in f["records"]] == ["2.8.0+cpu", "2.8.0+cu128", "1.0"]
    assert f["records"][-1]["source"] == "editable"
    assert len({r["record_sha256"] for r in f["records"]}) == 3


def test_ecosystems(tmp_path: Path) -> None:
    npm = {
        "lockfileVersion": 3,
        "packages": {
            "": {"name": "root", "version": "1.0.0"},
            "node_modules/@org/tool": {
                "version": "2.0.0",
                "resolved": "https://registry.npmjs.org/tool",
            },
            "node_modules/alias": {"name": "actual", "version": "7", "resolved": "file:../tool"},
        },
    }
    lean = {"packages": [{"name": "mathlib", "type": "git", "rev": PIN, "url": "private-key"}]}
    rev = commit(
        tmp_path,
        {
            "package-lock.json": json.dumps(npm),
            "lean/lake-manifest.json": json.dumps(lean),
            "Cargo.lock": 'version=4\n[[package]]\nname="local"\nversion="1.0.0"\n',
            "jl/Manifest.toml": f"""[[deps.Ex]]
uuid="a"
version="1.0"
git-tree-sha1="{PIN}"
[[deps.Local]]
uuid="b"
path="private-key"
""",
            "source/uv.lock": f'version=1\n[[package]]\nname="src"\nsource={{git="https://private-key#{PIN}"}}',
        },
    )
    data = read(tmp_path, rev)
    inventory = {r["name"]: r for f in data["files"] for r in f["records"]}
    assert inventory["Ex"]["revision"] == inventory["mathlib"]["revision"] == PIN
    assert inventory["src"]["revision"] == PIN
    assert inventory["Local"]["source"] == "path"
    assert inventory["local"]["source"] == "workspace"
    assert inventory["@org/tool"]["version"] == "2.0.0"
    assert inventory["actual"]["source"] == "other"
    assert inventory["root"]["source"] == "workspace"


@pytest.mark.parametrize(
    "file,source",
    [
        ("package-lock.json", "{}"),
        ("requirements.txt", "a>=1"),
        ("uv.lock", "version=1\npackage=[]"),
        ("Manifest.toml", "[deps]\nBad=1"),
        ("Cargo.lock", "[package]\ninvalid"),
        ("lake-manifest.json", '{"packages":[{"type":"git","name":"p","rev":"main"}]}'),
        ("uv.lock", 'version=1\n[[package]]\nname="x"\nsource={registry="private-key"}'),
        ("uv.lock", 'version=1\n[[package]]\nname="x"\nsource={git="private-key#main"}'),
        ("uv.lock", 'version=true\n[[package]]\nname="x"\nversion="1"\nsource={registry="x"}'),
        ("uv.lock", 'version=1.0\n[[package]]\nname="x"\nversion="1"\nsource={registry="x"}'),
        (
            "package-lock.json",
            '{"lockfileVersion":2.0,"packages":{"node_modules/a":{"version":"1"}}}',
        ),
        (
            "package-lock.json",
            '{"lockfileVersion":2,"packages":{"node_modules/a":{"version":"1","version":"2"}}}',
        ),
        (
            "package-lock.json",
            '{"lockfileVersion":2,"packages":{},"packages":{"node_modules/a":{"version":"1"}}}',
        ),
        ("yarn.lock", "private-key"),
        ("README.md", "source only"),
    ],
)
def test_incomplete(tmp_path: Path, file: str, source: str) -> None:
    rev = commit(tmp_path, {file: source})
    assert read(tmp_path, rev, 3)["status"] == "incomplete"


def test_no_symlink_following(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").symlink_to("not-a-lock")
    rev = commit(tmp_path, {"not-a-lock": "private-key"})
    assert read(tmp_path, rev, 3)["files"][0]["status"] == "non-regular"


def test_revision_must_be_commit(tmp_path: Path) -> None:
    rev = commit(tmp_path, {"README.md": "ok"})
    for arg in ("HEAD", rev[:10], git(tmp_path, "rev-parse", "HEAD:README.md"), "0" * 40):
        assert read(tmp_path, arg, 3)["status"] == "unavailable"


def test_literal_requirements_do_not_promote_ranges(tmp_path: Path) -> None:
    rev = commit(tmp_path, {"requirements.txt": "# Frozen set\nabc==0.5.1+cpu\nxyz==2.0\n"})
    rows = read(tmp_path, rev)["files"][0]["records"]
    assert [p["version"] for p in rows] == ["0.5.1+cpu", "2.0"]
    rev = commit(tmp_path, {"requirements.txt": "abc==0.5.1+cpu\nxyz==2.*\n"})
    assert read(tmp_path, rev, 3)["files"][0]["records"] == []


def test_git_routing_does_not_change_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = tmp_path / "one", tmp_path / "two"
    a.mkdir()
    b.mkdir()
    rev = commit(a, {"requirements.txt": "abc==2.1"})
    commit(b, {"requirements.txt": "wrong==1.0"})
    monkeypatch.setenv("GIT_DIR", str(b / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(b))
    assert read(a, rev)["files"][0]["records"][0]["name"] == "abc"


def test_bun_scoped_packages_and_quoted_commas(tmp_path: Path) -> None:
    integrity = "sha512-" + "A" * 86 + "=="
    entry = ["@scope/alpha@1.2.3-rc.1+build", "", {"note": 'x",} and ,]'}, integrity]
    text = json.dumps(
        {
            "lockfileVersion": 2,
            "configVersion": 1,
            "workspaces": {"": {"name": "workspace"}},
            "packages": {"@scope/alpha": entry, "nested/@scope/alpha": entry},
        }
    )
    text = text.replace("]}", "],}").replace('"workspace"}', '"workspace",}')
    rev = commit(tmp_path, {"bun.lock": text})
    records = read(tmp_path, rev)["files"][0]["records"]
    assert len(records) == 2
    assert all(r["name"] == "@scope/alpha" and r["version"] == "1.2.3-rc.1+build" for r in records)
    assert len({r["install_path_sha256"] for r in records}) == 2
    assert all(r["record_sha256"] == records[0]["record_sha256"] for r in records)
    changed = commit(tmp_path, {"bun.lock": text.replace('x\\",}', 'x\\"}')})
    assert (
        read(tmp_path, changed)["files"][0]["records"][0]["record_sha256"]
        != records[0]["record_sha256"]
    )


@pytest.mark.parametrize(
    "bad",
    [
        "duplicate",
        "version",
        "prerelease",
        "empty-id",
        "non-json",
        "short",
        "unknown",
        "empty",
        "url",
        "git",
        "range",
        "float",
        "sri",
        "path",
        "trailing",
    ],
)
def test_bun_never_promotes_partial_inventory(tmp_path: Path, bad: str) -> None:
    entry = ["x@1.2.0", "", {}, "sha512-" + "A" * 86 + "=="]
    text = json.dumps(
        {
            "lockfileVersion": 2,
            "configVersion": 1,
            "workspaces": {"": {}},
            "packages": {"x": entry, "y": entry},
        }
    )
    text = {
        "version": text.replace("x@1.2.0", "x@01.2.3", 1),
        "prerelease": text.replace("x@1.2.0", "x@1.2.3-01", 1),
        "empty-id": text.replace("x@1.2.0", "x@1.2.3-x..y", 1),
        "non-json": text.replace('"workspaces":', '"n": NaN, "workspaces":', 1),
        "duplicate": text.replace('"y":', '"x":'),
        "short": text.replace('"x@1.2.0", ', "", 1),
        "unknown": text.replace('Version": 2', 'Version": 3'),
        "empty": text.replace("{},", "{,},", 1),
        "url": text.replace('"", {}', '"https://private-key", {}', 1),
        "git": text.replace("x@1.2.0", "x@git+private-key", 1),
        "range": text.replace("x@1.2.0", "x@^1.2.0", 1),
        "float": text.replace('Version": 2', 'Version": 2.0'),
        "sri": text.replace("sha512-A", "sha512-XA", 1),
        "path": text.replace("x@1.2.0", "../private-key@1.2.0", 1),
        "trailing": text.replace('=="]', '==",,]', 1),
    }[bad]
    rev = commit(tmp_path, {"bun.lock": text})
    report = read(tmp_path, rev, 3)["files"][0]
    assert report["records"] == [] and report["status"] == "invalid-or-unsupported"


def test_unresolved_lines_are_locatable_but_never_export_values(tmp_path: Path) -> None:
    text = "# profile\n\nabc==2.0  # exact\n-r private-key\nabc>=2.0\n"
    rev = commit(tmp_path, {"requirements.txt": text})
    f = read(tmp_path, rev, 3)["files"][0]
    assert f["records"] == []
    assert f["unsupported_lines"] == [4, 5]
