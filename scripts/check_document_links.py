"""Check selected reader pages against a commit or a separate rendered edition."""

import argparse
import json
import posixpath
import subprocess
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


class Assets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base":
            raise ValueError("Pages with a custom HTML base require the native site checker")
        self.links.extend(v for k, v in attrs if k in {"href", "src"} and v)


def links(page: str, source: str) -> Iterator[str]:
    html = Assets()
    if page.lower().endswith((".html", ".htm")):
        html.feed(source)
    elif page.lower().endswith((".md", ".markdown")):
        for block in MarkdownIt("commonmark").enable("table").parse(source):
            for token in block.children or [block]:
                if token.type in {"html_inline", "html_block"}:
                    html.feed(token.content)
                elif token.type in {"link_open", "image"}:
                    yield str(token.attrGet("href") or token.attrGet("src") or "")
    else:
        raise ValueError(f"Expected an HTML or Markdown page: {page}")
    html.close()
    yield from html.links


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", repo, *args])


def staged(root: Path, name: str) -> Path | None:
    path = (root / name).resolve()
    return path if path.is_relative_to(root) and path.exists() else None


def check(
    repo: Path, revision: str, pages: list[str], stage: Path | None, renderer: str | None
) -> dict[str, object]:
    if bool(stage) != bool(renderer and renderer.strip()):
        raise ValueError("Supply --stage and --renderer together")
    commit = (
        git(repo, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
        .decode()
        .strip()
    )
    tracked: set[str] = {"."}
    if stage:
        stage = stage.resolve(strict=True)
        if not stage.is_dir():
            raise ValueError("Expected a staging directory")
    else:
        tree = git(repo, "ls-tree", "--full-tree", "-rtz", "--name-only", commit)
        tracked.update(p.decode() for p in tree.split(b"\0") if p)
    checked = 0
    missing = []
    for page in sorted(set(pages)):
        if not page or PurePosixPath(page).is_absolute() or ".." in PurePosixPath(page).parts:
            raise ValueError(f"Use a page relative to the selected root: {page}")
        if stage:
            file = staged(stage, page)
            if file is None or not file.is_file():
                raise ValueError(f"Missing staged page: {page}")
            source = file.read_text(encoding="utf-8")
        else:
            source = git(repo, "cat-file", "blob", f"{commit}:{page}").decode()
        for target in links(page, source):
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                continue
            checked += 1
            name = posixpath.normpath(
                posixpath.join(posixpath.dirname(page), unquote(url.path, errors="strict"))
            )
            if (
                name.startswith(("/", "../"))
                or name == ".."
                or (staged(stage, name) is None if stage else name not in tracked)
            ):
                missing.append({"page": page, "target": target})
    return {
        "mode": "staged" if stage else "tracked",
        "commit": commit,
        "stage": str(stage) if stage else None,
        "renderer": renderer,
        "pages": sorted(set(pages)),
        "checked": checked,
        "missing": missing,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Git source repository")
    parser.add_argument("--commit", default="HEAD", help="Source revision (default HEAD)")
    parser.add_argument("--stage", type=Path, help="Check the rendered edition in this directory")
    parser.add_argument("--renderer", help="Record the command that built the edition (never run)")
    parser.add_argument("pages", nargs="+", help="Page paths relative to the selected root")
    args = parser.parse_args()
    try:
        result = check(args.repo, args.commit, args.pages, args.stage, args.renderer)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return int(bool(result["missing"]))


if __name__ == "__main__":
    raise SystemExit(main())
