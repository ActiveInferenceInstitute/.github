"""Compare a native manuscript render receipt with independently measured bytes."""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in the render receipt")
        result[key] = value
    return result


def _files(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or not value:
        raise ValueError("Expected a nonempty receipt file map")
    for name, digest in value.items():
        path = PurePosixPath(name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or path.as_posix() != name
            or "\\" in name
            or "\x00" in name
        ):
            raise ValueError("Expected canonical paths relative to the source or edition")
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Expected a SHA-256 digest for every file")
    return value


def verify_receipt(
    receipt: Path,
    commit: str,
    checked: dict[str, str],
    source_digest: Callable[[str], str | None],
    artifact_digest: Callable[[str], str | None],
) -> dict[str, object]:
    """Verify the claimed revision and every declared source and artifact.

    Reuse page and target hashes from the link check. A second read could
    observe a different edition if the producer replaces it during review.
    """
    raw = receipt.read_bytes()
    record = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(record, dict) or record.get("schema") != "aii-manuscript-render/v1":
        raise ValueError("Expected an aii-manuscript-render/v1 receipt")
    source = record.get("source")
    if not isinstance(source, dict) or source.get("dirty") is None:
        raise ValueError("Missing source.dirty field")
    if source["dirty"] is not True and source["dirty"] is not False:
        raise ValueError("Expected a boolean source.dirty field")
    revision = source.get("revision")
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", revision):
        raise ValueError("Expected a full source.revision commit ID")
    inputs = _files(record.get("inputs"))
    outputs = _files(record.get("artifacts"))

    findings = []
    if revision != commit:
        findings.append({"kind": "revision"})
    if source["dirty"]:
        findings.append({"kind": "dirty"})
    for name, expected in sorted(inputs.items()):
        if source_digest(name) != expected:
            findings.append({"kind": "source", "path": name})
    for name, expected in sorted(outputs.items()):
        actual = checked[name] if name in checked else artifact_digest(name)
        if actual != expected:
            findings.append({"kind": "artifact", "path": name})
    for name in sorted(checked.keys() - outputs.keys()):
        findings.append({"kind": "unlisted", "path": name})
    return {
        "schema": record["schema"],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "revision": revision,
        "sources": len(inputs),
        "artifacts": len(outputs),
        "findings": findings,
    }
