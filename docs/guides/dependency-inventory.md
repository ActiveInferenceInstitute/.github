# Which packages does a commit describe?

A release tag, a development lock and an installed environment answer different questions.
Record all three before recommending a change. The
[inventory command](../../scripts/dependency_inventory.py) reads the committed files in a
local checkout. It never resolves dependencies, runs project code or contacts a registry.
A clean working tree is unnecessary. Uncommitted changes do not enter its report.

## Compare a release with the default branch

Run these commands from the readiness checkout. Use a target whose origin and revisions you
have verified. Store the output outside public version control. File paths, package names,
versions and revisions may identify private projects. The command omits raw source URLs,
dependency expressions and installation paths. This omission does not make a report public.

```bash
set -eu
: "${TARGET:?Set TARGET}" "${RELEASE_TAG:?Set RELEASE_TAG}" "${DEFAULT_BRANCH:?Set DEFAULT_BRANCH}" "${EVIDENCE:?Set EVIDENCE}"
for label in released current; do
    ref="refs/tags/$RELEASE_TAG"
    if [ "$label" = current ]; then ref="refs/remotes/origin/$DEFAULT_BRANCH"; fi
    commit=$(git -C "$TARGET" rev-parse --verify "$ref^{commit}")
    code=0
    uv run --frozen python scripts/dependency_inventory.py \
        --path "$TARGET" --commit "$commit" > "$EVIDENCE/$label.json" || code=$?
    printf '%s %s %s\n' "$label" "$commit" "$code"
    case "$code" in 0|3) ;; *) exit "$code";; esac
done
```

Use a fresh evidence directory. Check both exit codes. A report with code 3 still identifies
successfully parsed inputs when only part of a tree is covered. A tag name alone cannot
establish which build reached users. Retain the release URL and separately check its
downloaded distribution hashes.

| Exit | Meaning | Next check |
| --- | --- | --- |
| 0 | At least one recognized file was present and every recognized file supplied records. | Review source categories, build inputs, target platforms and actual installed artifacts. |
| 2 | Invalid command line. | Correct the invocation. |
| 3, incomplete | No recognized file, or an empty, non-regular, unsupported or undecodable input. | Review the affected paths and obtain native manifests or build evidence. |
| 3, unavailable | The exact commit or one of its objects could not be read. | In a partial clone materialize the required objects using the owning repository's normal Git procedure and rerun. |

## Read individual records

The report binds each input to the commit, relative path, Git blob and SHA-256 of its bytes.
Each record includes a digest of its canonical JSON representation. Repeated names stay
separate. Compare the source, revision, version including any local suffix, and package
record digest. A changed digest can reflect a dependency edge or hash even if the version
is unchanged. A record hash is not a wheel checksum.

| Committed input | Recorded detail | Limit |
| --- | --- | --- |
| [uv.lock](https://docs.astral.sh/uv/concepts/projects/layout/) | Version 1 package records, source kind and complete Git revision where applicable | A universal lock can describe mutually exclusive profiles. Editable and virtual roots need separate review. |
| [package-lock.json](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/) | Version 2 or 3 packages, with an installation path digest to distinguish duplicate placements | A workspace entry can represent local code. Review other registries and links. |
| [Julia Manifest.toml](https://pkgdocs.julialang.org/v1/toml-files/) | Julia dependency tables, UUID, version and Git tree where present | Path and unresolved records lack an independent registry binding. Native artifacts require a platform check. |
| [Cargo.lock](https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html) | Crate source, version and complete Git revision where present | Features and build targets still select the installed graph. |
| lake-manifest.json | Git revision or local path classification | A revision does not establish successful compilation. |
| bun.lock | Text version 2, config version 1, JSON with optional trailing commas. Each package uses a four-field registry tuple with an exact version, empty location, metadata object and SHA-512 integrity string. | The record and location are hashed separately. A digest in the lock cannot attest to downloaded bytes. Other tuples invalidate the file. |
| requirements.txt | Only files composed entirely of simple numeric equality pins with optional local suffixes, comments and blank lines | A range, marker, option, include or unsupported expression makes the whole file incomplete. No partial set is promoted. |

Binary bun.lockb, Yarn, Poetry, pnpm, PDM, Bundler, Go sum and Composer lock inputs are flagged without
interpreting their package graphs. The exact filename list lives in the script. The scan
does not enter submodules or follow symlinks. Locate containers, other declarative input
names, build systems and vendored sources separately. Parsing checks the fields used in
this report. Native package managers remain responsible for validating their formats.

### Locate incomplete inputs

For a decoded `requirements.txt` file with unsupported expressions, `unsupported_lines`
lists their one-based line numbers, counting comments and blank lines. Read the lines in
the same Git blob. The report omits the expressions. A single unsupported line withholds
all rows from that file. Other files retain their own statuses. An empty set of rows on
an incomplete file gives no lower bound above zero on the number of installed packages.

To reproduce the [manuscript example](../manuscript/02_replay.md), use the public
`active_inference_battleship` checkout at the revision recorded there. Inspect the
`bun.lock` records in that report with `jq`.

```bash
jq '[.files[] | select(.file=="bun.lock") | .records[]] |
    [length, (unique_by(.name,.version)|length), (unique_by(.name)|length)]' current.json
```

## Record a remediation

1. Compare the exact release and default inputs. Separate local, Git, registry and unknown
   records. Keep CPU and accelerator builds on distinct rows.
2. Reproduce each supported install from its published artifacts in an isolated environment.
   Retain platform, interpreter, selected extras, build dependencies and native library versions.
3. Match advisories only after checking package identity and the relevant version scheme.
   Record the advisory URL, affected interval, first verified fixed version and audit date.
4. Repeat the check on the proposed commit and the distributed replacement. Include the
   release or qualification URL and an explicit result for each unresolved profile.

For research software, [compare the model and its published outputs](scientific-publishing.md)
in the locked and candidate environments. Check the assumptions, statement references
and figure data that readers rely on.

The [alert access audit](../../scripts/audit_alert_access.py) checks a separate question.
An inaccessible scanner, an empty recognized file and a clean installed profile have
different meanings. Keep those results separate when reviewing [issue #21](https://github.com/ActiveInferenceInstitute/.github/issues/21).
