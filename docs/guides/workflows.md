# Reusable workflows and the shared action

`.github/workflows/` ships reusable **`on: workflow_call`-only** workflows for adopters. The
repository's only triggered workflow is [`self-ci.yml`](../../.github/workflows/self-ci.yml),
which runs on `pull_request` and on `push` to `main`; it is the repository's own blocking
self-check and adopts the shared `actionlint.yml` and `readiness.yml` gates while running the
standard's tests, Ruff and mypy. A consuming repository adopts a reusable workflow by calling it
from its own workflow, where it declares its own triggers.

Every workflow follows the same shape: top-level `permissions:`, a `concurrency:` group with an
explicit `cancel-in-progress`, `timeout-minutes` on every job that does not call a reusable
workflow (`actionlint` rejects that key on call jobs), and every remote `uses:` pinned to a
40-hex commit SHA with a `# vX.Y.Z` comment. `actionlint` (and `shellcheck` on `run:` scripts)
keeps them honest.

| Workflow | Job(s) | Purpose |
| --- | --- | --- |
| `python-ci.yml` | `Lint & Type Check`, `checks`, `test (<version>)` | Python lint, type check and a test matrix; `test-job-name` sets the base of the matrix job name. |
| `node-ci.yml` | `build`, `build-and-check` | Node build and test with a deterministic install; matrix legs for Node and CPython. |
| `julia-ci.yml` | `tests and notebooks (julia <v>)` | Julia instantiate, `Pkg.test()` and optional notebook execution. |
| `html-ci.yml` | `validate`, `links` | Command-driven static-HTML/content validation, formatting and link checks. |
| `gnn-conformance.yml` | `gnn conformance (pinned)` | Installs a **pinned** Generalized Notation Notation revision and runs a conformance command. |
| `readiness.yml` | `readiness` | Runs this repository's checker against the caller with `--check`. |
| `actionlint.yml` | `actionlint` | Lints the caller's `.github/workflows/` with actionlint. |
| `calendar-release.yml` | `calendar-release` | Validates a proposed calendar release tag with the checker at a reviewed 40-hex revision. |
| `self-ci.yml` | `checks`, `actionlint`, `readiness` | Repository self-CI on `pull_request` and `push` to `main`: tests, Ruff, mypy and both reusable gates. |

### Adoption status

Measured on 2026-12-24: **one adopting repository**. This repository's `self-ci.yml` calls
`actionlint.yml` and `readiness.yml`; no other public repository called a reusable workflow from
this repository on that date. Count adopters by searching public workflow files for
`ActiveInferenceInstitute/.github/.github/workflows/<name>@<40-hex>` and record the date with the
count. The reusable workflows remain `workflow_call`-only; `CORE-CI-ON` is measured on the `org`
tier through `self-ci.yml` rather than excluded.

## Required-context reproduction

A required status-check context must match the **exact check name** that GitHub reports. In
[the naming probe](https://github.com/ActiveInferenceInstitute/.github/actions/runs/42438614140),
GitHub reported reusable workflow checks as `<caller> / <callee>`. For example, it reported
`probe named caller / probe callee job`. Using `gnn conformance (pinned)` in both workflows
produced `gnn conformance (pinned) / gnn conformance (pinned)`.

The probe jobs failed before any steps ran. Its check names establish the naming behavior for
those calls. Keep existing jobs and required contexts until a hosted canary in the adopter shows
the intended names and confirms that passing checks allow a merge and a failing check blocks it.
Patch-only Dependabot auto-merge requires the same canary evidence.

### Verify the source of a required check name

The [required-context auditor](../../scripts/audit_required_contexts.py)
compares the default branch's effective ruleset requirements with job names
derived from the workflow files at one Git commit. A successful query can
return an empty list of effective rules. If a status-check rule is present,
the auditor requires a nonempty list of named checks. One malformed check
makes the requirements for that repository unavailable, even when other
names in the same response look valid.

For each repository with required contexts, the auditor compares the local
tracking ref with the exact remote branch. A successful Git query with no
matching branch is insufficient. After matching, the auditor reads the
workflow listing and contents by commit ID. This keeps a concurrent fetch
from mixing a new job name with the previous source commit.

Inspect `contract.unmeasured_repos` and `findings` before using a report.
An incomplete measurement returns exit 3 unless a definite disagreement
also requires exit 1. Check the branch name and access before fetching a
stale tracking ref under the repository's usual procedures. A matching
name cannot establish workflow activation, a successful run, review
approval or publication by a required external service. For an external
publisher, verify the [source-bound result](local-gnn.md) separately.

## The composite action

`.github/actions/setup-python-uv/action.yml` installs `uv` and a pinned Python, so a workflow
gets a reproducible interpreter without repeating the install dance. Call it with
`uses: ActiveInferenceInstitute/.github/.github/actions/setup-python-uv@<40-hex>`.
The [runtime and profiling guide](runtime-and-profiling.md) lists the shared
defaults and shows how to select a newer interpreter for a qualified workload.

## Adopting a workflow

```yaml
# .github/workflows/ci.yml in the adopter repository
on:
  pull_request:
  push:
    branches: [main]

jobs:
  python:
    name: Python CI           # caller portion of the reported check name
    uses: ActiveInferenceInstitute/.github/.github/workflows/python-ci.yml@<40-hex>
    with:
      python-versions: '["3.12"]'
    permissions:
      contents: read
```

Pin the `uses:` to a 40-hex commit SHA, not a branch or tag: a floating ref silently changes the
gate. `ORG-REUSABLE-WORKFLOWS` runs `actionlint`, which validates workflow syntax and expressions
but does not verify that a version comment matches the pinned SHA; review the comment against
upstream whenever you change a pin.

## Code owners and review rulesets

`CODEOWNERS` records the maintainers of the published standard, the checker and the
org-inherited workflow defaults. GitHub treats `CODEOWNERS` as declarative until a
default-branch ruleset requires code-owner review, so this repository needs an
organization-owner ruleset with **Require review from Code Owners** enabled (or an
equivalent protection rule) to make those approvals blocking. Verify the effective
requirement with:

```bash
gh api repos/ActiveInferenceInstitute/.github/rules/branches/main
gh api repos/ActiveInferenceInstitute/.github/rulesets
```

The first command shows the effective rules and the second lists the configured
rulesets. This is an organization-level setting; the repository cannot enable it from a
tracked file, and the readiness checker measures only that `CODEOWNERS` is present.

## Retained branches

Automatic deletion cleans up merged topic branches. Before removing a branch manually, check
whether it supports a pull request in another repository, including an upstream pull request
from an Institute fork. Keep refs for upstream work and planned reopenings until that work is
complete. Keep default branches, release branches, and configured GitHub Pages source branches.
Deleting a fork branch can close its upstream pull request even when the fork already contains
the commits. [PyMDP branch recovery](https://github.com/ActiveInferenceInstitute/.github/issues/17)
