#!/usr/bin/env python3
"""Decide whether a pull request carries a gate record tied to its head commit.

Repositories in this organization without hosted pull-request CI have no status
check to read. The only evidence that a change was gated is a record in the pull
request: the command that ran, the head commit it ran against, and the result.
This program reads the body and comments and answers one question -- is there a
record for *this* head? -- so that the answer does not depend on a reviewer's
regex.

The rules exist because each of them was broken by a real record:

* The head SHA must be the full 40 hexadecimal characters. A truncated SHA
  (``ff665fad``) reads like a record but cannot be tied to a commit; none of the
  twelve characters are unique against the repository's history.
* A SHA is not a record. The head must appear in a block that also names a
  command and states a result, because "merged on head X" is a claim and
  "``./run.sh gates`` on head X: 758 passed, exit 0" is evidence.
* The refusal note itself ("Gate evidence needed before merge") quotes a SHA to
  say what is missing. It is never evidence, even in the hypothetical where it
  quotes a full one.
* A result without a quantity is not a result. ``Result: passed`` is the same
  claim the record exists to replace; a count, an exit code, or ``Ran N tests``
  is what makes it checkable.

Exit codes, in the style of the other scripts here:

    0  a record for the requested head exists
    1  no record for that head (the body and every comment were read)
    2  the request could not be evaluated -- bad arguments, no ``gh``, or an
       API error -- never a pass

Usage::

    python3 scripts/check_gate_record.py --repo OWNER/NAME --pr 123
    python3 scripts/check_gate_record.py --repo OWNER/NAME --pr 123 --head SHA --json
    python3 scripts/check_gate_record.py --texts-json captured.json --head SHA
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

HEAD_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")

# A record is written by a person; these are the phrases a merge gate uses to
# say a record is missing. They quote a SHA and must never be read as evidence.
REFUSAL_MARKERS = (
    "gate evidence needed",
    "cannot be tied to the current head",
    "gate record in the pr",
)

# Any of these starts a command. The list is deliberately about *invocation*
# rather than about a named tool, so a new gate script is covered before it is
# added here.
COMMAND_MARKERS = (
    "command:",
    "commands:",
    "ran ",
    "./run.sh",
    "sh run.sh",
    "uv run",
    "uv sync",
    "pytest",
    "python3 ",
    "python -m",
    "npm test",
    "cargo test",
    "make ",
)

# A result states a quantity or an exit status. "passed" alone is the claim a
# record replaces, so it does not count.
RESULT_PATTERNS = (
    re.compile(
        r"\b\d[\d,]*\s+(?:tests?|checks?|cases?|files?|links?|packages?|modules?|passed|failures?|errors?|skipped)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bRan\s+\d[\d,]*\s+tests?\b", re.IGNORECASE),
    re.compile(r"\bexit\s+(?:code\s+)?0\b", re.IGNORECASE),
    re.compile(r"\b\d[\d,]*\s+passed\b", re.IGNORECASE),
    re.compile(r"^OK$", re.MULTILINE),
)


@dataclass(frozen=True)
class GateRecord:
    """A command and a result, tied to one exact head commit."""

    head_sha: str
    command: str
    result: str
    source_index: int


def _contains_head(text: str, head_sha: str) -> bool:
    """True when the exact 40-character SHA appears as a standalone token."""
    pattern = re.compile(rf"(?<![0-9a-fA-F]){re.escape(head_sha)}(?![0-9a-fA-F])")
    return pattern.search(text) is not None


def _first_command_line(text: str) -> str | None:
    for line in text.splitlines():
        lowered = line.lower()
        if any(marker in lowered for marker in COMMAND_MARKERS):
            return line.strip()
    return None


def _first_result_line(text: str) -> str | None:
    for line in text.splitlines():
        if any(pattern.search(line) for pattern in RESULT_PATTERNS):
            return line.strip()
    return None


def classify(text: str, head_sha: str, *, source_index: int = 0) -> GateRecord | None:
    """Return a record if ``text`` is one for ``head_sha``, else ``None``."""
    if not HEAD_SHA_RE.match(head_sha):
        raise ValueError(f"head SHA must be 40 hexadecimal characters, got {head_sha!r}")
    lowered = text.lower()
    if any(marker in lowered for marker in REFUSAL_MARKERS):
        return None
    if not _contains_head(text, head_sha):
        return None
    command = _first_command_line(text)
    result = _first_result_line(text)
    if command is None or result is None:
        return None
    return GateRecord(head_sha=head_sha, command=command, result=result, source_index=source_index)


def find_record(texts: list[str], head_sha: str) -> GateRecord | None:
    """The newest record for ``head_sha``, searching comments in the given order."""
    if not HEAD_SHA_RE.match(head_sha):
        raise ValueError(f"head SHA must be 40 hexadecimal characters, got {head_sha!r}")
    found: GateRecord | None = None
    for index, text in enumerate(texts):
        record = classify(text, head_sha, source_index=index)
        if record is not None:
            found = record
    return found


def _gh(*args: str) -> str:
    result = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"gh {' '.join(args)} failed")
    return result.stdout


def fetch_texts(repo: str, pr: int) -> tuple[str, list[str]]:
    """Return ``(head_sha, [body, *comment bodies])`` for a pull request.

    Comments are requested as one complete JSON array, paginated with
    ``--paginate --slurp`` so a record after the first 100 comments is still
    read. The array is parsed as JSON, never split on newlines: a record is a
    multi-line block, and splitting it line by line leaves each line holding
    one of head, command and result separately, which reads as "no record" for
    every real record.
    """
    head_sha = _gh(
        "pr", "view", str(pr), "-R", repo, "--json", "headRefOid", "--jq", ".headRefOid"
    ).strip()
    body = _gh("pr", "view", str(pr), "-R", repo, "--json", "body", "--jq", ".body")
    raw = _gh(
        "api",
        f"repos/{repo}/issues/{pr}/comments?per_page=100",
        "--paginate",
        "--slurp",
    )
    # gh does not support --jq with --slurp. Keep page and comment boundaries
    # intact and reject malformed responses instead of reporting no evidence.
    pages = json.loads(raw)
    error = f"unexpected comment payload for {repo}#{pr}"
    if not isinstance(pages, list):
        raise TypeError(error)
    comments: list[str] = []
    for page in pages:
        if not isinstance(page, list):
            raise TypeError(error)
        for comment in page:
            if not isinstance(comment, dict) or "body" not in comment:
                raise TypeError(error)
            value = comment["body"]
            if value is not None and not isinstance(value, str):
                raise TypeError(error)
            comments.append(value or "")
    return head_sha, [body, *comments]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", help="OWNER/NAME; required unless --texts-json is given")
    parser.add_argument("--pr", type=int, help="pull request number")
    parser.add_argument(
        "--head", help="head SHA to check; defaults to the pull request's live head"
    )
    parser.add_argument(
        "--texts-json", type=Path, help="offline capture: a JSON list of text blocks"
    )
    parser.add_argument("--json", action="store_true", help="print the record as JSON")
    args = parser.parse_args(argv)

    try:
        if args.texts_json is not None:
            texts = json.loads(args.texts_json.read_text(encoding="utf-8"))
            if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
                print("error: --texts-json must hold a list of strings", file=sys.stderr)
                return 2
            head_sha = args.head
            if head_sha is None:
                print("error: --head is required with --texts-json", file=sys.stderr)
                return 2
        else:
            if args.repo is None or args.pr is None:
                print("error: --repo and --pr are required", file=sys.stderr)
                return 2
            live_head, texts = fetch_texts(args.repo, args.pr)
            head_sha = args.head or live_head
    except (RuntimeError, TypeError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    try:
        record = find_record(texts, head_sha)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if record is None:
        if args.json:
            print(json.dumps({"head": head_sha, "record": None}, indent=2))
        else:
            print(f"no gate record for head {head_sha}")
        return 1

    if args.json:
        print(json.dumps(asdict(record), indent=2))
    else:
        print(f"record for head {head_sha}")
        print(f"  command: {record.command}")
        print(f"  result:  {record.result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
