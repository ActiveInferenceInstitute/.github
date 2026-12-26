"""Tests for the gate-record checker.

These pin the four rules the checker exists to enforce -- a full 40-character
head, a command, a stated result, and never reading a refusal note as evidence
-- and the honest exit codes: ``1`` is "no record", ``2`` is "could not check",
and an error never reports a pass.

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
SCRIPT = ROOT / "scripts" / "check_gate_record.py"

HEAD = "89f8b5dc6c8eca3cdd6a4f5060fab75925abd6cc"
OLD_HEAD = "07d219641a6a1111111111111111111111111111"


def _load_checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_gate_record", SCRIPT)
    assert spec is not None and spec.loader is not None, f"cannot load {SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_gate_record"] = module
    spec.loader.exec_module(module)
    return module


checker = _load_checker()


def test_markdown_bold_record_is_found() -> None:
    text = (
        "Local gate record for this prose-only change.\n\n"
        "- **Command:** `python3 run_gate.py --prepare docs content`\n"
        f"- **Head:** `{HEAD}` (`git rev-parse HEAD`)\n"
        "- **Result:** pass (exit 0) — docs pass 9.41s; content pass 4.67s\n"
    )
    record = checker.classify(text, HEAD)
    assert record is not None
    assert record.head_sha == HEAD
    assert "run_gate.py" in record.command


def test_plain_record_is_found() -> None:
    text = f"command: ./run.sh gates\nhead: {HEAD}\nresult: 758 passed, exit 0"
    assert checker.classify(text, HEAD) is not None


def test_full_head_without_a_command_is_not_a_record() -> None:
    text = f"Merged on head {HEAD} after review. Result: 758 passed, exit 0."
    assert checker.classify(text, HEAD) is None


def test_command_and_result_without_a_full_head_is_not_a_record() -> None:
    text = "command: ./run.sh gates\nhead: 89f8b5dc\nresult: 758 passed, exit 0"
    assert checker.classify(text, HEAD) is None


def test_result_without_a_quantity_is_not_a_record() -> None:
    text = f"command: ./run.sh gates\nhead: {HEAD}\nresult: passed"
    assert checker.classify(text, HEAD) is None


def test_refusal_note_is_never_a_record() -> None:
    text = (
        "Gate evidence needed before merge.\n\n"
        "Please add the command, the head SHA it ran against, and the result. "
        f"The record cannot be tied to the current head `{HEAD}`.\n"
        "For example: command: ./run.sh gates, result 758 passed."
    )
    assert checker.classify(text, HEAD) is None


def test_head_prefix_of_a_longer_hex_string_does_not_match() -> None:
    text = f"command: ./run.sh gates\nhead: {HEAD}f\nresult: 758 passed, exit 0"
    assert checker.classify(text, HEAD) is None


def test_record_for_a_different_head_is_rejected() -> None:
    text = f"command: ./run.sh gates\nhead: {OLD_HEAD}\nresult: 758 passed, exit 0"
    assert checker.classify(text, HEAD) is None


def test_newest_matching_record_wins() -> None:
    first = f"command: ./run.sh gates\nhead: {HEAD}\nresult: 700 passed, exit 0"
    second = f"command: ./run.sh gates\nhead: {HEAD}\nresult: 758 passed, exit 0"
    record = checker.find_record([first, second], HEAD)
    assert record is not None
    assert record.source_index == 1
    assert "758" in record.result


def test_short_head_raises_rather_than_guessing() -> None:
    with pytest.raises(ValueError):
        checker.classify("command: ./run.sh gates\nresult: 1 passed", "89f8b5dc")


def test_fetch_texts_keeps_a_multiline_comment_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    """A record is one multi-line block; splitting on newlines loses it.

    The first real run of this checker reported "no record" for a pull request
    that visibly had one, because the comment was split into single lines and
    no line held the head, the command and the result together.
    """
    comment = f"- command: ./run.sh gates\n- head: {HEAD}\n- result: 758 passed, exit 0"

    def fake_gh(*args: str) -> str:
        joined = " ".join(args)
        if "headRefOid" in joined:
            return f"{HEAD}\n"
        if "issues/" in joined:
            return json.dumps([[{"body": comment}]])
        return "a body with no record"

    monkeypatch.setattr(checker, "_gh", fake_gh)
    head_sha, texts = checker.fetch_texts("owner/repo", 1)
    assert head_sha == HEAD
    assert len(texts) == 2
    assert checker.find_record(texts, head_sha) is not None


def test_fetch_texts_paginates_past_one_hundred_comments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A record after position 100 must still be found."""
    record = f"command: ./run.sh gates\nhead: {HEAD}\nresult: 758 passed, exit 0"
    seen: list[tuple[str, ...]] = []

    def fake_gh(*args: str) -> str:
        seen.append(args)
        joined = " ".join(args)
        if "headRefOid" in joined:
            return f"{HEAD}\n"
        if "issues/" in joined:
            assert "--jq" not in args
            return json.dumps([[{"body": "discussion"}] * 100, [{"body": record}]])
        return "a body with no record"

    monkeypatch.setattr(checker, "_gh", fake_gh)
    head_sha, texts = checker.fetch_texts("owner/repo", 1)
    assert any("--paginate" in args and "--slurp" in args for args in seen)
    assert len(texts) == 102
    found = checker.find_record(texts, head_sha)
    assert found is not None
    assert found.source_index == 101
    assert "758" in found.result


@pytest.mark.parametrize("bad", ["{}", "[{}]", "[[null]]", "[[{}]]", '[[{"body": 7}]]'])
def test_reject_malformed_comment_pages(monkeypatch: pytest.MonkeyPatch, bad: str) -> None:
    monkeypatch.setattr(checker, "_gh", lambda *args: bad)
    with pytest.raises(TypeError, match="unexpected comment payload"):
        checker.fetch_texts("owner/repo", 1)


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_exit_zero_on_a_record(tmp_path: Path) -> None:
    capture = tmp_path / "texts.json"
    capture.write_text(
        json.dumps([f"command: ./run.sh gates\nhead: {HEAD}\nresult: 758 passed, exit 0"]),
        encoding="utf-8",
    )
    result = _run(["--texts-json", str(capture), "--head", HEAD, "--json"])
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["head_sha"] == HEAD


def test_cli_exit_one_when_no_record(tmp_path: Path) -> None:
    capture = tmp_path / "texts.json"
    capture.write_text(json.dumps(["a plain description with no record"]), encoding="utf-8")
    result = _run(["--texts-json", str(capture), "--head", HEAD])
    assert result.returncode == 1, result.stderr


def test_cli_exit_two_on_a_bad_head(tmp_path: Path) -> None:
    """A malformed head is "cannot check", never "no record" and never a pass."""
    capture = tmp_path / "texts.json"
    capture.write_text(json.dumps([]), encoding="utf-8")
    result = _run(["--texts-json", str(capture), "--head", "not-a-sha"])
    assert result.returncode == 2, result.stderr


def test_cli_exit_two_without_repo_or_capture() -> None:
    result = _run(["--head", HEAD])
    assert result.returncode == 2
    assert "required" in result.stderr
