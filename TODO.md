# TODO — ActiveInferenceInstitute/.github

Owner-facing list of real, verified gaps in the readiness standard and its tooling. Nothing
here is speculative; each item names the file or workflow it concerns. Items already recorded
as *known limitations* in [`standards/README.md`](standards/README.md) are listed under "Owner
decisions" because tightening them is a policy choice, not a bug.

## Documentation gaps

- [x] Document unavailable discovery/YAML, indexed licenses, all-file inverse
      criteria, decimal thresholds and catalogue regex errors. The focused
      checker/ledger/inverse suite passed on Python 3.15.2 (2026-11-13).
      Raw fleet reports remain private; determinism is not publication admission.
- [x] The `.aii/` documents (`README.md`, `AGENTS.md`, `docs/`) were regenerated from
      `.aii/config.yaml` with `aii_platform.aii_sidecar docs --overwrite` on 2026-12-09
      (`validate` OK); rerun it after any `config.yaml` change.

## Known defects / unverified behaviour

- [x] Add repository self-CI (`self-ci.yml`) for `pull_request` and `push` to `main`, running
      tests, Ruff, mypy, actionlint and readiness. It adopts the shared `actionlint.yml` and
      `readiness.yml` gates; the workflow guide records the measured adopter count.
- [ ] **Required-context adoption still needs a hosted canary.** GitHub reported composite
      `<caller> / <callee>` names in the [naming probe](https://github.com/ActiveInferenceInstitute/.github/actions/runs/42438614140),
      whose jobs failed before any steps ran. Verify the exact reported names in an adopter and
      confirm that a failed check blocks a merge before switching its required contexts or enabling
      patch-only Dependabot auto-merge. See the [workflow guide](docs/guides/workflows.md#required-context-reproduction).
- [ ] **Nine required contexts are not reproducible** by `python-ci.yml` (for example
      `Journal_Utilities` `"test"`, `GEN24` `"tests"`, `GEO_INFER` `"probes (...) (ubuntu-latest, 3.15)"`).
      Those repositories keep their own jobs until an adoption template for each shape exists.
      Enumerated in the header comment of [`python-ci.yml`](.github/workflows/python-ci.yml).
- [x] Add the [required-context auditor](scripts/audit_required_contexts.py) and its
      tests. It compares effective default-branch rules with names derived from
      workflow YAML. The hosted naming and adoption prerequisites above remain open.

## Environment prerequisites

- [ ] The blocking gate needs an authenticated `gh` session with read access.
      `--github` reads the three `CORE-INHERIT-*` criteria. An offline `--check`
      exits `3` by design. See the [readiness commands](docs/guides/testing.md#readiness-the-repositorys-own-gate).
- [ ] The fleet report and the ledger need the owner's **scope table** (a `repo<TAB>rel` TSV over
      the vault). It is configuration, not repository content, and is deliberately not committed
      here. `build_public_ledger.py` and `check_ledger_boundary.py` cannot run without it.
- [ ] `uv sync --frozen` requires network on a cold cache; after that the tests, lint and
      typecheck are offline.

## Owner decisions

- [ ] Catalogue version `1.1.0` is current; repository manifests may lag it (the field is
      informational). Decide whether to chase every adopter's `standard_version`.
- [ ] `CORE-CI-ON` measures trigger presence, not that `push` targets the default branch. Making
      it check the branch is a new non-blocking criterion under the ratchet, not a tightening.
- [ ] A reusable-workflow call job cannot declare `timeout-minutes` (`actionlint` rejects it), so
      `CORE-CI-TIMEOUT` reports an unfixable failure for that shape. The bound belongs to the
      called workflow.
- [ ] The `org` tier does not measure that each reusable workflow is `on: workflow_call` only;
      `ORG-REUSABLE-WORKFLOWS` only proves lint-clean. A dedicated criterion would need review.
- [ ] **Code-owner review is not enforced by a ruleset.** `CODEOWNERS` is declarative until an
      organization owner enables a default-branch ruleset requiring code-owner review. The
      repository cannot enable it from a tracked file; the guide documents how to verify
      [`docs/guides/workflows.md`](docs/guides/workflows.md#code-owners-and-review-rulesets).
- [ ] Publish the generated `standards/public-ledger.json` only through
      `scripts/build_public_ledger.py`; never hand-edit it.
