# Calendar releases across the Institute

A calendar version identifies a reviewed snapshot. The date is the UTC day selected for the release. Use `vYYYY.MM.DD`, with month and day padded to two digits. Later releases that day append `.1`, `.2` and so on. Compare revisions numerically. Never move or reuse an existing tag. A new day starts again without a suffix.

[Calendar baselines](calendar-baselines.json) records the public, active, non-fork default branches observed on 23 December 2026. A baseline identifies the reviewed starting point. Each repository records its actual integration commit, gate and release independently. The inventory includes the core, seven tools and thirty-five research repositories. An entry implies no readiness score, release, deployment or DOI registration. The separate readiness ledger retains its own scope and measurement date.

## Decide what changes

| Artifact | Record | Preserve |
| --- | --- | --- |
| Research manuscript | Commit, PDF digest, source archive, version DOI | Prior registrations, ledgers and producing revisions |
| Python distribution | Numeric package version, regenerated lock, wheel metadata and import identity | File formats and protocol compatibility identifiers |
| Other software | Calendar release label and tested commit | Semantic dependencies and runtime-specific constraints |
| Content, courses and services | Reviewed source snapshot | Existing deployment approval and publishing workflow |

Apply the same rule inside restricted repositories. Keep their inventories and receipts inside their access boundary. Exclude mirrors, forks and retired projects from automatic migrations. A published paper keeps its original release history.

## Before integration

1. Select the default branch, inspect consumers and review tag-triggered workflows. A tag can deploy a service or upload a package. Migrate package identity and checks through a separate pull request for each eligible project. Keep coordinated pins intact until the replacement combination passes.
2. Run baseline checks. Change the version and its consumers together. Python removes zero padding. For example, `v2028.02.29.2` becomes `2028.2.29.2`. Run the ordinary gate on the resulting wheel and a deliberate tag mismatch. For software constrained to three components, retain its package policy and use the calendar label for the repository.
3. Verify the exact integrated revision and required checks. Publish only the approved artifacts. Read back the tag, release files, hashes and any version DOI. Keep the series DOI distinct from the version DOI.

The [local validator](../scripts/check_calendar.py) uses Python 3.11 or newer. From this repository, the following command prints `2028.2.29.10`.

~~~sh
uv run --frozen python scripts/check_calendar.py v2028.02.29.10 --previous v2028.02.29.9
~~~

Add `--project` and the path of a static Python manifest to require a matching distribution. Omit `--previous` for a first calendar release. The validator performs no network calls or writes. It does not inspect a wheel, discover older tags or prove consumer compatibility.

## Check a committed release proposal

The [GNN release index](gnn-releases.md) maps the public software and preprint versions to their repositories. A project's `.github/calendar-release.json` describes the date its maintainers selected for the version or for the next source snapshot. A proposal alone creates no tag, package, DOI or deployment. Keep historical manifests and released files at their original tags.

Run the following from a checkout of the Institute's `.github` repository using Python 3.15 and Git 2.48 or newer. To check another repository, replace the checkout path, name and tag. Pass a full reviewed commit rather than a branch name. For a subsequent release, supply the last published calendar tag with `--previous`.

~~~sh
source_dir="$PWD"
revision="$(git -C "$source_dir" rev-parse HEAD)"
python3.15 -B scripts/check_calendar_release.py v2026.12.16 \
  --root "$source_dir" --repository ActiveInferenceInstitute/.github \
  --commit "$revision"
~~~

The tool reads Git objects. Filesystem edits and untracked files cannot satisfy the check. A successful JSON receipt contains the commit, manifest digest and the blob IDs of the tracked files named as anchors. Compare it to the approved source and repeat on the accepted revision. The caller must separately establish repository ownership, verify the current upstream revision and check existing release tags.

| Manifest field | Requirement |
| --- | --- |
| `schema` | Integer 1. Duplicate or additional fields fail. |
| `repository` | Exact owner and repository spelling from GitHub. |
| `tag` | Padded UTC date with an optional positive revision. |
| `anchors` | One to eight distinct project-relative paths to tracked regular files. Include the exact package manifest for Python and its version source for Hatch. |
| `mode` | `python` checks a static Python project version. `hatch` checks a literal version in the declared file without importing it. `snapshot` preserves an independent interface, deployment, publication or package identity. |
| `rationale` | Explain what the date means in this project and which version boundaries must survive. |

For a new release, review trigger filters and linked deployments before proposing a date. Update the manifest, package metadata and lock together where applicable. Rebuild and compare the installed version, run the repository gates, and validate a mismatched tag as a negative control. No network or code from the candidate is needed for the manifest check. Native tests, published artifact checks and authorization remain separate.

### Reuse the check in a release pipeline

[Calendar release](../.github/workflows/calendar-release.yml) is an optional read-only workflow. Call it from an existing job graph using a reviewed full commit of `ActiveInferenceInstitute/.github` for both the workflow reference and the `revision` input. Pass `tag` and, after the first release, `previous`. Pin both references in the caller's source. Do not accept the checker revision from an untrusted event payload. The workflow compares tag events with the actual ref, reads the calling commit and reports the same file identities as the local command. It creates no releases and grants no package or deployment access.
