"""Verify calendar metadata and its source files in an exact local Git commit."""

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any

from check_calendar import check

CONTRACT = ".github/calendar-release.json"
KEYS = {"schema", "repository", "tag", "mode", "anchors", "rationale"}


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguities before the JSON parser can silently drop a key."""
    result: dict[str, Any] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate property {name}")
        result[name] = value
    return result


def git(root: Path, *args: str) -> bytes:
    """Read only the named local repository. Refuse implicit partial-clone fetches."""
    return subprocess.check_output(
        ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(root), *args],
        stderr=subprocess.PIPE,
    )


def plain_file(root: Path, revision: str, path: str) -> str:
    """Match one tracked regular file and return its blob id, never dereferencing links."""
    key = PurePosixPath(path)
    if (
        not path
        or path == "."
        or key.is_absolute()
        or ".." in key.parts
        or str(key) != path
        or "\\" in path
        or any(ord(c) < 32 for c in path)
    ):
        raise ValueError(f"Invalid anchor {path!r}")
    raw = git(root, "ls-tree", "-z", "--full-tree", revision, "--", ":(literal)" + path)
    if raw.count(b"\0") != 1:
        raise ValueError(f"Missing or ambiguous anchor {path!r}")
    meta, name = raw[:-1].split(b"\t", 1)
    mode, kind, oid = meta.decode().split()
    if name.decode() != path or mode not in {"100644", "100755"} or kind != "blob":
        raise ValueError(f"Expected a tracked regular file at {path!r}")
    return oid


def text(root: Path, oid: str) -> str:
    if int(git(root, "cat-file", "-s", oid)) > 2_000_000:
        raise ValueError("Version metadata exceeds 2 MB")
    return git(root, "cat-file", "blob", oid).decode("utf-8")


def package_version(root: Path, blobs: dict[str, str], mode: str) -> str:
    """Read a static PEP 621 version or a literal Hatch version, without importing code."""
    manifests = [p for p in blobs if PurePosixPath(p).name == "pyproject.toml"]
    if len(manifests) != 1:
        raise ValueError("A package requires exactly one pyproject.toml anchor")
    manifest = manifests[0]
    data = tomllib.loads(text(root, blobs[manifest]))
    project = data["project"]
    if mode == "python":
        if "version" in project.get("dynamic", []):
            raise ValueError("The Python mode requires a static version")
        return str(project["version"])
    cfg = data["tool"]["hatch"]["version"]
    if set(cfg) != {"path"} or "version" not in project.get("dynamic", []) or "version" in project:
        raise ValueError("Expected a path-based dynamic Hatch version")
    path = str(PurePosixPath(manifest).parent / cfg["path"])
    source = text(root, blobs[path])
    tree = ast.parse(source)
    literals = re.findall(
        r"""(?m)^__version__[ \t]*=[ \t]*["']([0-9.]+)["'][ \t]*(?:#.*)?$""", source
    )
    values = [
        s.value.value
        for s in tree.body
        if isinstance(s, ast.Assign)
        and len(s.targets) == 1
        and isinstance(s.targets[0], ast.Name)
        and s.targets[0].id == "__version__"
        and isinstance(s.value, ast.Constant)
        and isinstance(s.value.value, str)
    ]
    if (
        len(values) != 1
        or values != literals
        or sum(
            isinstance(s, ast.Name) and s.id == "__version__" and isinstance(s.ctx, ast.Store)
            for s in ast.walk(tree)
        )
        != 1
    ):
        raise ValueError("Expected a single literal __version__ assignment")
    return str(values[0])


def verify(
    root: Path, repository: str, commit: str, tag: str, previous: str | None = None
) -> dict[str, Any]:
    """Bind a caller-supplied repository name and version to an immutable source revision."""
    numeric = check(tag, previous=previous)
    if not re.fullmatch(r"ActiveInferenceInstitute/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected ActiveInferenceInstitute/REPOSITORY")
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("Supply a full lowercase commit hash")
    if git(root, "rev-parse", "--verify", commit).decode().strip() != commit:
        raise ValueError("The object name must be complete in this repository's hash format")
    if git(root, "cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Expected a Git commit")
    raw = text(root, plain_file(root, commit, CONTRACT))
    spec = json.loads(raw, object_pairs_hook=unique)
    if (
        not isinstance(spec, dict)
        or set(spec) != KEYS
        or type(spec["schema"]) is not int
        or spec["schema"] != 1
    ):
        raise ValueError("Expected a schema 1 release manifest with the six specified fields")
    if spec["repository"] != repository or spec["tag"] != tag:
        raise ValueError("Repository or date does not match the requested release")
    mode, anchors = spec["mode"], spec["anchors"]
    if mode not in ("python", "snapshot", "hatch"):
        raise ValueError("Unknown version mode")
    if not isinstance(spec["rationale"], str) or not spec["rationale"].strip():
        raise ValueError("Explain the compatibility boundary")
    if (
        not isinstance(anchors, list)
        or not 1 <= len(anchors) <= 8
        or not all(isinstance(p, str) for p in anchors)
        or len(set(anchors)) != len(anchors)
        or CONTRACT in anchors
    ):
        raise ValueError("Supply one to eight distinct project file paths")
    blobs = {p: plain_file(root, commit, p) for p in anchors}
    if mode != "snapshot" and package_version(root, blobs, mode) != numeric:
        raise ValueError(f"The declared package version must be {numeric}")
    return {
        "repository": repository,
        "commit": commit,
        "tag": tag,
        "mode": mode,
        "distribution": numeric if mode != "snapshot" else None,
        "blobs": blobs,
        "manifest_sha256": hashlib.sha256(raw.encode()).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--previous")
    parser.add_argument("--repository", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        result = verify(args.root, args.repository, args.commit, args.tag, args.previous)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        SyntaxError,
        subprocess.CalledProcessError,
        AttributeError,
    ) as error:
        print(f"Release check failed. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
