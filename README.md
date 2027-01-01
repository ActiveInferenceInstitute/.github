# ActiveInferenceInstitute/.github

Organization-wide defaults for the [Active Inference Institute](https://github.com/ActiveInferenceInstitute) on GitHub.

- [Documentation](docs/README.md): the readiness standard, the checker, the ledger and the reusable workflows
- [Agent readiness standard](#agent-readiness-standard): what every Institute repository is measured against
- [Community-health defaults](#community-health-defaults): files every repository inherits
- [Development](#development): install, lint, typecheck and test
- [`TODO.md`](TODO.md): known gaps and owner decisions

## Choose a maintenance task

| Task | Evidence to inspect |
| --- | --- |
| Check one repository | [Checker guide](docs/reference/checker.md) and the repository's tier and waivers |
| Compare dependency versions | [Dependency inventory](docs/guides/dependency-inventory.md) and the exact lockfile at each revision |
| Trace a scientific statement | [Publishing walkthrough](docs/guides/scientific-publishing.md) with a source revision, statement ID and assumptions |
| Review public coverage | [Ledger procedure](docs/reference/ledger.md) and the [captured public inventory](standards/public-inventory.json) |
| Look up an archived project | [Public reading routes](docs/reference/archives.md) and the exact source revisions |

The ledger describes a dated measurement. Before interpreting a finding,
compare the measured commit with the revision you are reviewing.

## Documentation

The modular documentation lives in [`docs/`](docs/README.md):

| Document | Covers |
| --- | --- |
| [`docs/reference/standard.md`](docs/reference/standard.md) | the criterion catalogue, the five kinds, tiers and adoption |
| [`docs/reference/checker.md`](docs/reference/checker.md) | `check_readiness.py`: CLI, report schema, exit codes, determinism |
| [`docs/reference/ledger.md`](docs/reference/ledger.md) | the public-only ledger, its builder and the boundary command |
| [`docs/guides/workflows.md`](docs/guides/workflows.md) | the reusable `workflow_call` workflows and the composite action |
| [`docs/guides/gnn-domain-ci.md`](docs/guides/gnn-domain-ci.md) | the `gnn-domain-*` CI template, its inputs and the SHA-pinned caller |
| [`docs/guides/testing.md`](docs/guides/testing.md) | the offline suite, lint and typecheck |

The criterion contract itself stays beside its data: [`standards/README.md`](standards/README.md).

## Community-health defaults

- [`profile/README.md`](profile/README.md): the public organization profile shown at github.com/ActiveInferenceInstitute
- [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), [`SECURITY.md`](SECURITY.md), [`SUPPORT.md`](SUPPORT.md): default community health files
- [`PULL_REQUEST_TEMPLATE.md`](PULL_REQUEST_TEMPLATE.md) and [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE): default pull request and issue templates

These defaults apply to any repository in the organization that does not have its own version of a file. To override one for a single repository, add a file with the same name to that repository.

## Agent readiness standard

This repository publishes the organization-wide readiness standard every
ActiveInferenceInstitute repository is measured against: the criterion catalogue,
a deterministic checker, and the published ledger. Criteria are data
([`standards/tiers.yaml`](standards/tiers.yaml)); the human contract — the five
kinds, the five statuses, exit codes, tiers and the ratchet — is in
[`standards/README.md`](standards/README.md), and the public-only ledger is
[`standards/public-ledger.json`](standards/public-ledger.json).

```bash
# Report for one repository (deterministic JSON).
uv run python scripts/check_readiness.py --repo OWNER/REPO --path PATH_TO_REPO --json

# Blocking gate for one repository.
uv run python scripts/check_readiness.py --repo OWNER/REPO --path PATH_TO_REPO --check

# Fleet report from the configured scope (never enumerate the organization).
uv run python scripts/check_readiness.py --all --scope /path/to/scope.tsv --json

# Publish the public-only ledger, then prove its boundary.
uv run python scripts/build_public_ledger.py \
  --report /tmp/fleet.json --scope /path/to/scope.tsv --out standards/public-ledger.json
uv run python scripts/check_ledger_boundary.py \
  --ledger standards/public-ledger.json --scope /path/to/scope.tsv
```

## Development

Python 3.15, driven by `uv`, and Git 2.48 or newer; `uv.lock` pins the Python toolchain. See
[docs/guides/testing.md](docs/guides/testing.md) for the full gate list.

```bash
uv sync --frozen                 # install the locked toolchain
uv run pytest -q                 # offline suite
uv run ruff check .              # lint
uv run mypy scripts              # typecheck
actionlint                       # lint the reusable workflows
```

The suite is fully offline, including the `github-api` kind (exercised through an injected
client). The fleet report and the ledger need the owner's scope table and are not runnable from
a bare checkout; the readiness gate needs `--github` with an authenticated token because the
`CORE-INHERIT-*` criteria are API reads.

## License

This repository is released under the [MIT License](LICENSE). The community-health files it provides (Code of Conduct, Contributing, Security, Support) apply by default to every Active Inference Institute repository that does not define its own.

## InstituteOS sidecar

This repository carries a committed [`.aii/`](.aii/README.md) sidecar with curated
InstituteOS metadata (`aii-sidecar/v1`): category, maturity, ecosystem relations,
key artifacts, provenance, and portable tasks. It is read by the
Institute's internal InstituteOS tooling (a private repository) and does not affect the project's build or runtime.

## Active Inference Skills

See the [repository skill bundle](skills/README.md) for portable procedures, their source revisions, and installation instructions.
