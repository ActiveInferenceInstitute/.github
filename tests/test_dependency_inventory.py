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


def test_uv_artifacts_preserve_kind_and_order_without_locations(tmp_path: Path) -> None:
    first, second = "ab" * 32, "12" * 32
    lock = f"""version=1
[[package]]
name="example"
version="1.0"
source={{registry="https://example.org/simple"}}
sdist={{url="https://private-key@example.org/source",hash="sha256:{first}"}}
wheels=[
    {{url="https://private-key@example.org/linux",hash="sha256:{second}"}},
    {{url="https://private-key@example.org/windows",hash="sha256:{first}"}},
]
[[package]]
name="project"
source={{editable="."}}
"""
    rev = commit(tmp_path, {"uv.lock": lock})
    package, root = read(tmp_path, rev)["files"][0]["records"]
    assert package["sdist_sha256"] == first
    assert package["wheel_sha256"] == [second, first]
    assert "sdist_sha256" not in root and "wheel_sha256" not in root

    changed = commit(tmp_path, {"uv.lock": lock.replace(second, "cd" * 32)})
    updated = read(tmp_path, changed)["files"][0]["records"][0]
    assert updated["version"] == package["version"]
    assert updated["wheel_sha256"] == ["cd" * 32, first]
    assert updated["record_sha256"] != package["record_sha256"]


@pytest.mark.parametrize(
    "artifacts",
    [
        'sdist = "private-key"',
        'sdist = {hash="sha256:abcd"}',
        'wheels = [{url="https://private-key@example.org"}]',
        'wheels = [{hash="sha256:' + "z" * 64 + '"}]',
        'wheels = [{hash="sha256:' + "a" * 64 + '"}, {hash=42}]',
        'wheels = {hash="sha256:' + "b" * 64 + '"}',
    ],
)
def test_uv_unsupported_artifacts_withhold_the_file(tmp_path: Path, artifacts: str) -> None:
    lock = """version=1
[[package]]
name="root"
source={editable="."}
[[package]]
name="other"
version="2.0"
source={registry="https://example.org/simple"}
"""
    rev = commit(tmp_path, {"uv.lock": lock + artifacts})
    (entry,) = read(tmp_path, rev, status=3)["files"]
    assert entry["status"] == "invalid-or-unsupported"
    assert entry["records"] == []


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


@pytest.mark.parametrize(
    "filename",
    [
        "requirements-ci.txt",
        ".github/build-requirements.txt",
        "examples/requirements_advanced.txt",
        "nested/pymdp-linux-cp314-x86_64.requirements.txt",
        "requirements/docs.txt",
    ],
)
def test_named_profiles_are_measured_at_the_commit(tmp_path: Path, filename: str) -> None:
    rev = commit(
        tmp_path,
        {
            filename: "abc==1.0\n",
            "myrequirements.txt": "unrelated",
            "requirements.txt.old": "unrelated",
            "tools/requirements-notes.md": "unrelated",
        },
    )
    (tmp_path / filename).write_text("uncommitted")
    (profile,) = read(tmp_path, rev)["files"]
    assert profile["file"] == filename
    assert profile["records"][0]["version"] == "1.0"


def test_named_profiles_with_missing_pins_do_not_hide_sibling_records(tmp_path: Path) -> None:
    rev = commit(
        tmp_path,
        {
            "requirements-ci.txt": "one==1.0\n",
            "requirements-dev.txt": "one==1.0\n-r private-key\n",
        },
    )
    first, second = read(tmp_path, rev, 3)["files"]
    assert first["status"] == "parsed" and len(first["records"]) == 1
    assert second["records"] == [] and second["unsupported_lines"] == [2]


def test_wheel_hashes_bind_each_record_across_wrapped_lines(tmp_path: Path) -> None:
    first, second = "ab" * 32, "cd" * 32
    text = (
        "# build\n"
        f"one==1.0+cpu \\\n    --hash=sha256:{first} \\\n    --hash=sha256:{second}\n"
        f"two==2.0 --hash=sha256:{second}  # artifact\n"
    )
    name = "build-requirements.txt"
    rev = commit(tmp_path, {name: text})
    one, two = read(tmp_path, rev)["files"][0]["records"]
    assert one["version"] == "1.0+cpu" and one["artifact_sha256"] == [first, second]
    assert two["artifact_sha256"] == [second]
    rev = commit(tmp_path, {name: text.replace(first, "aa" * 32)})
    changed, unchanged = read(tmp_path, rev)["files"][0]["records"]
    assert changed["record_sha256"] != one["record_sha256"]
    assert unchanged == two


@pytest.mark.parametrize(
    "suffix",
    [
        " # ambiguous \\\n    --hash=sha256:" + "a" * 64,
        " --hash=sha256:abcd",
        " --hash=md5:" + "a" * 64,
        " --hash=sha256:" + "a" * 65,
        " --hash=sha256:" + "z" * 64,
        " --hash=sha256:" + "a" * 64 + " --extra-index-url https://private-key",
        " --hash=sha256:" + "a" * 64 + "\ntwo==3",
        " \\",
        " \\\n",
        " \\\n# omit",
        " \\\n    --hash=sha256:" + "a" * 64 + " \\",
        " \\\ntwo==2",
        " --index-url https://private-key",
        " ; python_version < '3.13'",
        ".*",
    ],
)
def test_incomplete_profile_rejects_dangling_continuations_and_options(
    tmp_path: Path, suffix: str
) -> None:
    rev = commit(tmp_path, {"requirements.txt": "one==1.0" + suffix})
    (profile,) = read(tmp_path, rev, 3)["files"]
    assert profile["status"] == "invalid-or-unsupported"
    assert profile["records"] == [] and profile["unsupported_lines"]


def test_profile_symlink_stays_unresolved(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").symlink_to("data")
    rev = commit(tmp_path, {"data": "one==1.0"})
    assert read(tmp_path, rev, 3)["files"][0]["status"] == "non-regular"


@pytest.mark.parametrize(
    "filename",
    [
        "constraints.txt",
        "constraints-dev.txt",
        "build-constraints.txt",
        "constraints/ci.txt",
        "requirements/constraints_dev.txt",
        "profiles/py312.constraints.txt",
        "requirements-constraints.txt",
    ],
)
def test_constraints_stay_distinct_from_requirements(tmp_path: Path, filename: str) -> None:
    text = "sample==1.0+cpu\n"
    rev = commit(
        tmp_path,
        {
            filename: text,
            "requirements.txt": text,
            "modelconstraints.txt": "unrelated",
            "notes/constraints-old.txt.bak": "unrelated",
        },
    )
    (tmp_path / filename).write_text("uncommitted")
    files = {item["file"]: item for item in read(tmp_path, rev)["files"]}
    assert set(files) == {filename, "requirements.txt"}
    (pin,) = files[filename]["records"]
    (requirement,) = files["requirements.txt"]["records"]
    assert pin["source"] == "constraint"
    assert requirement["source"] == "requirement"
    assert pin["version"] == requirement["version"] == "1.0+cpu"
    assert pin["record_sha256"] != requirement["record_sha256"]


def test_constraints_do_not_resolve_or_override_a_requirement(tmp_path: Path) -> None:
    rev = commit(
        tmp_path,
        {"requirements-dev.txt": "sample>=2\n", "constraints-dev.txt": "sample==1\n"},
    )
    pins, requests = read(tmp_path, rev, 3)["files"]
    assert pins["records"][0]["source"] == "constraint"
    assert requests["unsupported_lines"] == [1]
    assert requests["records"] == []


def test_incomplete_constraints_withhold_all_rows(tmp_path: Path) -> None:
    rev = commit(
        tmp_path,
        {"requirements.txt": "one==1\n", "constraints.txt": "one==1\n-c private-key\n"},
    )
    limits, requests = read(tmp_path, rev, 3)["files"]
    assert limits["unsupported_lines"] == [2]
    assert limits["records"] == []
    assert requests["status"] == "parsed"


def test_constraints_preserve_hashes_and_explicit_names_win(tmp_path: Path) -> None:
    digest = "ab" * 32
    rev = commit(
        tmp_path,
        {
            "constraints/requirements.txt": "sample==1\n",
            "constraints/linux.txt": f"sample==1 --hash=sha256:{digest}\n",
        },
    )
    limits, requests = read(tmp_path, rev)["files"]
    assert limits["records"][0]["artifact_sha256"] == [digest]
    assert limits["records"][0]["source"] == "constraint"
    assert requests["records"][0]["source"] == "requirement"


def test_pinned_git_requirements_hash_the_locator_without_printing_it(tmp_path: Path) -> None:
    repo = "git+https://github.com/example/private-key.git"
    item = f"fep-model @ {repo}@{PIN}  # full revision"
    rev = commit(tmp_path, {"requirements-source-pins.txt": item})
    (file,) = read(tmp_path, rev)["files"]
    (row,) = file["records"]
    assert row["name"] == "fep-model" and row["source"] == "git"
    assert row["version"] is None and row["revision"] == PIN
    changed = commit(tmp_path, {"requirements-source-pins.txt": item.replace("example/", "other/")})
    assert (
        read(tmp_path, changed)["files"][0]["records"][0]["record_sha256"] != row["record_sha256"]
    )
    assert read(tmp_path, rev)["files"][0] == file


@pytest.mark.parametrize(
    "value",
    [
        "git+https://github.com/public/private-key.git@main",
        "git+https://github.com/public/private-key.git@deadbeef",
        "git+https://private-key@github.com/owner/model.git@" + PIN,
        "git+https://github.com.evil.invalid/public/private-key.git@" + PIN,
        "git+ssh://github.com/public/private-key.git@" + PIN,
        "git+https://github.com/public/model.git@" + PIN + "#subdirectory=private-key",
        "git+https://github.com/public/model.git@" + PIN + "?name=private-key",
        "git+https://github.com/public/private-key.git@" + PIN + " ; python_version > '3.11'",
        "git+https://github.com/public/private-key.git@" + "0" * 40,
        "git+https://github.com/public/private-key.git@" + PIN + " --hash=sha256:" + "a" * 64,
    ],
)
def test_unsupported_vcs_identity_withholds_all_rows(tmp_path: Path, value: str) -> None:
    rev = commit(tmp_path, {"requirements.txt": "ok==1.0\nmodel @ " + value})
    (file,) = read(tmp_path, rev, 3)["files"]
    assert file["unsupported_lines"] == [2] and file["records"] == []


def test_requirement_edges_preserve_ownership_and_use_committed_sibling(tmp_path: Path) -> None:
    root = "examples/requirements.txt"
    child = "examples/requirements-ci.txt"
    last = "examples/requirements-test.txt"
    rev = commit(
        tmp_path,
        {
            root: "# selected profile\n-r requirements-ci.txt\nreader==2",
            child: "--requirement requirements-test.txt # test tools",
            last: "tool==4",
            "requirements-ci.txt": "other==1",
        },
    )
    (tmp_path / last).write_text("changed==7")
    files = {f["file"]: f for f in read(tmp_path, rev)["files"]}
    assert [r["name"] for r in files[root]["records"]] == ["reader"]
    assert files[child]["records"] == [] and files[child]["status"] == "parsed"
    assert files[last]["records"][0]["version"] == "4"
    for parent, sub, line in [(root, child, 2), (child, last, 1)]:
        assert files[parent]["includes"] == [
            {"file": sub, "blob": files[sub]["blob"], "line": line}
        ]


@pytest.mark.parametrize(
    "target",
    [
        "private-key.txt",
        "../requirements-dev.txt",
        "/requirements-dev.txt",
        "https://private-key/requirements-dev.txt",
        "constraints.txt",
        "requirements-missing.txt",
        "requirements.txt",
        "requirements-dev.txt --extra-index-url x",
    ],
)
def test_only_recognized_regular_siblings_can_supply_includes(tmp_path: Path, target: str) -> None:
    rev = commit(
        tmp_path,
        {
            "requirements.txt": f"one==1\n-r {target}",
            "requirements-dev.txt": "ok==2",
            "constraints.txt": "limit==3",
        },
    )
    files = {f["file"]: f for f in read(tmp_path, rev, 3)["files"]}
    profile = files["requirements.txt"]
    assert profile["records"] == [] and "includes" not in profile
    assert profile["unsupported_lines"] == [2]


@pytest.mark.parametrize(
    "leaf", ["", "unresolved>=1", "-r requirements.txt", "-r requirements-b.txt"]
)
def test_unusable_leaf_withholds_every_dependent_but_preserves_other_profiles(
    tmp_path: Path, leaf: str
) -> None:
    rev = commit(
        tmp_path,
        {
            "requirements.txt": "a==1\n-r requirements-b.txt",
            "requirements-b.txt": "b==1\n-r requirements-c.txt",
            "requirements-c.txt": leaf,
            "requirements-ok.txt": "ok==1",
        },
    )
    files = {f["file"]: f for f in read(tmp_path, rev, 3)["files"]}
    for name in ("requirements.txt", "requirements-b.txt"):
        assert files[name]["records"] == [] and files[name]["unsupported_lines"] == [2]
        assert "includes" not in files[name]
    assert files["requirements-ok.txt"]["records"][0]["name"] == "ok"


def test_includes_do_not_mix_hash_modes_or_follow_links(tmp_path: Path) -> None:
    (tmp_path / "requirements-link.txt").symlink_to("requirements-plain.txt")
    rev = commit(
        tmp_path,
        {
            "requirements.txt": "one==1\n-r requirements-link.txt",
            "requirements-plain.txt": "ok==1",
            "requirements-hashed.txt": "dep==2 --hash=sha256:" + "a" * 64,
            "requirements-mixed.txt": "-r requirements-hashed.txt\n-r requirements-plain.txt",
            "requirements-transitive.txt": "-r requirements-mixed.txt",
        },
    )
    files = {f["file"]: f for f in read(tmp_path, rev, 3)["files"]}
    for suffix in ("", "-mixed", "-transitive"):
        file = files[f"requirements{suffix}.txt"]
        assert file["status"] == "invalid-or-unsupported" and file["records"] == []
    assert files["requirements-hashed.txt"]["status"] == "parsed"
