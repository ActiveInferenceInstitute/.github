# The public readiness ledger

The [December 23, 2026 snapshot](../../standards/public-ledger.json)
covers all 95 active repositories in the [captured public
inventory](../../standards/public-inventory.json). The six archived public
repositories remain identifiable by `archived: true` in that inventory.
Use the [archived reading routes](archives.md) for their historical documentation.
They have no rows in this measurement. The scope contains public projects
only. A private count of zero means the configured scope contained no private
rows; private repositories such as `ActiveInferenceInstitute/aii-orchestrator`
are intentionally outside the public inventory and ledger (see
[the scope decision](#public-only-scope-and-private-repositories)).
The [December 14 snapshot](https://github.com/ActiveInferenceInstitute/.github/blob/37e1cdeb6676b730e019b222c17690b21759c56f/standards/public-ledger.json)
retains its 60 public rows, and the [November snapshot](https://github.com/ActiveInferenceInstitute/.github/blob/d518df52bf9255c355fe9323ca9507889c09a4e9/standards/public-ledger.json)
retains its original public rows and private aggregate.

Each active row names its default branch and the exact commit measured by
[the checker at this revision](https://github.com/ActiveInferenceInstitute/.github/blob/62f319ab9d562576881f01e877716a97cb20316b/scripts/check_readiness.py).
The checker ran in both report and gate modes with GitHub reads enabled
and waiver date `2026-12-23`. For each repository, both modes produced the
same JSON. Across 8,265 criterion results, 1,573 failed. Of those failures,
830 were blocking and affected 88 projects. No checks were unavailable
or waived. A project's own release tests have a separate scope.

The [publication tools](../guides/scientific-publishing.md) enter this
snapshot as Python libraries. Each of the four has five advisory findings
and no blocking failures. Review the individual criterion evidence before
adopting a tool in a release workflow.

Since December 14, the inventory added 35 active public repositories, including
the GNN research and domain repositories indexed on the
[GNN release page](../../standards/gnn-releases.md). No active repository
departed and the archived set is unchanged. The [previous public measurement](https://github.com/ActiveInferenceInstitute/.github/blob/37e1cdeb6676b730e019b222c17690b21759c56f/standards/public-ledger.json)
remains available. Use the [Homeward comparison](../guides/scientific-publishing.md#trace-a-change-in-scientific-evidence)
to examine the separate question of which scientific results depend on a revision.

> **Never hand-edit either snapshot.** Capture the inventory from GitHub
> and generate the ledger with `scripts/build_public_ledger.py`. Keep the
> operator's scope and raw reports private.

## Comparing the snapshot with GitHub

Replay the recorded membership and selected commits offline from the
repository root.

```bash
uv run --frozen python scripts/reconcile_public_ledger.py \
  --inventory standards/public-inventory.json --check-revisions
```

For this capture, the canonical membership digest is
`68cd0479e2c2ec9fbf7497a14f1cc7470d62c61abf4c9da29d36d7d4a55656f7`.
The selected revisions digest is
`7abbd06c50c6991e5114dc69501677bb6da8bacc2e59025b8f2adcc3a458702a`.
The latter hashes the sorted active triples of repository name, default
branch and exact commit. A later merge, including publication of this
snapshot, can advance a branch.

For a fresh comparison, run the following in Bash. Supply a new output
location outside the checkout. Review changes to public membership against
the configured scope before measuring projects.

```bash
(
  set -euo pipefail
  umask 077
  : "${inventory:?Set inventory to a new output path}"
  set -C
  gh api graphql --paginate --slurp -f query='
    query($endCursor: String) {
      organization(login:"ActiveInferenceInstitute") {
        repositories(first:100, privacy:PUBLIC, after:$endCursor) {
          totalCount pageInfo { hasNextPage endCursor }
          nodes { nameWithOwner isPrivate visibility isArchived
                  defaultBranchRef { name target { oid } } }
        }
      }
    }' |
    jq -eS '
      map(.data.organization.repositories) |
      if (map(.nodes[]) | length) != .[0].totalCount or .[-1].pageInfo.hasNextPage
      then error("incomplete inventory") else . end |
      [.[] | .nodes[] |
        {full_name:.nameWithOwner, private:.isPrivate,
         visibility:(.visibility | ascii_downcase), archived:.isArchived} +
        (if .isArchived then {} else
          {default_branch:.defaultBranchRef.name, commit:.defaultBranchRef.target.oid}
        end)
      ] | sort_by(.full_name | ascii_downcase)' > "$inventory"
  uv run --frozen python scripts/reconcile_public_ledger.py \
    --inventory "$inventory" --check-revisions
)
```

The report identifies missing active projects and retained archives.
It counts names outside the public inventory without displaying them.
`--check` compares membership only. `--check-revisions` also checks every
active default branch and commit against the supplied inventory. Exit
`1` means a difference, and `2` means invalid inputs. Neither option
reruns readiness criteria. See the ledger itself for unavailable checks.

## Building it

Run from this repository’s root. Set `scope` to the operator’s private scope
table and `checkout_root` to the directory its `rel` paths are relative to.
The raw fleet report contains private identities and criterion evidence. The
subshell stores it in a fresh operator-only temporary directory, keeps it
out of terminal output, and removes it when the commands finish.

```bash
scope=/path/to/private/scope.tsv
checkout_root=/path/to/checkouts
(
  set -eu
  umask 077
  report_dir=$(mktemp -d "${TMPDIR:-/tmp}/aii-readiness.XXXXXX")
  trap 'rm -f -- "$report_dir/fleet-report.json"; rmdir -- "$report_dir"' EXIT

  uv run --frozen python scripts/check_readiness.py \
    --all --scope "$scope" --root "$checkout_root" --json \
    > "$report_dir/fleet-report.json"
  uv run --frozen python scripts/build_public_ledger.py \
    --report "$report_dir/fleet-report.json" --scope "$scope" \
    --out standards/public-ledger.json
)
```

For a refresh, use the selected commits on clean checkouts. Record default
branches in the scope table where Git cannot resolve them. Add `--github`
for live inheritance checks and pass a fixed `--today YYYY-MM-DD` for
waiver evaluation. Keep every `unavailable` result. Run the builder twice
and compare the bytes. Use `--check-revisions` on the new inventory and
ledger before publishing both files together.

Exit `0` means the ledger was written (or printed with no `--out`). Exit `2` means a usage,
scope or report error — including a boundary violation, which refuses to write rather than
publishing a leak. Keep the scope table and any retained raw report in storage
only the operator can access. Run these commands where only the operator can
see error output, since a diagnostic can name a scope entry. Review the
generated `standards/public-ledger.json` before publishing it.

## Schema

The ledger schema is `aii-readiness-ledger/v1`. Its status vocabulary is exactly the checker's
five statuses (`pass`, `fail`, `waived`, `unavailable`, `not-applicable`). Entries identify
repositories as `OWNER/REPO` and never as a bare quoted name — a bare name could collide with
the catalogue's `forbid` pattern, which matches `aii-[a-z]+` case-insensitively and therefore
also matches the *public* `aii-org`.

## How visibility is decided

Visibility comes from the **scope table**, never from a disk walk or a language guess. A scope
row is public when its relative path carries the `Public` segment and private when it carries
`Private`; a row with neither segment is a configuration error and stops the build. That makes
the public/private split a configuration fact that can be reviewed, not an inference.

The builder reuses the readiness checker's named-column scope parser, so column
order does not change identity or visibility. Duplicate repository identities,
including case-only collisions, are rejected before publication. Private-name
and repository-URL checks are case-insensitive.

## Proving the boundary

`ORG-LEDGER-PUBLIC-ONLY` asks whether the shipped ledger matches the catalogue's `forbid`
pattern. The wider gate is:

```bash
uv run --frozen python scripts/check_ledger_boundary.py \
  --ledger standards/public-ledger.json \
  --scope /path/to/private/scope.tsv
```

It scans the ledger against the scope table and fails on **any** occurrence of a private
repository name or repository URL, quoted or not, and it applies the catalogue's `forbid`
pattern too — so a ledger that would fail the criterion is rejected before publication. Exit
`0` is clean, `1` prints every finding, `2` is a usage/scope/catalogue error.

Screen both the candidate ledger and its public inventory with the boundary
command. For a public-only measurement, include the private identities to
screen in a separate restricted boundary table. Keep the public build
scope unchanged. Never commit either table.

Because the boundary command needs a scope table it is an **owner-operated** check: it runs
where the private scope lives. The public CI gate runs the criterion-level version instead and
cannot prove the wider claim on its own. See [`standard.md`](standard.md) for the tier rules and
[`../../standards/README.md`](../../standards/README.md) for the human contract.

### Public-only scope and private repositories

The configured scope behind this snapshot contains public repositories only.
`ActiveInferenceInstitute/aii-orchestrator` is a private repository with its own
`.aii/readiness.json` and self-contained manual CI, so it is intentionally absent
from `standards/public-inventory.json` and `standards/public-ledger.json`; that
absence is a recorded scope decision, not a missed public measurement. If an
operator later adds private rows to the scope table, `build_public_ledger.py`
publishes only aggregate private counts in `private`, never names. Regenerate the
snapshot through the documented builder; never hand-add a repository to the public
inventory or ledger.

## Review archived reading routes

The [archive guide](archives.md) helps readers open public documentation at
the revision they are citing. The [review record](archive-review.json)
supplements the inventory, whose archived rows carry no commit ID. Keep
these observations outside active readiness counts.

To repeat the offline check from the standards checkout, run the following.

```bash
uv run --frozen python scripts/build_archive_guide.py --check docs/reference/archives.md
```

This compares the exact generated page with the saved copy and checks
membership against the archived public entries. Exit code 1 indicates a
changed page or record. Exit code 2 indicates incomplete or invalid inputs.
The offline check cannot confirm a live URL or establish a new source revision.

For a fresh review, capture the current public default commit and tree for
each archive. Run the [public guide selector](../guides/testing.md#links-in-authoring-pages-and-rendered-manuscripts)
on those exact objects with the same restricted-destination policy as for
active projects. Record the selected page count, relative paths checked,
missing paths and SHA-256 digests of affected pages. Omit restricted URLs.
Open each suggested reader page without signing in. Confirm HTTP 200 and
hash the raw file from that revision. A page with historical references
may still explain the project without requiring access to those dependencies.

If an observation is missing or a path fails, retain the dated guide and
investigate before publishing a new snapshot. After reviewing the JSON,
run the builder without `--check` to inspect its Markdown output. Review
the record and the corresponding guide together. Leave archived files and
earlier ledger measurements intact.

## Compare two observations

A repository can move through several commits without changing any criterion.
A linter upgrade can change the outcome on the same commit. To distinguish the
two, use one directory per observation, each containing these three files.

| File | Input |
| --- | --- |
| `ledger.json` | A full public ledger, including private counts only |
| `inventory.json` | The trusted public inventory captured for that observation, including active default branches and full commits |
| `context.json` | Measured inputs to the checker, as shown below |

For a historical capture, use `{}` when the original run context is unknown.
Omitted fields become null. Record the checker checkout commit in `checker`
and the SHA-256 of the rules file in `rules` when known. The optional
`waiver_date` is the date used for evaluation. Version fields accept numeric
components separated by dots. Here is a partial capture.

```json
{"waiver_date":"2026-12-15","python":"3.15.2","shellcheck":"0.11.0","actionlint":"1.7.12","uv":"0.13.12"}
```

Run the comparison in the reviewed checkout.

```bash
uv run --frozen python scripts/compare_readiness.py earlier later > comparison.json
```

Read `context_changes` and `unknown_context` before attributing any difference
to code. Use the two digests for inventory membership and branch revisions to
identify the inputs. The report separates revisions, tiers, criterion outcomes
and blocking flags. An unavailable observation remains visible. A change from
waived to failed can reflect the evaluation date. Confirm expiry against the
reviewed manifest. The command cannot infer the cause of a change.

Both inputs must reconcile exactly against their respective public inventories.
Supply trusted inventories from GitHub. Only the later inventory provides names
for output. Departures are counts. Paths, diagnostic text and waiver reasons
stay in the source records. Private counts remain aggregate. Exit 2 indicates
a malformed or ambiguous input or a criterion set incompatible with the
reviewed catalogue. Use the existing membership comparison when two different
catalogues cannot be aligned. Exit 0 means the comparison completed, including
when a blocking check failed. Use the readiness gate to assess the current
revision and the project's own checks for scientific and release decisions.
