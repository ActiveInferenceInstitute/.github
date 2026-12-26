# Testing, lint and typecheck

The suite is small, offline and deterministic. It is the strongest evidence that a change here
does not break the standard, and it is what the `org` tier's criteria check for.

## Test

```bash
uv sync --frozen
uv run pytest -q
```

The focused offline suite covers:

| File | Covers |
| --- | --- |
| `tests/test_check_readiness.py` | evaluation kinds, determinism, statuses and waivers; unavailable discovery/YAML, indexed licenses, decimal thresholds and catalogue regex errors |
| `tests/test_public_ledger.py` | shared scope parsing, duplicate/case admission, private-name refusal and invalid-count errors |
| `tests/test_inverse_policy.py` | violating peers in either order, all-clean and absent inputs, and nonblocking inverse criteria |
| `tests/test_audit_required_contexts.py` | required-context coverage and comparison against captured rules and workflow definitions |

No test needs the network. The `github-api` kind is exercised through an injected client, so the
suite never calls GitHub. If a change needs a live API to test, it is not testable here and the
kind or the fixture is wrong.

## Native alert access receipt

Run the read-only check with the existing GitHub CLI login when you need to establish whether
native Dependabot and code-scanning alerts are observable across active public repositories.

```bash
audit_dir=$(mktemp -d)
uv run --frozen python scripts/audit_alert_access.py > "$audit_dir/native-alert-access.json"
```

Keep the file outside the checkout in a private directory. The receipt records the UTC date,
repository, default branch, scanner, HTTP status and whether the response contained an open
alert. The collector excludes private and archived repositories. It selects the default
branch for code scanning. The Dependabot query covers the repository.

The collector makes one request per scanner and repository with at most two requests in
flight. The GitHub CLI reduces a page of at most one open record to a count. The same
response supplies the HTTP status. Only a successful HTTP 200 with an empty array means
`no_open_alerts`. A denied request, a failed command, an unexpected record state or an
unreadable response gives `unavailable`. HTTP status 0 means no usable status was received.

Exit 0 means every scoped endpoint was observable, even when open alerts exist. Exit 3 means the
scope or one or more endpoints could not be observed. This check does not change permissions,
scan dependency versions, or establish coverage of released install profiles. The remaining scope
is tracked in [the native-alert inventory issue](https://github.com/ActiveInferenceInstitute/.github/issues/21).

### Compare visibility before interpreting the counts

Save each observation separately. Set `before` and `after` to the two private file paths
in collection order. The receipt stores
only the UTC date, so observations from the same day need an external ordering record.
A nonzero collection exit may still supply usable rows. Compare the two saved receipts
offline with [the comparison command](../../scripts/compare_alert_access.py).

```bash
uv run --frozen python scripts/compare_alert_access.py "$before" "$after"
```

Each scanner has seven counts for repositories observed on the same default branch.
Their sum must equal `same_branch`. For example, if one formerly positive endpoint is
now empty and another returns 403, expect one `open_to_empty` and one `visibility_lost`.
An unreadable response with HTTP 200 also counts as unavailable. Restored visibility
and continuous unavailability have their own counts. A branch change, arrival or
departure goes into the scope totals only. If repository discovery failed, even the
scope difference is unknown. A repeated active repository in discovery invalidates
that observation because pagination may have omitted other repositories.

| Exit | Interpretation |
| --- | --- |
| 0 | Both receipts covered the same repositories, branches and scanners with observable responses. Open results may remain. |
| 2 | The input was unreadable, inconsistent or out of chronological order. Collect fresh receipts. |
| 3 | Scope changed or coverage was incomplete. Check the local originals before acting. |

The aggregate omits repository names, branch names and finding details. Retain the
original observations privately. Branch names can point to different commits. Use the
[committed dependency inventory](dependency-inventory.md) at each source revision
and the project's release checks to investigate changes. An empty response cannot
establish which code shipped, why a finding disappeared or whether a fix was effective.

## Reusable workflow inputs

[Revision tests](../../tests/test_workflow_revision.py) run the actual Bash input
checks from the GNN conformance, readiness and calendar release workflows. Each
input must contain exactly one lowercase 40-hex commit identifier. A trailing
newline, an additional line or a branch name must fail. The tests run just the
input checks and require neither a checkout action nor a hosted runner.
A valid spelling alone does not establish that the commit exists.

```sh
uv run --frozen pytest -q tests/test_workflow_revision.py
```

## Lint

```bash
uv run ruff check .
uv run ruff format --check .
mise exec -- actionlint
```

`actionlint` 1.7.12 and `shellcheck` 0.11.0 are pinned in [`mise.toml`](../../mise.toml);
`mise exec --` puts them on `PATH` (run `mise install` once to fetch them).
`actionlint` validates workflow syntax and expressions under `.github/workflows/`;
it does not verify that a version comment matches a pinned SHA. The org tier runs
it through `ORG-REUSABLE-WORKFLOWS`. Review workflow action pins and version
comments against upstream when updating those references.

## Typecheck

```bash
uv run mypy scripts
```

Runs through `uv run` so it uses the locked `mypy`. Do not install tools globally.

## Links in authoring pages and rendered manuscripts

When a project renders a manuscript, run its documentation checks against both places readers use.

| Check | Input | Expected link targets |
| --- | --- | --- |
| Public authoring and navigation | The exact tracked source commit | Files and directories in that commit, and explicitly referenced published artifacts |
| Rendered manuscript | A new staging directory produced from that commit by the authored renderer | Files staged alongside the manuscript, including regenerated figures and data |

In the public check, resolve each repository-relative target from the page containing it. Use the
Git tree as the source of files so an ignored `output/` directory from a previous run cannot make a
broken GitHub link pass. An authoring guide can name `output/data/manuscript_variables.json` as a
filesystem path and link to the tracked generator. A link meant to open an already published result
can point to its versioned release asset.

In the manuscript check, resolve relative targets from the staged document's location after running
the project's own generation and staging commands. Validate every required link and report its
source page and missing target. Record the input commit, render command and output directory with
the result. Keep the project's existing PDF and other native format checks in the gate.

Include a regression example where a generated file exists locally but an authoring-page link to it
fails the tracked-tree check. Include a staged link that passes with its generated target present and
fails when the target is missing. Run both checks in CI when the project has both audiences.

Run [the link checker](../../scripts/check_document_links.py) from this repository after
`uv sync --frozen`. Select the public pages explicitly so that paths intended for a
rendered edition are checked in their own context.

```bash
uv run --frozen python scripts/check_document_links.py --repo . --commit HEAD \
  README.md docs/manuscript/README.md
```

For a repeatable public guide review, use this selection instead of a page list.

```bash
uv run --frozen python scripts/check_document_links.py --repo /path/to/project \
  --commit "$revision" --public-guides
```

This mode selects tracked Markdown files directly in the root and in `docs/`.
It adds README, AGENTS, CONTRIBUTING, AUTHORING and INDEX files in `.aii/`,
`manuscript/` and each immediate child of `docs/`. Matching ignores case and
accepts `.md` and `.markdown`. Numbered manuscript chapters use the separate
staged check below. An empty selection is an input error. Use
`--paired-public-guides` when checking a staged edition in the same run.

For a known inaccessible GitHub project, add `--deny-github-repo OWNER/REPO`
once per excluded project. Keep the policy inputs outside public reports.
The checker counts GitHub and raw file links by referring page under
`disallowed`, without copying excluded names or URLs into that field.
The policy also checks full URLs such as `https://github.com/OWNER/REPO`
in ordinary Markdown paragraphs and table cells. Put literal examples in
code spans or fenced blocks. Plain repository names and link labels do not
count as destinations. This is a local comparison. Verify anonymous access
to replacement destinations independently and repair generated guides in
their producer.

For a rendered edition, run the project's own renderer in a clean checkout first. For example,
if `make edition` produced `edition/index.html` and `edition/chapters/results.md`, record that
command and supply the matching source revision.

```bash
uv run --frozen python scripts/check_document_links.py --repo /path/to/project \
  --commit "$revision" --stage /path/to/edition --renderer 'make edition' \
  index.html chapters/results.md
```

The first command reads both pages and destinations from the Git commit. The second reads
pages and targets only inside the edition. The renderer argument is recorded as supplied.
The operator must verify that the edition came from the recorded revision. Keep native
validation and the renderer's own evidence alongside this report.

The JSON records the exact commit, selected pages, number of relative paths checked, and
each missing target with its referring page. Exit 0 indicates no missing or disallowed links, 1 indicates
findings, and 2 indicates invalid input or an unreadable page. Review the count before
claiming coverage. The checker reads CommonMark links, images, tables and HTML `href` and
`src` attributes. It checks local path existence only. Use dedicated checks for fragment
IDs, absolute or site-root URLs, custom HTML bases, dynamically generated links and PDFs.

### Include nested authoring and validation guides

The default selection can miss a validation ledger below `docs/validation`
or a generated guide below `.aii/docs`. Use `--guide-root` once for each
directory whose Markdown files readers open directly on GitHub. For example,
this repository publishes nested guides, a reference manual and sidecar
instructions. Run this command from the standards checkout.

```bash
uv run --frozen python scripts/check_document_links.py --repo . --commit HEAD \
  --public-guides --guide-root docs/guides --guide-root docs/reference \
  --guide-root .aii/docs
```

Each directory adds all regular tracked `.md` and `.markdown` files below
it at the selected commit. Overlapping selections check each page once.
Supply the exact directory name relative to the Git root. Globs have no
special meaning. Each directory must contribute at least one Markdown
file, even if the default selection found other guides. A misspelled path,
an empty directory or an untracked build directory returns exit 2.

Review the returned page paths and hashes against the project's publication
layout. Keep directories of staged manuscript chapters out of the public
selection. Use the same `--guide-root` options with `--paired-public-guides`
to check a separate edition. A generated figure in that edition can satisfy
the chapter link while a public guide linking to the same build path still
fails. Compare each revision under the same directory and destination policy.

### Verify a guide and a rendered chapter together

Suppose the public guide links to a tracked script that generates a table.
The rendered chapter links to the table itself. Build the edition from the
reviewed revision in a fresh directory and run both checks in one command.
Replace the example paths and command with the project's actual inputs.

```bash
uv run --frozen python scripts/check_document_links.py \
  --repo /path/to/project --commit "$revision" \
  --paired-guide docs/README.md --paired-guide docs/manuscript/README.md \
  --stage /path/to/edition --renderer 'make edition' chapter/index.html
```

Both reports record the same resolved commit. The tracked check uses Git
objects even if a local build has populated ignored directories. The checker
ignores inherited Git environment variables and local replacement refs. This
also applies to receipt inputs. Make the selected commit and its objects
available locally first. Like the dependency inventory, this check requires
Git with `--no-lazy-fetch` support.

The staged check resolves paths inside the supplied edition. A missing path or a
disallowed repository in either report fails the command. Keep both reports
so that a repair to a public link cannot conceal a missing figure.

The tracked `sha256` map identifies the exact bytes read from Git for each
checked guide. The staged `sha256` map identifies the selected pages and the
regular files directly linked from them. A directory link checks existence only. Preserve
the native build record with this report. The renderer string records what
you ran and cannot establish the origin of a supplied edition. Continue
running the project's native checks for citations, equations, anchors and
publication metadata.

### Include generated guides alongside an edition

Listing only the root README can leave a generated `.aii/README.md` or a
new manuscript guide unchecked. Use `--paired-public-guides` for the same
tracked selection as `--public-guides` while keeping the positional paths
relative to the staged edition. Add `--paired-guide` for pages outside the
selection. The checker visits a guide only once even when selected twice.

For example, follow the [Skills build instructions](https://github.com/ActiveInferenceInstitute/aii-active-inference-skills/blob/4139689457333bf851322b07abd2eaa05156f60c/docs/manuscript/README.md#check-and-render)
in a clean Skills checkout. Then run the following from the standards
checkout. Use the source revision and renderer command from your build.

```bash
project=/path/to/aii-active-inference-skills
revision=$(git -C "$project" rev-parse HEAD)
uv run --frozen python scripts/check_document_links.py \
  --repo "$project" --commit "$revision" --paired-public-guides \
  --paired-guide docs/guides/worked-visuals.md \
  --stage "$project/dist/manuscript" \
  --render-receipt "$project/dist/manuscript/render-receipt.json" \
  --renderer 'python scripts/render_manuscript.py --template-dir ../template' \
  web/index.html
```

Review `tracked.pages` for generated guides and inspect `staged.receipt.findings`.
The selected guide set does not include every
Markdown file. Inspect any project-specific authoring pages in addition to
the defaults. Both sides apply any supplied `--deny-github-repo` policy.
For a generated page that directs readers to a restricted destination, fix
the source template, regenerate, commit and rerun against the new revision.
Use the repository's own public documentation for context. Preserve
machine-readable declarations and historical receipts. Verify replacement
URLs without signing in before reporting public availability.

### Discover pages in a rendered edition

An index can link to an existing chapter whose figure is missing. Checking
only the index verifies the chapter path. To inspect links inside the
chapter and any new appendices, add `--stage-root .` after rendering into
a fresh directory. This also covers pages omitted from site navigation.

Set `project` to the source repository, `revision` to the exact source commit,
`edition` to the directory the native build produced and `renderer` to the
command you ran. From the standards checkout, run the following.

```bash
uv run --frozen python scripts/check_document_links.py \
  --repo "$project" --commit "$revision" --paired-public-guides \
  --stage "$edition" --renderer "$renderer" --stage-root .
```

For a subset, replace `--stage-root .` with one or more literal directories,
such as `--stage-root chapters --stage-root appendices`. Add `index.html` as a
positional argument to include a separate entry page. Each directory must
contain at least one regular `.html`, `.htm`, `.md` or `.markdown` file at
any depth. Extensions ignore case. The checker resolves each page's links
within the edition, including links to assets outside the selected subtrees.

Compare `staged.stage_roots` and `staged.pages` with the expected layout.
Overlapping selections count each page once. The destination policy applies
to every discovered page. With `--render-receipt`, a new page missing from
the receipt produces an `unlisted` finding. Without a receipt the checker
cannot detect a chapter that the renderer omitted entirely unless a checked
link refers to it. Retain the native route or publication manifest.

Match each path component exactly, including capitalization, in selected
pages, relative links and receipt artifact names. An edition containing
`Chapter/Plot 1.svg` can use `Chapter/Plot%201.svg`. A link to
`chapter/Plot%201.svg` fails even on a case-insensitive build host. Check the
spelling in the renderer and the file list before publishing to a host that
distinguishes case.

Set `--stage` to the root of the edition. The checker rejects the source
checkout and its ancestors, including when you name individual pages.
Otherwise a relative link could reach a source file omitted from the bundle.
A dedicated output directory inside the checkout is valid. Discovery also
refuses empty selections, unreadable directories, symlinks and special files
in selected subtrees. Use the native checker for sites that rely on these
features, site-root URLs or custom routing.

### Check the published course as an example

The [course reading guide](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference/blob/b82d886a0d088e133f7e746c5c7552edc4da8452/manuscript/00_reading_guide.md)
uses a trace from the delivered edition. In the
[v1.0.0 release](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference/releases/tag/v1.0.0),
`web/manuscript__00_reading_guide.html` links to
`../traces/explore-averse.jsonl`. Set `project` to the course repository
and `edition` to the extracted `step-by-step-gnn` directory from the release
ZIP. Verify the ZIP digest, the source and file hashes in `artifacts.json`
and the renderer and output hashes in `render.json` first. Keep those native
records alongside the link report.

```bash
uv run --frozen python scripts/check_document_links.py \
  --repo "$project" --commit b82d886a0d088e133f7e746c5c7552edc4da8452 \
  --paired-public-guides --stage "$edition" --stage-root web \
  --renderer 'Course v1.0.0 release, docxology/template@ea8d0d47339fdc59b9447a5331569fa91a90426b'
```

The release has five tracked guides with 25 relative paths and 20 rendered
HTML pages with 928 relative paths. Removing just the named trace from a
disposable copy produces 16 missing destinations in the rendered report.
The tracked report stays unchanged.

### Check the edition against its build receipt

Two editions can have identical HTML links and different PDFs. For the
[Skills renderer](https://github.com/ActiveInferenceInstitute/aii-active-inference-skills/blob/4139689457333bf851322b07abd2eaa05156f60c/scripts/render_manuscript.py)
and other producers of `aii-manuscript-render/v1`, supply `--render-receipt`
as above. Use the exact source commit the renderer recorded. A merge with
the same tree has a different commit ID. Render again to verify that revision.

The checker compares every declared input with a regular Git blob at that
commit and every listed output with the staged bytes, including unlinked
files. It records the receipt SHA-256, revision, file counts and findings.

| Finding | What to check |
| --- | --- |
| `revision` or `dirty` | The recorded source differs from the requested commit or the renderer reported local edits. |
| `source` or `artifact` | A declared file is missing, outside the selected root or differs from its recorded digest. |
| `unlisted` | The receipt omits a checked page or directly linked regular file. |

Findings fail the check with exit code 1. An invalid record or an invocation
without a stage exits with code 2. Omit the option for link checks alone.
A match establishes consistency with the supplied receipt. It cannot
authenticate its issuer, certify the build process or audit unlisted files
outside the link check. Keep the native build evidence.

## Readiness (the repository's own gate)

This repository is measured against the `org` tier. `--github` is required for a `0`/`1`
answer: the `CORE-INHERIT-*` criteria are `github-api`, so an offline `--check` exits `3` by
design rather than claiming a pass.

Verify that your active `gh` session can read the GitHub organization and this
repository. The checker uses that session for the live reads.

```bash
gh auth status --hostname github.com
mise exec -- uv run --frozen python scripts/check_readiness.py \
  --repo ActiveInferenceInstitute/.github --path . --check --github
```

Historical runs qualify only their recorded source and runtime. Current
acceptance requires Python >=3.15; a Python 3.14 receipt does not establish that
floor. Use the locked environment in CI, or explicitly bind an existing
compatible interpreter for an offline source check:

```bash
python -B -m pytest -q -o addopts= -p no:cacheprovider \
  tests/test_check_readiness.py tests/test_public_ledger.py tests/test_inverse_policy.py
```

Cold-cache synchronization and locked-environment qualification remain separate
from a focused check; do not present a borrowed runtime as a frozen-lock install.
