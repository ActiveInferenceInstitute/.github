# Documentation — ActiveInferenceInstitute/.github

This repository publishes the organization-wide **agent readiness standard** that every
ActiveInferenceInstitute repository is measured against, the deterministic checker that
evaluates it, and the reusable GitHub Actions workflows adopters call. This `docs/` tree is
the entry point for people who want to understand, run or extend that standard.

| Document | What it covers |
| --- | --- |
| [Local GNN review](guides/local-gnn.md) | Distinguish a passing test from a matching execution and published commit status. |
| [Scientific publishing](guides/scientific-publishing.md) | Check a candidate environment, follow a formalism across papers and verify a rendered figure. |
| [Dependency inventory](guides/dependency-inventory.md) | Compare Git-pinned dependency records across releases and development branches. |
| [`standard.md`](reference/standard.md) | What the standard is, the five evaluation kinds, tiers and exclusions, and how a repository adopts it. |
| [`checker.md`](reference/checker.md) | The `check_readiness.py` checker: CLI, report schema, exit codes and determinism. |
| [`ledger.md`](reference/ledger.md) | The public-only ledger: build, boundary rules and the machine-checked public/private split. |
| [Archived repositories](reference/archives.md) | Open a public reader guide at a frozen revision and locate the source behind a historical reference. |
| [`workflows.md`](guides/workflows.md) | The reusable `workflow_call` workflows and the shared composite action. |
| [gnn-domain CI](guides/gnn-domain-ci.md) | The `gnn-domain-ci.yml` reusable workflow for the `gnn-domain-*` family: lanes, inputs, the SHA-pinned caller template and the adoption plan. |
| [`testing.md`](guides/testing.md) | Offline tests, lint, type checking, [nested validation guides](guides/testing.md#include-nested-authoring-and-validation-guides), [paired guide checks](guides/testing.md#include-generated-guides-alongside-an-edition), [rendered page discovery](guides/testing.md#discover-pages-in-a-rendered-edition) and [receipt verification](guides/testing.md#check-the-edition-against-its-build-receipt). |

The human contract for the standard itself lives next to the data it describes:
[`../standards/README.md`](../standards/README.md). The criterion catalogue is
[`../standards/tiers.yaml`](../standards/tiers.yaml), and the published ledger is
[`../standards/public-ledger.json`](../standards/public-ledger.json).

## Repository-level documents

- [`../README.md`](../README.md) — overview, the org profile pointer and the standard's commands.
- [`../AGENTS.md`](../AGENTS.md) — layout, toolchain and conventions for agents working here.
- [`../CONTRIBUTING.md`](../CONTRIBUTING.md), [`../SECURITY.md`](../SECURITY.md),
  [`../SUPPORT.md`](../SUPPORT.md), [`../CODE_OF_CONDUCT.md`](../CODE_OF_CONDUCT.md) — inherited
  community-health defaults for the whole organization.
- [`../profile/README.md`](../profile/README.md) — the public organization profile.
- [`../TODO.md`](../TODO.md) — known gaps and owner decisions.

## Working copy layout

```
standards/   criterion catalogue (tiers.yaml), the human contract and the public ledger
scripts/     the checker, the ledger builder and the boundary command
tests/       offline unit tests for the checker, the ledger builder and the boundary
.github/     reusable workflow_call workflows, issue/PR templates and the composite action
profile/     the public organization profile README
```

## Quick start

```bash
uv sync --frozen
uv run pytest -q                                   # offline suite
uv run python scripts/check_readiness.py \
  --repo OWNER/REPO --path PATH_TO_REPO --json     # deterministic report
```

The blocking gate and fleet report need extra inputs; see [`checker.md`](reference/checker.md).
Raw fleet reports and operational scope may contain private identities and stay
private. Publish only the generated ledger after builder and boundary admission.

## Manuscript

- [Manuscript source and rendering](manuscript/README.md)

## When does a readiness check need another run?

Find a repository rule in the [readiness model](manuscript/01_model.md), then follow
its inputs through the [replay procedure](manuscript/02_replay.md). If a required
observation was unavailable, preserve that state before comparing reports. A negative
observation and an unavailable one call for different follow-up.
