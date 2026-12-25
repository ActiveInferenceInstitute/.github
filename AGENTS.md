# AGENTS.md — ActiveInferenceInstitute/.github

This repository publishes the organization's agent-readiness standard: the criteria every
ActiveInferenceInstitute repository is measured against, the deterministic checker that evaluates
them, its tests, and the reusable workflows adopters call. It is itself one of the configured
repositories in scope and is measured against its own `org` tier, so the files here must satisfy the
same standard they define.

Two properties hold everywhere in this repository:

- **Criteria are data.** Adding or changing a criterion edits `standards/tiers.yaml`; it never
  requires editing Python. The five evaluation kinds are fixed.
- **`unavailable` is never `pass`.** A criterion that could not be measured says so, and `--check`
  then refuses to certify the repository.

## Review a cross-repository documentation change

- Check the [organization profile](profile/README.md) for the reader's entry
  point and the [documentation index](docs/README.md) for the operator's path.
  Use published, public repository URLs in both.
- Reproduce new command examples in a clean directory. For publication and
  dependency comparisons, follow the [worked example](docs/guides/scientific-publishing.md)
  and record the selected inputs and outputs.
- A guide can explain a readiness criterion. Changes to its definition belong
  in the [tier catalog](standards/tiers.yaml) and the checker tests.
  Regenerate the ledger only through the documented measurement procedure.

## Layout

| Path | Purpose |
|---|---|
| `standards/tiers.yaml` | the tier and criterion catalogue as data |
| `standards/README.md` | the human contract: kinds, statuses, exit codes, tiers, exclusions, waivers |
| `scripts/check_readiness.py` | the checker: CLI, evaluation and deterministic JSON |
| `scripts/check_gate_record.py` | decides whether a pull request carries a gate record for its head (command, full SHA, result as a count) |
| `scripts/build_public_ledger.py` | builds `standards/public-ledger.json` from a fleet report and the scope table |
| `scripts/check_ledger_boundary.py` | the boundary command: proves the published ledger names no private repository |
| `scripts/reconcile_public_ledger.py` | compares the snapshot with the current public inventory without reading the private scope |
| `standards/public-ledger.json` | the published snapshot for the configured scope, with private repositories as counts only |
| `tests/test_check_readiness.py` | checker tests (determinism, exit codes, `unavailable != pass`) |
| `tests/test_public_ledger.py` | ledger and boundary tests (`OWNER/REPO` ids, unquoted names, exit 2 on bad input) |
| `.github/workflows/` | `on: workflow_call`-only reusable workflows plus `self-ci.yml`, the repository's own `pull_request`/`push` gate |
| `.github/actions/setup-python-uv/` | the composite action that installs uv and a pinned Python |
| `.github/dependabot.yml` | watches `uv.lock` (uv) and the pinned workflow actions |
| `.aii/readiness.json` | this repository's declared tier, baseline commit and waivers |
| `docs/` | the modular documentation: standard, checker, ledger, workflows, testing |
| `TODO.md` | known gaps, unverified behaviour and owner decisions |

## Toolchain

Python 3.15 driven by `uv`, plus Git 2.48 or newer (several scripts pass `--no-lazy-fetch`,
which older releases reject); `pytest`, `ruff`, `mypy` and `pyyaml` are declared in `pyproject.toml`
and pinned by `uv.lock`. Workflows are linted with `actionlint` 1.7.12 and `shellcheck` 0.11.0,
pinned in `mise.toml`. Run every Python command through `uv run` so it uses the locked versions, and
the workflow linters through `mise exec --`; do not install tools globally.

## Install

```bash
uv sync --frozen
```

## Lint

```bash
uv run ruff check .
uv run ruff format --check .
mise exec -- actionlint
```

`actionlint` validates workflow syntax and expressions under `.github/workflows/`.
Without `actionlint` on `PATH` the readiness gate reports `CORE-ACTIONLINT` and
`ORG-REUSABLE-WORKFLOWS` as `unavailable`; prefix the gate command with `mise exec --`.
Review action commit pins and version comments against upstream when updating
those references.

## Typecheck

```bash
uv run mypy scripts
```

## Test

```bash
uv run pytest -q
```

The suite covers one criterion of each `kind`, byte-identical JSON across two runs, exit codes
`0`/`1`/`2`/`3`, waiver handling, unknown-kind rejection and `unavailable != pass`.

## Readiness

This repository's own blocking gate. `--github` is required here: the three `CORE-INHERIT-*`
criteria are `github-api`, and an offline `--check` exits `3` by design rather than claiming a pass.

```bash
gh auth status --hostname github.com
mise exec -- uv run --frozen python scripts/check_readiness.py \
  --repo ActiveInferenceInstitute/.github --path . --check --github
```

A report (never a gate) for any repository, using its working-copy path:

```bash
uv run python scripts/check_readiness.py --repo OWNER/REPO --path PATH_TO_REPO --json
```

Fleet reports take an operator-provided scope table and checkout root. Use the
[private report procedure](docs/reference/ledger.md#building-it) to run them.
For a determinism check, write two `--json` reports from the same commit and
configuration into the same private directory and compare their bytes with
`cmp -s`. Use the same `--today` date for both waiver evaluations.

## Conventions

- New criteria enter with `blocking: false` and are promoted only after their adoption tranche is
  green. Never add a blocking gate to a red repository.
- A tier exclusion in `standards/tiers.yaml` (`excludes:`) is not a waiver. The `org` tier measures
  `CORE-CI-ON` through `self-ci.yml`, which declares the repository's own `pull_request` and
  `push` triggers; the reusable workflows remain `workflow_call`-only.
- Waivers live in each repository's `.aii/readiness.json`, require a non-empty reason, and only turn
  `fail` into `waived`; they never turn an untested criterion green.
- Workflows: reusable workflows stay `on: workflow_call` only; `self-ci.yml` is the sole triggered
  workflow (`pull_request` and `push` to `main`). Give every workflow top-level `permissions:` and
  `concurrency:` with `cancel-in-progress`; every job declares `timeout-minutes` unless it calls a
  reusable workflow, which actionlint forbids adding, and every remote `uses:` is pinned to a
  40-hex commit SHA with a `# vX.Y.Z` comment.
- Never rename a job that can reproduce an existing required status-check context; that rename
  permanently blocks pull requests in the adopter repository.
- Preserve the community-health defaults (`CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`,
  `PULL_REQUEST_TEMPLATE.md`, `SECURITY.md`, `SUPPORT.md`, `.github/ISSUE_TEMPLATE/`,
  `profile/README.md`): every repository in the organization inherits them.

## Licence

MIT, the licence the sibling code repositories use. `LICENSE` covers this repository's own files;
each repository this standard measures keeps its own licence.
