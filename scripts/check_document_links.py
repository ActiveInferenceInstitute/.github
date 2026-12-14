"""Check selected reader pages against a commit or a separate rendered edition."""

import argparse
import hashlib
import json
import posixpath
import re
import subprocess
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

GUIDES = re.compile(
    r"(?:(?:docs/)?[^/]+|(?:\.aii|docs/[^/]+|manuscript)/"
    r"(?:readme|agents|contributing|authoring|index))\.(?:md|markdown)",
    re.IGNORECASE,
)


def github_repository(url: str) -> str | None:
    """Recognize GitHub repository links without requesting or disclosing their targets."""
    parsed = urlsplit(url)
    if parsed.hostname not in {"github.com", "www.github.com", "raw.githubusercontent.com"}:
        return None
    parts = unquote(parsed.path, errors="strict").strip("/").casefold().split("/")
    if len(parts) < 2:
        return None
    return parts[0] + "/" + parts[1].removesuffix(".git")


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
    repo: Path,
    revision: str,
    pages: list[str],
    stage: Path | None,
    renderer: str | None,
    *,
    public_guides: bool = False,
    deny_github_repo: tuple[str, ...] = (),
) -> dict[str, object]:
    if public_guides and stage:
        raise ValueError("Public guide discovery requires a Git tree")
    if not pages and not public_guides:
        raise ValueError("Supply at least one page or --public-guides")
    if any(not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", s) for s in deny_github_repo):
        raise ValueError("Expected --deny-github-repo OWNER/REPOSITORY")
    pages = list(pages)
    disallowed = {s.casefold() for s in deny_github_repo}
    violations: dict[str, int] = {}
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
        tree = git(repo, "ls-tree", "--full-tree", "-rtz", commit)
        discovered = []
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            metadata, _, raw_path = entry.partition(b"\t")
            path = raw_path.decode()
            tracked.add(path)
            if public_guides and metadata.startswith(b"100") and GUIDES.fullmatch(path):
                discovered.append(path)
        if public_guides and not discovered:
            raise ValueError("No tracked public guides at this revision")
        pages.extend(discovered)
    digests: dict[str, str] = {}
    checked = 0
    missing = []
    for page in sorted(set(pages)):
        if not page or PurePosixPath(page).is_absolute() or ".." in PurePosixPath(page).parts:
            raise ValueError(f"Use a page relative to the selected root: {page}")
        if stage:
            file = staged(stage, page)
            if file is None or not file.is_file():
                raise ValueError(f"Missing staged page: {page}")
            data = file.read_bytes()
        else:
            data = git(repo, "cat-file", "blob", f"{commit}:{page}")
        digests[page] = hashlib.sha256(data).hexdigest()
        for target in links(page, data.decode("utf-8")):
            if disallowed and github_repository(target) in disallowed:
                violations[page] = violations.get(page, 0) + 1
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                continue
            checked += 1
            name = posixpath.normpath(
                posixpath.join(posixpath.dirname(page), unquote(url.path, errors="strict"))
            )
            outside = name.startswith(("/", "../")) or name == ".."
            if not outside and stage:
                item = staged(stage, name)
                if item is not None and item.is_dir():
                    continue
                if item is not None and item.is_file():
                    if name not in digests:
                        with item.open("rb") as stream:
                            digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
                    continue
            elif not outside and name in tracked:
                continue
            missing.append({"page": page, "target": target})
    return {
        "mode": "staged" if stage else "tracked",
        "commit": commit,
        "stage": str(stage) if stage else None,
        "renderer": renderer,
        "sha256": digests,
        "pages": sorted(set(pages)),
        "checked": checked,
        "missing": missing,
        "disallowed": [{"page": p, "occurrences": n} for p, n in violations.items()],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Git source repository")
    parser.add_argument("--commit", default="HEAD", help="Source revision (default HEAD)")
    parser.add_argument("--stage", type=Path, help="Check the rendered edition in this directory")
    parser.add_argument("--renderer", help="Record the command that built the edition (never run)")
    parser.add_argument(
        "--public-guides", action="store_true", help="Discover tracked public guides"
    )
    parser.add_argument(
        "--deny-github-repo",
        action="append",
        default=[],
        metavar="OWNER/REPO",
        help="Count links to this repository by page without logging its name",
    )
    parser.add_argument(
        "--paired-public-guides",
        action="store_true",
        help="Discover public guides alongside staged pages. Add --paired-guide for extras.",
    )
    parser.add_argument(
        "--paired-guide",
        action="append",
        default=[],
        metavar="PAGE",
        help="Check this tracked guide alongside staged pages. Repeat for more guides.",
    )
    parser.add_argument("pages", nargs="*", help="Page paths relative to the selected root")
    args = parser.parse_args()
    try:
        paired = args.paired_public_guides or bool(args.paired_guide)
        if args.public_guides and (args.stage or args.pages):
            raise ValueError("--public-guides selects tracked pages only, without page arguments")
        if paired and (not args.stage or args.stage.resolve() == args.repo.resolve()):
            raise ValueError("Paired guide checks require a separate staging directory")
        result = check(
            args.repo,
            args.commit,
            args.pages,
            args.stage,
            args.renderer,
            public_guides=args.public_guides,
            deny_github_repo=tuple(args.deny_github_repo),
        )
        failed = bool(result["missing"] or result["disallowed"])
        if paired:
            # Reuse the resolved object ID even if a branch moves during the check.
            tracked = check(
                args.repo,
                str(result["commit"]),
                args.paired_guide,
                None,
                None,
                public_guides=args.paired_public_guides,
                deny_github_repo=tuple(args.deny_github_repo),
            )
            failed |= bool(tracked["missing"] or tracked["disallowed"])
            result = {"mode": "paired", "tracked": tracked, "staged": result}
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
