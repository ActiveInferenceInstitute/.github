# Review the local GNN result on a pull request

Each project runs its own gate on a clean Git checkout. Its authorized
maintainer reviews the full results and publishes the local commit status.
The [read-only comparison](../../scripts/review_local_gnn.py) checks the
evidence before and after publication. It cannot publish or authorize a result.

| Project | Run and retain | Negative control |
| --- | --- | --- |
| [Rabbit](https://github.com/ActiveInferenceInstitute/active_fractal_rabbit/blob/63b4db1dc7d046489334ad129d0f22c8fe253d78/README.md#required-local-gnn-check) | Set `GNN_EXPECTED_HEAD` and a fresh `GNN_SCRATCH`. Retain the GNN arm of `./run.sh all`, `gnn-pytest.xml` and `gnn-result.json`. | Point `GNN_CHECKOUT` at a clean older revision. The gate must reject it before writing a passing receipt. |
| [Skillference](https://github.com/ActiveInferenceInstitute/Active_Skillference/blob/d40d4d9987549af5f81c84aa57d6e30efe4b4dff/README.md#required-local-gnn-check) | Run the frozen `./gates.sh gnn` with explicit `GNN_ROOT` and `GNN_PYTHON`. Keep the strict validator JSON, focused test log, JUnit report and gate record. | Use a separate checkout **without** the pinned object. A different HEAD alone can still supply the correct archive. |

Read the instructions committed at the tested revision. An older proposal
may predate either procedure. Verify the tag's peeled commit against the
full pin, compare source and parser identities before and after the run,
and keep the control outputs separate. Rerun after a source or dependency
change. A focused pass leaves the remaining project gates and reviews open.

## Identify the tested revision

Read the live PR head. Inspect the parser selection in that Git tree
independently of the log. Start with a clean checkout of the submitted
commit and the corresponding repository's prepared interpreter. Run the
following from the standards checkout with `repo`, `number`, `checkout`
and `log` set. Keep the files outside public repositories.

```sh
set -eu
head=$(gh pr view "$number" --repo "$repo" --json headRefOid --jq .headRefOid)
test "$(git -C "$checkout" rev-parse HEAD)" = "$head"
test -z "$(git -C "$checkout" status --porcelain --untracked-files=all)"
case "$repo" in
  ActiveInferenceInstitute/active_fractal_rabbit)
    pin=$(git -C "$checkout" show "$head:.github/gnn-pin.json" | jq -er .revision) ;;
  ActiveInferenceInstitute/Active_Skillference)
    pin=$(git -C "$checkout" show "$head:gnn/upstream.json" | jq -er .commit) ;;
  *) exit 2 ;;
esac
set -- --repository "$repo" --head "$head" --pin "$pin" --source "$checkout" --log "$log"
code=0
uv run --frozen python scripts/review_local_gnn.py "$@" || code=$?
test "$code" = 3
```

The script deliberately returns 3 for a matching standalone run.
Keep the combined, uncolored output of a single successful GNN arm. Rabbit
reports a 12-character prefix in its final line. The script compares that
prefix and the test counts. Independently check the full checkout revision
and the nonempty JUnit XML. Skillference reads an archive at the pin, so a
newer checkout containing that exact Git object can also work. Its combined
output starts with the validator JSON and ends with pytest. Retain the
original combined output. Reformatting it changes its digest.

## Compare the log with the committed inputs

Use `--source` for a review against the PR head. The command reads Git
objects at `--head` without fetching, following replacement refs, running
code from the PR or using working-copy files. It compares the full
`--pin` with the committed declaration and records its file digest in
`pin_sha256`. If an object is unavailable, the review exits 2. A
contradiction adds `source` to the mismatches and returns 1. Omitting
`--source` preserves the earlier log-only comparison.

- For Rabbit, compare the declared model paths with regular `.gnn.md` files
  under `models/` in the commit. Check the parser repository, tag, revision
  and number of distinct models against the importer and final summary.
  The importer must report a successful pointer and verdict. The output
  includes `spec_count`. A count cannot identify which models were parsed.
- For Skillference, the model path and `spec_sha256` must match the exact
  committed specification. The validator must report the pinned tag and
  the discrete agent's two states, two observations and two actions, with
  distinct, nonempty check descriptions. Review those checks and the
  numerical results separately. The comparison never recomputes the
  agent's expected free energy.

These comparisons detect mismatched inputs but cannot authenticate a log
or authorize a status. Inspect the original source binding, zero-skip
report and execution independently.

## Compare the collected tests with a pytest report

Set `junit` to the XML from the same run. For Rabbit use the original
`gnn-pytest.xml` from the gate output. For Skillference request a fresh
JUnit report from the focused pytest invocation. Never pair a log with
another run's XML, even when their counts match.

```sh
set -- "$@" --junit "$junit"
code=0
uv run --frozen python scripts/review_local_gnn.py "$@" || code=$?
test "$code" = 3
```

The XML check accepts the single-suite pytest format used by these
projects. It requires the same positive count in the log, suite counters
and direct test cases. The cases must be distinct, carry the expected
module name and have no child elements. A skipped or failed case
contradicts a zero-skip summary even if the counters are zero. A different
suite shape or custom XML fields may need independent review.

The report includes `junit_sha256` when XML was supplied. Test names,
hostnames and machine paths stay out of the comparison. Inspect the original
test identities and custody independently. Matching counts alone cannot
bind the report to a particular execution or prove that the selection covers
every required behavior.

## Reconcile a published result

With the positional arguments above, including `--source` and `--junit`,
set `receipt` to the original project record. Check it before publication.
Exit 3 with only `status` missing means the local fields agree.

```sh
set -- "$@" --native-receipt "$receipt"
code=0
uv run --frozen python scripts/review_local_gnn.py "$@" || code=$?
test "$code" = 3
```

After the project's authorized maintainer publishes, capture a fresh
combined status in the same shell. Compare it with the live PR head.

```sh
status_dir=$(mktemp -d)
gh api "repos/$repo/commits/$head/status" > "$status_dir/status.json"
test "$(gh pr view "$number" --repo "$repo" --json headRefOid --jq .headRefOid)" = "$head"
uv run --frozen python scripts/review_local_gnn.py "$@" --status "$status_dir/status.json"
```

| Exit | Meaning |
| --- | --- |
| 0 | The supplied fields agree. Check the execution record with its issuer and inspect the full results. |
| 1 | A log, test report, execution field or published result conflicts with the selected evidence. |
| 2 | The input is unreadable or malformed. Use the original files and check their formats. |
| 3 | A required input or the exact local status is absent. An optional hosted job cannot fill the gap. |

The native comparison supports these two records.

- Rabbit's `gnn-result.json` binds the source and parser revisions,
  committed pin digest, XML digest, specification count, test count and
  zero skips. Match the first 16 characters of the record's SHA-256 in the
  published description. Independently inspect the importer log because
  the receipt does not hash it.
- For a Skillference `skillference-local-gate-receipt/v1` record, compare
  the head and tree, unchanged source and parser flags, six validator checks,
  focused command, log and XML digests, test totals and rejected stale
  control. The supported status description includes the test count, zero
  skips and the full receipt digest. Inspect the actual control and the
  remaining gate outputs separately. Other formats need manual review.

For historical governed runs use `--execution` with the original `exit.json`
in place of `--native-receipt`. That comparison checks the execution
binding, successful exit, process cleanup fields and historical digest
prefix. It cannot bind an independent log to the exit record.

Keep the full combined response, including `repository.full_name`. A fork
can contain the same commit. Check the exact repository, revision,
`gnn conformance (local)` context and issuer. Matching bytes cannot
authenticate an operator or establish freshness. Report only public
revisions and statuses in [issue 50](https://github.com/ActiveInferenceInstitute/.github/issues/50).
Keep execution metadata, machine paths and logs private.

## Review a companion package

The seven companion projects have local command contracts. Preserve their
original CI findings independently. A reviewer can use a single suite log,
an execution record and the readiness JSON for the same revision. No
credential, workflow event or checkout is needed by this reader.

| Package | Command recorded for the suite | Supported runtime for this comparison |
| --- | --- | --- |
| gnn-models | `./run.sh check` | Python 3.14 or 3.15 |
| gnn-execute | `./run.sh` | Linux with Python 3.14 or 3.15 |
| gnn-router | `./run.sh` | Linux with Python 3.14 or 3.15 |
| gnn-orchestrate | `./run.sh` | Linux with Python 3.14 or 3.15 |
| gnn-viz | `./run.sh` | Linux with Python 3.14 or 3.15 |
| gnn-connector | `./run.sh all` | Python 3.12 through 3.14 |
| gnn-categorical | `bash scripts/gate.sh` | Python 3.14 |

Supply a JSON receipt with the public `repository` in owner/name form, full
`revision`, `command` from the table, three-part `python` version, `platform`
(`linux` or `darwin`), integer `exit`, boolean `complete` and lowercase
`log_sha256` computed over the exact bytes of the unedited suite transcript.
Use one run per interpreter. Obtain the expected revision independently.

```sh
uv run --frozen python scripts/review_companion.py --revision "$EXPECTED_COMMIT" \
  readiness.json receipt.json suite.log
```

The command prints the local counts, skips and CI criterion statuses, with
hosted execution explicitly unobserved. It rejects nonzero exits, partial runs,
stale digests or revisions, unrelated commands, missing summaries, all-skipped
suites and counts below the reviewed minimum. Exit 2 means no usable report.

This comparison trusts the operator's statement of command, environment and
completion. Verify those against the original runner before using the report.
A digest alone cannot authenticate execution. Read each project's guide for
additional native probes, figures, live Lean checks or integration evidence.
This tool never publishes a status, grants a waiver or promotes an observation
to scientific verification.
