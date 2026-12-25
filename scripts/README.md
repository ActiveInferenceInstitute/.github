# scripts/ — the readiness tooling

The Python tools behind the standard. They are run through `uv run` so they use the versions
pinned in `uv.lock`; see [`../docs/reference/checker.md`](../docs/reference/checker.md) and
[`../docs/reference/ledger.md`](../docs/reference/ledger.md) for the operator view.

| Script | What it does |
| --- | --- |
| [`check_calendar.py`](check_calendar.py) | Validate a [calendar release](../standards/calendar-versioning.md) against the previous tag and a static Python distribution. |
| [`review_companion.py`](review_companion.py) | [Compare a recorded companion suite](../docs/guides/local-gnn.md#review-a-companion-package) with the same revision’s CI findings. |
| [`review_local_gnn.py`](review_local_gnn.py) | Compare [committed parser inputs](../docs/guides/local-gnn.md#compare-the-log-with-the-committed-inputs), test logs, [JUnit evidence](../docs/guides/local-gnn.md#compare-the-collected-tests-with-a-pytest-report), [native or historical receipts](../docs/guides/local-gnn.md#reconcile-a-published-result) and a captured PR status. |
| [`dependency_inventory.py`](dependency_inventory.py) | Read committed package records and [named Python profiles](../docs/guides/dependency-inventory.md#check-named-python-build-and-runtime-profiles) without installing them. See the [comparison guide](../docs/guides/dependency-inventory.md). |
| [`check_document_links.py`](check_document_links.py) | Checks tracked and staged pages separately. Extend tracked discovery with [nested guides](../docs/guides/testing.md#include-nested-authoring-and-validation-guides) using `--guide-root`. Use `--stage-root` for [rendered page discovery](../docs/guides/testing.md#discover-pages-in-a-rendered-edition) and `--paired-public-guides` to check both scopes together. See the [two checks](../docs/guides/testing.md#links-in-authoring-pages-and-rendered-manuscripts). |
| [`document_receipt.py`](document_receipt.py) | Compares a [native manuscript receipt](../docs/guides/testing.md#check-the-edition-against-its-build-receipt) with the selected Git inputs and staged artifacts when `--render-receipt` is supplied. |
| `check_readiness.py` | Evaluates the criterion catalogue against one repository (`--repo`) or a fleet (`--all`), as a report or a blocking gate. |
| [`compare_readiness.py`](compare_readiness.py) | [Compare two full observations](../docs/reference/ledger.md#compare-two-observations), keeping revision, measurement and policy changes separate. |
| [`reconcile_public_ledger.py`](reconcile_public_ledger.py) | Checks public membership and, with `--check-revisions`, the selected default branches and commits. |
| [`build_archive_guide.py`](build_archive_guide.py) | Build or [check the archived reading routes](../docs/reference/ledger.md#review-archived-reading-routes) against the public inventory and dated observations. |
| `build_public_ledger.py` | Builds `../standards/public-ledger.json` from a fleet report and the scope table, refusing any private repository name. |
| `check_ledger_boundary.py` | The `boundary` command: scans a ledger against the scope table and fails on any private name or URL, quoted or not. |
| [`audit_required_contexts.py`](audit_required_contexts.py) | Compares [required check names](../docs/guides/workflows.md#verify-the-source-of-a-required-check-name) with workflow definitions at a verified default commit. |
| [`check_gate_record.py`](check_gate_record.py) | Reads a pull request's body and every comment page to decide whether a gate record exists for the exact head SHA. |
| [`check_calendar_release.py`](check_calendar_release.py) | Validates a [calendar release](../standards/calendar-versioning.md) against the previous tag and a static Python distribution. |
| [`audit_alert_access.py`](audit_alert_access.py) | Read-only collector for [native alert access receipts](../docs/guides/testing.md#native-alert-access-receipt). |
| [`compare_alert_access.py`](compare_alert_access.py) | Offline comparison of two [alert access observations](../docs/guides/testing.md#compare-visibility-before-interpreting-the-counts). |

## Common invocations

```bash
uv run --frozen python scripts/check_readiness.py --repo OWNER/REPO --path PATH --json
uv run --frozen python scripts/check_ledger_boundary.py \
  --ledger standards/public-ledger.json --scope /path/to/private/scope.tsv
```

Follow the [fleet report and ledger procedure](../docs/reference/ledger.md#building-it)
for an explicit checkout root and private temporary output. Publish the
generated ledger and inventory after checking their [public boundary](../docs/reference/ledger.md#proving-the-boundary).

`check_ledger_boundary.py` imports `build_public_ledger` as a sibling module
(`sys.path[0]` is this directory when either runs), so the two must be moved together.

## Tests

The suite lives in `../tests/`; run it with `uv run pytest -q`. Do not generate or download
fixtures here — every test is offline by design.

`tests/test_audit_required_contexts.py` exercises the required-context auditor.
Hosted required-context naming still depends on the canary and adoption contracts.

For [native scanner coverage](../docs/guides/testing.md#native-alert-access-receipt),
use [the read-only collector](audit_alert_access.py) and
[the offline comparison](compare_alert_access.py). Each observation takes its HTTP
status and presence count from one response. Keep individual receipts private.
