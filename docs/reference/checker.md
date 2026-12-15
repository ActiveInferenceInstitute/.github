# The readiness checker

`scripts/check_readiness.py` evaluates the criterion catalogue in
[`../../standards/tiers.yaml`](../../standards/tiers.yaml) against one repository or a whole fleet. It
is the only program that knows the five evaluation kinds; the criteria themselves are data.
The module docstring at the top of the script is the source of truth for its contract — this
page is the operator view.

## Command line

```bash
# Single repository: a report (no gate)
uv run --frozen python scripts/check_readiness.py \
  --repo ActiveInferenceInstitute/.github --path . --json

# Single repository: the blocking gate (exit codes below)
uv run --frozen python scripts/check_readiness.py \
  --repo OWNER/REPO --path PATH_TO_REPO --check

# Enable the github-api criteria with the active authenticated gh account
gh auth status --hostname github.com
uv run --frozen python scripts/check_readiness.py --repo OWNER/REPO --path PATH --github
```

For a fleet run, pass the operator’s scope TSV with `--scope` and the checkout
directory those paths resolve from with `--root`. Follow the
[private report and ledger commands](ledger.md#building-it) to capture the raw
output before reviewing or publishing a ledger. `--github` uses `gh`'s existing
authentication to read the configured endpoints.

| Flag | Meaning |
| --- | --- |
| `--repo OWNER/REPO` | a single-repository run (mutually exclusive with `--all`) |
| `--path PATH` | the working copy to measure; required with `--repo` |
| `--all` | evaluate every scope row; requires `--scope` |
| `--scope PATH` | the scope TSV (`repo<TAB>rel`) used by `--all` |
| `--root PATH` | checkout root for `--all`; pass the root for your scope table. The CLI defaults to `/Volumes/GitVault` when omitted. |
| `--standard PATH` | alternate catalogue; defaults to the in-repository `standards/tiers.yaml` |
| `--tier TIER` | override the tier for a single-repository run |
| `--json` | emit deterministic JSON instead of the human report |
| `--check` | apply the blocking gate and return its exit code |
| `--github` | opt into `github-api` criteria |
| `--today YYYY-MM-DD` | the date used for waiver expiry (default: today) |

Without `--check` the run is a **report** and always exits `0` after a successful build; use
`--check` when you need the gate's verdict. `--path` and `--tier` are rejected with `--all`.

## Exit codes (`--check` only)

| Code | Meaning |
| --- | --- |
| `0` | every blocking criterion passed, was waived or was not applicable |
| `1` | a blocking criterion failed |
| `2` | usage or configuration error: bad arguments, bad catalogue, bad manifest |
| `3` | a criterion could not be evaluated, so the gate cannot be certified |

Exit `3` is the important one: an `unavailable` measurement never becomes a pass and never
becomes a plain failure. A repository with an unreachable API, a missing optional tool or a
timed-out command exits `3` and stays visibly uncertified.

## File discovery and unavailable evidence

If a Git root is identified but tracked-file discovery fails, its tier and
criteria remain unavailable; `--check` returns `3`. Untracked or ignored files
never replace missing Git evidence. A successful empty index stays empty.
Plain-directory fixtures may use the pruned filesystem walk. Invalid catalogue
or waiver configuration still returns `2` before repository evaluation.

For a rule that needs every document, consider two workflows. One
omits the required permissions block and the other cannot be parsed.
The checker returns `3` and names the unparseable workflow regardless
of which name sorts first. A waiver for the missing block cannot cover
the second workflow. After repairing that file, rerun the same check
to see whether the measured failure still applies.

For comparisons across files, check that the manifest and workflow
files are tracked, readable UTF-8 within the size limit. A single
readable workflow can witness a required Python floor, Node pin or
CNAME. Without a witness, an unreadable workflow leaves the result
unknown. Coverage requires all workflows to be readable. For example,
if the project and one workflow require 90.5 percent but another
workflow requires 89 percent, the comparison fails. These are text
checks. They do not establish that a workflow ran.

See the [evaluation contract](../../standards/README.md#the-five-evaluation-kinds)
for YAML outcomes, indexed licenses, inverse criteria and numeric comparisons.

## Determinism

The report schema is `aii-readiness-report/v1`. Output uses sorted keys,
repository-relative paths, no wall-clock timestamps, no run identifiers and no
absolute vault paths. Determinism supports reproducible comparison, not public
publication admission.

`--all` includes private scope identities and per-criterion evidence. Keep raw
fleet reports and operational scope outside public version control. Publish only
the generated public ledger after `check_ledger_boundary.py` admits it against
the same scope. `ORG-CHECKER-DETERMINISTIC` protects determinism, not privacy.

## Report shape

The report names the repository, the resolved tier, the catalogue version and a status per
criterion; each criterion carries its kind, its blocking flag, the evidence it measured and an
optional waiver. Aggregate counts by status appear at the top so a human can scan a fleet run.
Waiver expiry is decided from `--today`, so a pinned date makes an old report reproducible.

## Related commands

- `scripts/build_public_ledger.py` turns a fleet report into the publishable ledger — see
  [`ledger.md`](ledger.md).
- `scripts/check_ledger_boundary.py` proves a ledger names no private repository.

Neither ledger script runs in CI: the reusable `readiness.yml` workflow only calls
`check_readiness.py` with `--check`. The ledger is rebuilt by the owner from a fleet report and the
scope table; see [`ledger.md`](ledger.md) and [`workflows.md`](../guides/workflows.md).
