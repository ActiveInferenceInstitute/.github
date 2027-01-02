"""Inventory dependency records in a specific Git commit without resolving or installing them."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tomllib
from collections.abc import Iterator
from contextlib import suppress
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath
from typing import Any

LOCKS = {
    "bun.lock",
    "requirements.txt",
    "uv.lock",
    "package-lock.json",
    "Cargo.lock",
    "Manifest.toml",
    "lake-manifest.json",
}
UNPARSED = {
    "bun.lockb",
    "yarn.lock",
    "poetry.lock",
    "pnpm-lock.yaml",
    "pdm.lock",
    "Gemfile.lock",
    "go.sum",
    "composer.lock",
}
OID = re.compile("[0-9a-f]{40}")
Row = dict[str, Any]


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(root), *args],
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        stderr=subprocess.DEVNULL,
        timeout=60,
    )


def identity(value: object) -> str:
    if not isinstance(value, str) or not value or re.search(r"[\s?#:\\]", value):
        raise ValueError("Invalid identifier")
    return value


def pin(value: object) -> str:
    if not isinstance(value, str) or not OID.fullmatch(value):
        raise ValueError("Missing full revision")
    return value


def record(
    data: Row, name: str, source: str, revision: str | None = None, *, require_version: bool = False
) -> Row:
    version = data.get("version")
    if version is not None or require_version:
        version = identity(version)
    fingerprint = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return {
        "name": identity(name),
        "source": source,
        "version": version,
        "revision": revision,
        "record_sha256": hashlib.sha256(fingerprint).hexdigest(),
    }


def packages(entries: object) -> Iterator[Row]:
    if not isinstance(entries, list):
        raise TypeError("Expected a list of packages")
    for item in entries:
        if not isinstance(item, dict):
            raise TypeError("Expected a package table")
        yield item


def artifact_digest(artifact: object) -> str:
    """Return a declared uv artifact hash without exposing its download location."""
    if not isinstance(artifact, dict):
        raise ValueError("Invalid uv artifact")
    digest = artifact.get("hash")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Missing or unsupported uv artifact digest")
    return digest.removeprefix("sha256:")


def uv(row: Row) -> Row:
    source = row["source"]
    if not isinstance(source, dict) or len(source) != 1:
        raise ValueError("Unknown uv source")
    kind, value = next(iter(source.items()))
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid source")
    revision = None
    if kind == "git":
        revision = pin(value.partition("#")[2])
    elif kind not in ("registry", "editable", "virtual", "path", "url", "directory"):
        raise ValueError("Unsupported source")
    item = record(row, row["name"], kind, revision, require_version=kind == "registry")
    if "sdist" in row:
        item["sdist_sha256"] = artifact_digest(row["sdist"])
    if "wheels" in row:
        item["wheel_sha256"] = [artifact_digest(wheel) for wheel in packages(row["wheels"])]
    return item


def unique_object(pairs: list[tuple[str, Any]]) -> Row:
    """Reject ambiguous locks, including repeated keys within a package."""
    result: Row = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def npm(data: Row) -> Iterator[Row]:
    if (
        type(data["lockfileVersion"]) is not int
        or data["lockfileVersion"] not in (2, 3)
        or not isinstance(data["packages"], dict)
    ):
        raise ValueError("Unsupported npm lockfile")
    for path, row in data["packages"].items():
        if not isinstance(row, dict):
            raise TypeError("Invalid npm entry")
        name = row.get("name", path.rsplit("node_modules/", 1)[-1] or ".")
        if not path or row.get("link") or "node_modules/" not in path:
            kind = "workspace"
        elif str(row.get("resolved", "")).startswith("https://registry.npmjs.org/"):
            kind = "registry"
        else:
            kind = "other"
        item = record(row, name, kind, require_version=kind == "registry")
        item["install_path_sha256"] = hashlib.sha256(path.encode()).hexdigest()
        yield item


def trailing_commas(text: str) -> str:
    """Permit trailing commas only after a value. Keep quoted content intact."""
    chars = list(text)
    decoder = json.JSONDecoder()
    i = 0
    while i < len(text):
        if text[i] == '"':
            _, i = decoder.raw_decode(text, i)
            continue
        if text[i] == ",":
            j = i + 1
            while j < len(text) and text[j] in " \t\r\n":
                j += 1
            if j < len(text) and text[j] in "]}":
                k = i - 1
                while k >= 0 and text[k] in " \t\r\n":
                    k -= 1
                if k >= 0 and text[k] not in "{[,:":
                    chars[i] = " "
        i += 1
    return "".join(chars)


def invalid_constant(value: str) -> None:
    raise ValueError("Invalid JSON number")


def bun(raw: bytes) -> Iterator[Row]:
    """Read the text v2 registry tuple subset. Do not infer a registry URL."""
    doc = json.loads(
        trailing_commas(raw.decode()),
        object_pairs_hook=unique_object,
        parse_constant=invalid_constant,
    )
    if (
        not isinstance(doc, dict)
        or type(doc["lockfileVersion"]) is not int
        or doc["lockfileVersion"] != 2
        or type(doc["configVersion"]) is not int
        or doc["configVersion"] != 1
        or not isinstance(doc["workspaces"], dict)
        or not isinstance(doc["packages"], dict)
    ):
        raise ValueError("Unsupported Bun lock")
    for path, entry in doc["packages"].items():
        if not isinstance(entry, list) or len(entry) != 4 or not isinstance(entry[2], dict):
            raise TypeError("Unsupported Bun package tuple")
        spec, location, _, digest = entry
        if not isinstance(spec, str) or location != "" or not isinstance(digest, str):
            raise ValueError("Unsupported Bun resolution")
        name, _, version = spec.rpartition("@")
        if not re.fullmatch(
            r"(?:@[A-Za-z0-9_~-][A-Za-z0-9_.~-]*/)?[A-Za-z0-9_~-][A-Za-z0-9_.~-]*", name
        ):
            raise ValueError("Invalid package name")
        number = r"(?:0|[1-9][0-9]*)"
        token = r"[a-zA-Z0-9-]+"
        identifier = rf"(?:{number}|[0-9]*[A-Za-z-][A-Za-z0-9-]*)"
        if not re.fullmatch(
            rf"{number}\.{number}\.{number}(?:-{identifier}(?:\.{identifier})*)?"
            rf"(?:\+{token}(?:\.{token})*)?",
            version,
        ):
            raise ValueError("Expected a versioned registry package")
        if not path or not re.fullmatch(r"sha512-[A-Za-z0-9+/]{85}[AQgw]==", digest):
            raise ValueError("Expected a SHA-512 package integrity value")
        row = record({"version": version, "package": entry}, name, "registry", require_version=True)
        row["install_path_sha256"] = hashlib.sha256(path.encode()).hexdigest()
        yield row


def profile_pattern(kind: str) -> re.Pattern[str]:
    suffix = r"[a-zA-Z0-9_.-]+"
    return re.compile(rf"(?:{kind}(?:[-_.]{suffix})?|{suffix}[-_.]{kind})\.txt")


REQUIREMENTS = profile_pattern("requirements")
CONSTRAINTS = profile_pattern("constraints")
EXACT = re.compile(
    r"([a-zA-Z0-9](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9])?)"
    r"==([0-9]+(?:\.[0-9]+)*(?:\+[a-zA-Z0-9]+(?:\.[a-zA-Z0-9]+)*)?)"
)
GITHUB_PIN = re.compile(
    r"git\+https://github\.com/[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*"
    r"\.git@([a-f0-9]{40})"
)
HASH = re.compile(r"--hash=sha256:[a-f0-9]{64}")


def profile_kind(path: str) -> str | None:
    """Classify explicit names before directory conventions, without reading install commands."""
    entry = Path(path)
    if entry.suffix != ".txt":
        return None
    if CONSTRAINTS.fullmatch(entry.name):
        return "constraint"
    if REQUIREMENTS.fullmatch(entry.name):
        return "requirement"
    return {"requirements": "requirement", "constraints": "constraint"}.get(entry.parent.name)


def requirements(raw: bytes, kind: str, path: str) -> tuple[list[Row], list[int], list[Row]]:
    """Read declarations without expanding references or invoking a resolver."""
    includes: list[Row] = []
    entries: list[Row] = []
    missing_hash = []
    unsupported = []
    lines = iter(enumerate(raw.decode().splitlines(), start=1))
    for number, line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        words: list[str] = []
        while True:
            continued = line.endswith((" \\", "\t\\"))
            if continued and "#" in line:
                # A comment could consume the hashes when a reader joins the lines.
                unsupported.append(number)
            line = line[:-1] if continued else line
            words.extend(re.split(r"\s+#", line.strip(), maxsplit=1)[0].split())
            if not continued:
                break
            _, line = next(lines, (0, ""))
            if not line.lstrip().startswith("--hash="):
                unsupported.append(number)
                break
        if (
            kind == "requirement"
            and len(words) == 2
            and words[0] in {"-r", "--requirement"}
            and re.fullmatch(r"[A-Za-z0-9_.-]+\.txt", words[1])
        ):
            child = PurePosixPath(path).with_name(words[1]).as_posix()
            if profile_kind(child) == "requirement":
                includes.append({"file": child, "line": number})
                continue
        if kind == "requirement" and len(words) == 3 and words[1] == "@":
            location = GITHUB_PIN.fullmatch(words[2])
            if (
                location
                and location[1] != "0" * 40
                and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]*[A-Za-z0-9])?", words[0])
            ):
                reference = {"name": words[0], "location": words[2]}
                entries.append(record(reference, words[0], "git", location[1]))
                missing_hash.append(number)
                continue
        pin = EXACT.fullmatch(words[0]) if words else None
        if not pin or not all(HASH.fullmatch(word) for word in words[1:]):
            unsupported.append(number)
            continue
        name, version = pin.groups()
        fields: Row = {"name": name, "version": version}
        if len(words) > 1:
            fields["artifact_sha256"] = [word.removeprefix("--hash=sha256:") for word in words[1:]]
        else:
            missing_hash.append(number)
        if kind == "constraint":
            fields["source"] = kind
        row = record(fields, name, kind)
        if "artifact_sha256" in fields:
            row["artifact_sha256"] = fields["artifact_sha256"]
        entries.append(row)
    if len(missing_hash) < len(entries):
        unsupported.extend(missing_hash)
    return ([] if unsupported else entries), sorted(set(unsupported)), includes


def link_profiles(files: list[Row]) -> None:
    """Validate same-commit edges once. Never flatten repeated includes."""
    profiles = {f["file"]: f for f in files if profile_kind(f["file"]) == "requirement"}
    graph = TopologicalSorter(
        {
            name: {edge["file"] for edge in item.get("includes", [])}
            for name, item in profiles.items()
        }
    )
    # Graphlib still yields components independent of any cycles.
    with suppress(CycleError):
        graph.prepare()
    hashed: dict[str, bool] = {}
    while graph.is_active():
        for name in graph.get_ready():
            graph.done(name)
            if name not in profiles or profiles[name]["status"] != "parsed":
                continue
            item = profiles[name]
            edges = item.get("includes", [])
            if any(edge["file"] not in hashed for edge in edges):
                continue
            modes = {"artifact_sha256" in row for row in item["records"]}
            modes.update(hashed[edge["file"]] for edge in edges)
            if len(modes) == 1:
                hashed[name] = modes.pop()
                for edge in edges:
                    edge["blob"] = profiles[edge["file"]]["blob"]
    for name, item in profiles.items():
        if "includes" in item and name not in hashed:
            edges = item.pop("includes")
            failed = [edge for edge in edges if edge["file"] not in hashed]
            item.update(
                records=[],
                status="invalid-or-unsupported",
                unsupported_lines=[edge["line"] for edge in failed or edges],
            )


def decode(filename: str, raw: bytes) -> Iterator[Row]:
    if filename == "bun.lock":
        yield from bun(raw)
        return
    doc = (
        json.loads(raw, object_pairs_hook=unique_object)
        if filename.endswith(".json")
        else tomllib.loads(raw.decode())
    )
    if not isinstance(doc, dict):
        raise TypeError("Unknown root")
    if filename == "package-lock.json":
        yield from npm(doc)
    elif filename == "Manifest.toml":
        if not isinstance(doc["deps"], dict):
            raise ValueError("Invalid Julia dependency table")
        for name, entries in sorted(doc["deps"].items()):
            for entry in packages(entries):
                revision = pin(entry["git-tree-sha1"]) if "git-tree-sha1" in entry else None
                kind = "path" if "path" in entry else "tree" if revision else "unresolved"
                item = record(entry, name, kind, revision)
                item["uuid"] = identity(entry["uuid"])
                yield item
    elif filename == "lake-manifest.json":
        for row in packages(doc["packages"]):
            if row["type"] == "git":
                yield record(row, row["name"], "git", pin(row["rev"]))
            elif row["type"] == "path":
                yield record(row, row["name"], "path")
            else:
                raise ValueError("Unknown Lean source")
    elif filename == "Cargo.lock":
        for row in packages(doc["package"]):
            source = row.get("source")
            kind = "workspace"
            revision = None
            if source is not None:
                if not isinstance(source, str):
                    raise ValueError("Invalid crate source")
                if source.startswith("git+"):
                    revision = pin(source.partition("#")[2])
                    kind = "git"
                else:
                    kind = "registry" if source.startswith(("registry+", "sparse+")) else "other"
            yield record(row, row["name"], kind, revision, require_version=True)
    elif filename == "uv.lock" and type(doc["version"]) is int and doc["version"] == 1:
        for row in packages(doc["package"]):
            yield uv(row)
    else:
        raise ValueError("Unsupported format")


def examine(root: Path, path: str, mode: str, blob: str) -> Row:
    name = Path(path).name
    result: Row = {"file": path, "blob": blob, "records": [], "status": "non-regular"}
    if mode not in {"100644", "100755"}:
        return result
    raw = git(root, "cat-file", "blob", blob)
    result["sha256"] = hashlib.sha256(raw).hexdigest()
    if name in UNPARSED:
        result["status"] = "unparsed"
        return result
    try:
        if kind := profile_kind(path):
            items, unsupported, includes = requirements(raw, kind, path)
            if unsupported:
                result["unsupported_lines"] = unsupported
                raise ValueError("Unresolved requirements")
            if includes:
                result["includes"] = includes
        else:
            items = list(decode(name, raw))
    except ValueError, TypeError, KeyError, OverflowError, RecursionError:
        result["status"] = "invalid-or-unsupported"
    else:
        result.update(status="parsed" if items or "includes" in result else "empty", records=items)
    return result


def inventory(root: Path, commit: str) -> Row:
    result: Row = {"schema": "aii-lock-inventory/v1", "files": [], "status": "unavailable"}
    try:
        if git(root, "cat-file", "-t", pin(commit)) != b"commit\n":
            return result
        files = []
        for line in git(root, "ls-tree", "--full-tree", "-rz", commit).split(b"\0"):
            if not line:
                continue
            meta, path = line.decode().split("\t", 1)
            mode, _, blob = meta.split()
            if Path(path).name in LOCKS | UNPARSED or profile_kind(path):
                files.append(examine(root, path, mode, blob))
    except ValueError, OSError, subprocess.SubprocessError:
        return result
    link_profiles(files)
    parsed = bool(files) and all(f["status"] == "parsed" for f in files)
    result.update(commit=commit, files=files, status="parsed" if parsed else "incomplete")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, type=Path)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    data = inventory(args.path, args.commit)
    print(json.dumps(data, sort_keys=True, indent=2))
    return 0 if data["status"] == "parsed" else 3


if __name__ == "__main__":
    raise SystemExit(main())
