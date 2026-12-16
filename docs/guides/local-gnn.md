# Review the local GNN result on a pull request

This read-only check is for the [Rabbit](https://github.com/ActiveInferenceInstitute/active_fractal_rabbit/blob/7b5f44d251911c3f916d84a41e430bb38f680306/README.md#required-local-gnn-check)
and [Skillference](https://github.com/ActiveInferenceInstitute/Active_Skillference/blob/3ca5b85056e4c072ffae2fc968123c0e74304156/README.md#required-local-gnn-check)
procedures. It compares the combined log, the governed execution receipt
and a fresh GitHub commit-status response. It has no write operation.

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
output starts with the validator JSON and ends with pytest. For separate
validator and pytest files from a governed Skillference execution, join
copies in that order with a newline. Keep both originals and check all
model-specific findings.

## Compare the log with the committed inputs

Use `--source` for a review against the PR head. The command reads Git
objects at `--head` without fetching, following replacement refs, running
code from the PR or using working-copy files. It compares the full
`--pin` with the committed declaration and records its file digest in
`pin_sha256`. If an object is unavailable, the review exits 2. A
contradiction adds `source` to the mismatches and returns 1. Omitting
`--source` preserves the earlier log-only comparison.

- For Rabbit, check the declared parser repository, tag, revision and
  number of distinct model files against the importer and final summary.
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
report and governed execution independently.

## Compare the collected tests with a pytest report

Where the same run emits JUnit XML, set `junit` to that report. For Rabbit
use the original `gnn-pytest.xml` from the gate output. The documented
Skillference launcher produces a text log. Keep that command intact and
omit this option when its matching XML is unavailable. A separate developer
run can supply its own log and XML for an independent comparison.

```sh
set -- "$@" --junit "$junit"
code=0
uv run --frozen python scripts/review_local_gnn.py "$@" || code=$?
test "$code" = 3
```

The optional check accepts the single-suite pytest format used by these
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

Only a mapped maintainer with the repository's governed launcher can
publish the local context. Follow the repository procedure. Afterward, in
the same shell with the positional arguments above, set `execution` to the
original exit record and capture the status in a fresh local directory.

```sh
status_dir=$(mktemp -d)
gh api "repos/$repo/commits/$head/status" > "$status_dir/status.json"
test "$(gh pr view "$number" --repo "$repo" --json headRefOid --jq .headRefOid)" = "$head"
uv run --frozen python scripts/review_local_gnn.py "$@" \
  --execution "$execution" --status "$status_dir/status.json"
```

| Exit | Meaning |
| --- | --- |
| 0 | The supplied fields agree. Check the execution record with its issuer and inspect the full results. |
| 1 | A log, test report, execution field or published result conflicts with the selected evidence. |
| 2 | The input is unreadable or malformed. Use the original files and check their formats. |
| 3 | A required input or the exact local status is absent. An optional hosted job cannot fill the gap. |

The comparison checks a successful test execution on an unchanged source,
the repository and head, and the recorded process cleanup fields. The
status must match the exact repository, head, local context and published
16-character digest prefix of the exit record. A fork may contain the same
commit as its upstream. Keep the full combined response, including
`repository.full_name`. A missing repository identity makes the input
invalid. A different owner or repository is a mismatch even at the same
commit. The local report retains
the full input hashes. A prefix is only a consistency check. These fields
cannot prove who ran the command, bind the supplied log to the receipt,
or establish that the snapshot is current. Inspect the original intent,
output directory and launcher verification independently. Repeat the
checks after a revision changes. An unavailable launcher leaves
[issue 50](https://github.com/ActiveInferenceInstitute/.github/issues/50)
open. Keep execution metadata, machine paths and local logs private.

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
