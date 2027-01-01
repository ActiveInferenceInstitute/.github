# gnn-domain CI (reusable workflow)

[`gnn-domain-ci.yml`](../../.github/workflows/gnn-domain-ci.yml) is the shared
`workflow_call` CI template for the `gnn-domain-*` family. It is written to replace the
byte-identical in-repo `ci.yml` carried by the 14 template repositories and to give the four
variant repositories (`music`, `replication-design`, `proof-repair`, `life-phenotype`) one
parameterized shape. This repository ships the workflow and the caller template only; moving a
caller repository is a separate change in that repository.

The workflow is `on: workflow_call` only. A caller pins it to a full 40-hex commit SHA and
declares its own triggers, path filters, permissions and concurrency, because a reusable workflow
cannot declare those for the caller. The template below carries the patterns the issue asks
callers to standardize: `paths-ignore` for `**.md` and `docs/**`, `workflow_dispatch`, a weekly
`schedule`, the existing concurrency group and `permissions: contents: read`.

## Why the macOS reference lane stays authoritative

`sh run.sh evidence` checks committed evidence and source hashes against the recorded manifest,
and the committed evidence replays byte-for-byte on macOS. Linux recomputation has shown
last-digit differences in the sibling repositories (`music`, `replication-design`, `proof-repair`,
and the `sport` #4 fix), so the `reference` and `reference-push` jobs run on the `runner-label`
the caller passes (default `macos-latest`). Do not move byte-exact evidence replay to
`ubuntu-latest` without first proving identical bytes there.

The `ubuntu-latest` lane is an explicitly advisory Linux signal: `continue-on-error: true`, so a
last-digit difference never blocks a merge. Never make an advisory or `continue-on-error` job a
required check.

## Lanes

| Job id | Callee job name | When it runs | Purpose |
| --- | --- | --- | --- |
| `reference` | `reference (offline replay)` | Any non-`push` event: `pull_request`, `schedule`, `workflow_dispatch` | Full `python-versions` matrix on `runner-label`, `fail-fast: true`, bounded by `max-parallel` |
| `reference-push` | `reference push (offline replay)` | `push` | Single `single-python-version` leg on `runner-label`; one post-merge lane instead of the full matrix |
| `ubuntu-advisory` | `ubuntu advisory (non-blocking)` | Every caller run when `advisory-ubuntu` is true | Fast `ubuntu-latest` Linux signal, `continue-on-error: true` |
| `julia-replay` | `julia replay (optional native lane)` | Every caller run when `enable-julia` is true | Optional advisory Julia suite, `continue-on-error: true` |

Every job declares `timeout-minutes: 15`, checks out with `persist-credentials: false`, and
installs `astral-sh/setup-uv` v10.4.2 with `enable-cache: true` keyed on `**/uv.lock` (uv
`0.13.12` by default) unless the caller turns the cache off. Each job resolves the pinned
interpreter once and passes it to the command steps as `PYTHON`, so `sh run.sh evidence`,
`sh run.sh check`, and any `extra-setup-command` use the matrix or single Python version rather
than the runner's default `python3`.

The workflow declares top-level `permissions: contents: read` and a top-level concurrency group
prefixed `gnn-domain-ci-`. The prefix keeps the callee group distinct from the caller's existing
`${{ github.workflow }}-${{ github.ref }}` group, so both may use `cancel-in-progress: true`
without the callee cancelling the run that invoked it.

## Caller template (pin by SHA)

Create `.github/workflows/ci.yml` in the calling repository. Replace `<40-hex>` with the
reviewed full commit SHA of `ActiveInferenceInstitute/.github`; never pin to a branch or tag. A
floating ref silently changes the gate. Resolve the current commit with:

```sh
git ls-remote https://github.com/ActiveInferenceInstitute/.github.git refs/heads/main
```

```yaml
name: CI

permissions:
  contents: read

on:
  push:
    branches: [main]
    paths-ignore: ['**.md', 'docs/**']
  pull_request:
    paths-ignore: ['**.md', 'docs/**']
  schedule:
    # Weekly drift run; exercises both Python legs without a pull request.
    - cron: "17 6 * * 1"
  workflow_dispatch:

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  ci:
    name: gnn-domain CI
    uses: ActiveInferenceInstitute/.github/.github/workflows/gnn-domain-ci.yml@<40-hex>
    permissions:
      contents: read
```

The defaults match the 14 template repositories (`macos-latest`, Python `3.14` and `3.15`, uv
`0.13.12`, `sh run.sh evidence`, `sh run.sh check`), so this call is the whole migration for
them. It adds the uv cache, `paths-ignore`, the weekly schedule, `workflow_dispatch`, the
advisory Ubuntu lane and `timeout-minutes: 15`, and replaces the two-leg push run with one
`3.15` leg.

## Variant examples

These override only the inputs that differ from the template defaults; keep the same triggers,
concurrency and SHA-pinned `uses:` from the caller template.

### Lean repository (`proof-repair`)

```yaml
    with:
      enable-lean: true
      max-parallel: 1
      extra-setup-command: uv lock --check
      evidence-command: ""
      check-command: |
        sh run.sh check
        "$PYTHON" scripts/number_equations.py --check
```

`enable-lean` caches `~/.elan` keyed on `lean-toolchain`, installs elan when it is absent, runs
`elan toolchain install "$(cat lean-toolchain)"`, and adds `$HOME/.elan/bin` to the runner
`PATH` before the extra setup and check commands. `max-parallel: 1` lets the first matrix leg
populate the elan cache before the second restores it.

### macOS 26 with the registered public ledger (`music`, `replication-design`)

```yaml
    with:
      runner-label: macos-26
      extra-setup-command: uv lock --check
      evidence-command: ""
      check-command: |
        sh run.sh check
        sh run.sh round verify --all
```

`runner-label` is the only place the macOS image is chosen; keep `macos-26` where the committed
evidence bytes were recorded there.

### Julia repository (`life-phenotype`)

```yaml
    with:
      runner-label: ubuntu-latest
      advisory-ubuntu: false
      evidence-command: ""
      enable-julia: true
      julia-version: "1.13"
      julia-command: sh run.sh check
```

`life-phenotype`'s standard-library check already runs on `ubuntu-latest`, so it passes that as
`runner-label` and turns off the duplicate advisory lane. The optional Julia lane installs Julia
`1.13`, caches `~/.julia` keyed on the runner OS/arch, the Julia version and the Project/Manifest
hashes, and runs `julia-command` with `PYTHON` exported; it is advisory. Unlike
`life-phenotype`'s separate path-filtered `julia-replay.yml`, this lane follows the caller
workflow's triggers; a repository that wants Julia only on Julia-related paths should keep a
separate path-filtered caller or workflow.

## Inputs

| Input | Type | Default | Meaning |
| --- | --- | --- | --- |
| `runner-label` | string | `macos-latest` | Runner label for the authoritative `reference` and `reference-push` lanes |
| `python-versions` | string (JSON array) | `["3.14", "3.15"]` | CPython matrix for `reference` on non-`push` events |
| `single-python-version` | string | `3.15` | Single CPython version for `reference-push`, `ubuntu-advisory` and `julia-replay`; set it to one of `python-versions` |
| `uv-version` | string | `0.13.12` | uv release installed by `astral-sh/setup-uv`; pin it |
| `enable-cache` | boolean | `true` | Enable the uv cache keyed on `cache-dependency-glob` |
| `cache-dependency-glob` | string | `**/uv.lock` | Glob, relative to `working-directory`, that keys the uv cache |
| `working-directory` | string | `.` | Directory that contains the project and its `run.sh` |
| `max-parallel` | number | `2` | Maximum concurrent matrix legs for `reference`; set `1` to warm the Lean elan cache once |
| `extra-setup-command` | string | empty | Extra shell steps after uv, Python and optional Lean setup and before evidence/check; multi-line allowed, `PYTHON` exported |
| `evidence-command` | string | `sh run.sh evidence` | Evidence manifest command; empty skips the step |
| `check-command` | string | `sh run.sh check` | Offline suite command; empty skips the step |
| `advisory-ubuntu` | boolean | `true` | Run the advisory `ubuntu-latest` lane (`continue-on-error: true`) |
| `enable-lean` | boolean | `false` | Cache and install elan and the `lean-toolchain` toolchain in the Python lanes |
| `enable-julia` | boolean | `false` | Run the advisory `julia-replay` lane (`continue-on-error: true`) |
| `julia-version` | string | `1.13` | Julia version for `julia-replay` |
| `julia-command` | string | `sh run.sh check` | Command for `julia-replay`, with `PYTHON` exported and Julia on `PATH` |

## Path filters and required checks

- `paths-ignore: ['**.md', 'docs/**']` means a docs-only pull request or push runs no workflow and
  reports no check. That matches the 20 `gnn-domain-*` repositories, which had no branch
  protection or required checks on 2026-12-31, and this template adds none.
- If a repository ever enables required checks, a path-filtered workflow leaves those contexts
  pending on docs-only changes. Before making any check required, keep an always-running
  lightweight job in a separate caller workflow without `paths-ignore` (a job in the same
  path-filtered workflow is skipped too), or drop the filter.
- Advisory jobs (`ubuntu advisory (non-blocking)`, `julia replay (optional native lane)`) must
  never be required checks.
- A reusable workflow reports checks as `<caller job name> / <callee job name>`. With the caller
  template above, the old in-repo contexts `reference (offline replay) (3.14)`,
  `reference (offline replay) (3.15)` and `reference push (offline replay)` become
  `gnn-domain CI / reference (offline replay) (3.14)`, `gnn-domain CI / reference (offline replay) (3.15)`
  and `gnn-domain CI / reference push (offline replay)`. Adoption is safe only because those
  repositories have no required contexts; run the hosted canary in
  [the workflow guide](workflows.md#required-context-reproduction) before adopting on any gated
  repository.

## Adoption plan

1. **Pilot** on `gnn-domain-community-energy`: replace its in-repo `ci.yml` with the caller
   template pinned to this workflow's merge commit, then observe one pull-request run, one push
   run and one `workflow_dispatch` run (macOS reference, advisory Ubuntu, cache save/restore).
2. **Migrate the 14 template callers** to the same template: `community-energy`, `consensus`,
   `coupled-city`, `culture`, `fisheries`, `inscriptions`, `irrigation`, `language`,
   `maintenance`, `manufacturing`, `maps`, `migration`, `motor`, `participatory-budgeting`.
3. **Migrate the variants** with the overrides above: `music`, `replication-design`,
   `proof-repair`, `life-phenotype`.
4. Keep the existing `permissions: contents: read` and caller concurrency group in every caller.
   This coordinates with [`.github#16`](https://github.com/ActiveInferenceInstitute/.github/issues/16)
   (the org-wide shared CI template tracker) instead of creating a second template.

## Verification limits

YAML parsing and `actionlint` are checked in this repository's `self-ci.yml`. Hosted behavior
(`macos-26` availability, cache save/restore, schedule firing, Julia setup and the Linux
advisory lane's drift) is exercised only when a caller adopts the workflow. A failing advisory
lane is information, not a gate.
