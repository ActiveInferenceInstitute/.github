"""Check selected reader pages against a commit or a separate rendered edition."""

import argparse
import hashlib
import json
import os
import posixpath
import re
import stat
import subprocess
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from document_receipt import verify_receipt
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


def links(page: str, source: str, *, bare_urls: bool = False) -> Iterator[str]:
    html = Assets()
    if page.lower().endswith((".html", ".htm")):
        html.feed(source)
    elif page.lower().endswith((".md", ".markdown")):
        parser = MarkdownIt("commonmark", {"linkify": bare_urls}).enable("table")
        if bare_urls:
            if parser.linkify is None:
                raise ValueError("Repository policy requires markdown-it-py[linkify]")
            # Preserve Markdown syntax and code examples. Do not guess links from filenames.
            parser.linkify.set({"fuzzy_link": False, "fuzzy_email": False})
            parser.enable("linkify")
        for block in parser.parse(source):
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
    """Read the selected repository's local objects, even when called by a Git hook."""
    return subprocess.check_output(
        ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", repo, *args],
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


def staged(root: Path, name: str, directories: dict[Path, set[str]]) -> Path | None:
    """Require the edition's actual spellings, including on case-insensitive hosts."""
    path = root
    for part in PurePosixPath(name).parts:
        if path not in directories:
            if not path.is_dir():
                return None
            directories[path] = {entry.name for entry in path.iterdir()}
        if part not in directories[path]:
            return None
        path = (path / part).resolve()
        if not path.is_relative_to(root):
            return None
    return path if path.exists() else None


def relative_directory(name: str) -> PurePosixPath:
    root = PurePosixPath(name)
    if (
        not root.parts
        or root.is_absolute()
        or ".." in root.parts
        or root.as_posix() != name
        or "\\" in name
    ):
        raise ValueError("Expected a canonical relative directory")
    return root


def staged_pages(stage: Path, name: str) -> set[str]:
    """Walk a literal edition subtree without following directory or file aliases."""
    root = stage
    if name != ".":
        for part in relative_directory(name).parts:
            # Match the edition spelling even on a case-insensitive filesystem.
            if not any(entry.name == part for entry in root.iterdir()):
                raise ValueError(f"Unknown staged directory {name}")
            root /= part
            if not stat.S_ISDIR(root.lstat().st_mode):
                raise ValueError("Expected a staged directory without symlinks")

    found = set()
    pending = [root]
    while pending:
        # iterdir and lstat propagate read errors. A partial scan must not look complete.
        for entry in sorted(pending.pop().iterdir()):
            mode = entry.lstat().st_mode
            if stat.S_ISDIR(mode):
                pending.append(entry)
            elif not stat.S_ISREG(mode):
                raise ValueError("Stage discovery requires regular files and directories")
            elif entry.name.casefold().endswith((".html", ".htm", ".md", ".markdown")):
                found.add(entry.relative_to(stage).as_posix())
    if not found:
        raise ValueError(f"No HTML or Markdown pages below staged directory {name}")
    return found


def source_digest(repo: Path, commit: str, name: str) -> str | None:
    entry = git(repo, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", commit, "--", name)
    if not entry.startswith(b"100"):
        return None
    return hashlib.sha256(git(repo, "cat-file", "blob", f"{commit}:{name}")).hexdigest()


def artifact_digest(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(
    repo: Path,
    revision: str,
    pages: list[str],
    stage: Path | None,
    renderer: str | None,
    *,
    public_guides: bool = False,
    guide_roots: tuple[str, ...] = (),
    stage_roots: tuple[str, ...] = (),
    render_receipt: Path | None = None,
    deny_github_repo: tuple[str, ...] = (),
) -> dict[str, object]:
    if render_receipt and not stage:
        raise ValueError("--render-receipt requires a staged edition")
    if public_guides and stage:
        raise ValueError("Public guide discovery requires a Git tree")
    if guide_roots and not public_guides:
        raise ValueError("Guide roots require public guide discovery")
    for name in guide_roots:
        relative_directory(name)
    if stage_roots and not stage:
        raise ValueError("--stage-root requires a staged edition")
    if not pages and not public_guides and not stage_roots:
        raise ValueError("Supply a page, --public-guides or --stage-root")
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
        if repo.resolve().is_relative_to(stage):
            raise ValueError("The edition directory cannot contain the source checkout")
        for name in sorted(set(stage_roots)):
            pages.extend(staged_pages(stage, name))
    else:
        tree = git(repo, "ls-tree", "--full-tree", "-rtz", commit)
        discovered: set[str] = set()
        matched: set[str] = set()
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            metadata, _, raw_path = entry.partition(b"\t")
            path = raw_path.decode()
            tracked.add(path)
            if not (public_guides and metadata.startswith(b"100")):
                continue
            if GUIDES.fullmatch(path):
                discovered.add(path)
            if guide_roots and path.casefold().endswith((".md", ".markdown")):
                for name in guide_roots:
                    if path.startswith(name + "/"):
                        discovered.add(path)
                        matched.add(name)
        if unmatched := sorted(set(guide_roots) - matched):
            raise ValueError(f"No tracked Markdown pages below {unmatched}")
        if public_guides and not discovered:
            raise ValueError("No tracked public guides at this revision")
        pages.extend(discovered)
    directories: dict[Path, set[str]] = {}
    digests: dict[str, str] = {}
    checked = 0
    missing = []
    for page in sorted(set(pages)):
        if not page or PurePosixPath(page).is_absolute() or ".." in PurePosixPath(page).parts:
            raise ValueError(f"Use a page relative to the selected root: {page}")
        if stage:
            file = staged(stage, page, directories)
            if file is None or not file.is_file():
                raise ValueError(f"Missing staged page: {page}")
            data = file.read_bytes()
        else:
            data = git(repo, "cat-file", "blob", f"{commit}:{page}")
        digests[page] = hashlib.sha256(data).hexdigest()
        for target in links(page, data.decode("utf-8"), bare_urls=bool(disallowed)):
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
                item = staged(stage, name, directories)
                if item is not None and item.is_dir():
                    continue
                if name in digests:
                    continue
                if digest := artifact_digest(item):
                    digests[name] = digest
                    continue
            elif not outside and name in tracked:
                continue
            missing.append({"page": page, "target": target})
    result: dict[str, object] = {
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

    if stage_roots:
        result["stage_roots"] = sorted(set(stage_roots))
    if render_receipt and stage:
        result["receipt"] = verify_receipt(
            render_receipt,
            commit,
            digests,
            lambda name: source_digest(repo, commit, name),
            lambda name: artifact_digest(staged(stage, name, directories)),
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--render-receipt",
        type=Path,
        help="Check an aii-manuscript-render/v1 receipt against Git and the staged edition",
    )
    parser.add_argument("--repo", type=Path, required=True, help="Git source repository")
    parser.add_argument("--commit", default="HEAD", help="Source revision (default HEAD)")
    parser.add_argument("--stage", type=Path, help="Check the rendered edition in this directory")
    parser.add_argument(
        "--stage-root",
        action="append",
        default=[],
        metavar="DIR",
        help="Check HTML and Markdown below a staged directory. Repeat or use . for all pages.",
    )
    parser.add_argument("--renderer", help="Record the command that built the edition (never run)")
    parser.add_argument(
        "--public-guides", action="store_true", help="Discover tracked public guides"
    )
    parser.add_argument(
        "--guide-root",
        action="append",
        default=[],
        metavar="DIR",
        help="Extend public guide discovery with tracked Markdown below DIR. Repeat for more.",
    )
    parser.add_argument(
        "--deny-github-repo",
        action="append",
        default=[],
        metavar="OWNER/REPO",
        help="Count links, including bare Markdown URLs, without logging the repository name",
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
        if args.guide_root and not (args.public_guides or args.paired_public_guides):
            raise ValueError("--guide-root needs --public-guides or --paired-public-guides")
        if args.public_guides and (args.stage or args.pages):
            raise ValueError("--public-guides selects tracked pages only, without page arguments")
        if paired and not args.stage:
            raise ValueError("Paired guide checks require a separate staging directory")
        result = check(
            args.repo,
            args.commit,
            args.pages,
            args.stage,
            args.renderer,
            public_guides=args.public_guides,
            guide_roots=tuple(args.guide_root) if args.public_guides else (),
            stage_roots=tuple(args.stage_root),
            render_receipt=args.render_receipt,
            deny_github_repo=tuple(args.deny_github_repo),
        )
        failed = bool(result["missing"] or result["disallowed"])
        receipt = result.get("receipt")
        if isinstance(receipt, dict):
            failed |= bool(receipt["findings"])
        if paired:
            # Reuse the resolved object ID even if a branch moves during the check.
            tracked = check(
                args.repo,
                str(result["commit"]),
                args.paired_guide,
                None,
                None,
                public_guides=args.paired_public_guides,
                guide_roots=tuple(args.guide_root),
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
