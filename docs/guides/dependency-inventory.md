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
| 0 | At least one recognized file was present and every recognized file supplied records directly or through validated requirement includes. | Review source categories, build inputs, target platforms and actual installed artifacts. |
| 2 | Invalid command line. | Correct the invocation. |
| 3, incomplete | No recognized file, or an empty, non-regular, unsupported or undecodable input. | Review the affected paths and obtain native manifests or build evidence. |
| 3, unavailable | The exact commit or one of its objects could not be read. | In a partial clone materialize the required objects using the owning repository's normal Git procedure and rerun. |

## Read individual records

The report binds each input to the commit, relative path, Git blob and SHA-256 of its bytes.
Each record includes a digest of its canonical JSON representation. Repeated names stay
separate. Compare the source, revision, version including any local suffix, and package
record digest. A changed digest can reflect a dependency edge or hash even if the version
is unchanged. The record hash covers the package entry as a whole.

| Committed input | Recorded detail | Limit |
| --- | --- | --- |
| [uv.lock](https://docs.astral.sh/uv/concepts/projects/layout/) | Version 1 package records, source kind and complete Git revision where applicable | A universal lock can describe mutually exclusive profiles. Editable and virtual roots need separate review. |
| [package-lock.json](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/) | Version 2 or 3 packages, with an installation path digest to distinguish duplicate placements | A workspace entry can represent local code. Review other registries and links. |
| [Julia Manifest.toml](https://pkgdocs.julialang.org/v1/toml-files/) | Julia dependency tables, UUID, version and Git tree where present | Path and unresolved records lack an independent registry binding. Native artifacts require a platform check. |
| [Cargo.lock](https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html) | Crate source, version and complete Git revision where present | Features and build targets still select the installed graph. |
| lake-manifest.json | Git revision or local path classification | A revision does not establish successful compilation. |
| bun.lock | Text version 2, config version 1, JSON with optional trailing commas. Each package uses a four-field registry tuple with an exact version, empty location, metadata object and SHA-512 integrity string. | The record and location are hashed separately. A digest in the lock cannot attest to downloaded bytes. Other tuples invalidate the file. |
| [Python requirements and constraints](#check-named-python-build-and-runtime-profiles) | Numeric equality pins, optional local suffixes and SHA-256 lists. Requirements also support the exact Git references and sibling files below. | A range, marker, other URL or unresolved include withholds all records in that file. |

Binary bun.lockb, Yarn, Poetry, pnpm, PDM, Bundler, Go sum and Composer lock inputs are flagged without
interpreting their package graphs. The exact filename list lives in the script. The scan
does not enter submodules or follow symlinks. Locate containers, other declarative input
names, build systems and vendored sources separately. Parsing checks the fields used in
this report. Native package managers remain responsible for validating their formats.

### Check named Python build and runtime profiles

The build interpreter and the installed scientific backend can use different
dependencies. Review each profile separately. The scanner recognizes these case-sensitive names
at any depth in the commit, including examples and archived profiles.

| Source | Examples | Meaning |
| --- | --- | --- |
| `requirement` | `requirements.txt`, `requirements-ci.txt`, `build-requirements.txt`, `requirements/docs.txt` | A profile may request packages for installation. |
| `constraint` | `constraints.txt`, `constraints-dev.txt`, `build-constraints.txt`, `constraints/ci.txt` | A pin limits the version of a package if another input requests it. |

Named profiles allow a period, hyphen or underscore between the keyword and
an ASCII identifier made of letters, digits and those separators. A matching
filename takes precedence over its immediate parent directory. A filename
matching both patterns is classified as a constraint. Other `.txt` files
immediately inside `requirements/` or `constraints/` inherit that directory's kind.

For example, when CI pairs `-r requirements-dev.txt` with `-c constraints-dev.txt`,
inspect both files at the same commit. A constraint of `sample==2` produces
a separate record even if the requirement says `sample>=1`. The requirement
still reports an unsupported line and the command exits 3. Identical pins
in the two kinds have distinct record digests. File names are a convention.
Check the installer invocation to establish actual use, then inspect its
resolved environment. The scanner cannot determine which profiles ship.

A numeric entry has one equality pin such as `sample==1.0+cpu`.
If an entry has a hash, every entry in the connected install profile must carry one or more
`--hash=sha256:` values with 64 lowercase hexadecimal digits each. Hashes can
share the pin line or follow a space and a line continuation backslash.
The ordered digests appear in `artifact_sha256` and contribute to
`record_sha256`. Compare the selected artifact bytes against a listed digest
and retain the install record for the intended platform. Parsing this list
alone cannot establish which distribution the installer selected.

### Trace a requirement through the committed tree

The [ontology GNN profile](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology/blob/4891a2110c355c7581cf171f9724423d4bf561fc/requirements-gnn.txt)
includes the adjacent CI profile. The scanner accepts `-r requirements-ci.txt`
or `--requirement requirements-ci.txt` when the target is a recognized regular
requirement file in the same Git directory. Each `includes` entry records the
line, repository-relative file and blob. Follow those edges to read the included
records. Each file owns its direct rows, so an include-only file can have
`status: parsed` with an empty `records` array. Shared children stay separate.

A missing, empty or unsupported child, a cycle or a mixture of hashed and
unhashed requirements withholds the affected profile and its dependents.
Unrelated profiles keep their results. The checker never opens an include
from the working directory, follows a symlink or downloads a file. Constraints,
parent traversals, subdirectory paths and remote includes remain unsupported
as include targets.

The [categorical model source profile](https://github.com/ActiveInferenceInstitute/gnn-categorical/blob/5c6cf02d05d0c9b1297bf1a340f1be8a2ed51f0b/requirements-source-pins.txt)
uses named Git requirements. The accepted form is `name @ git+https://github.com/owner/repo.git@COMMIT`,
with a full nonzero 40-character lowercase hexadecimal commit. The record
preserves the name, `source` of `git` and revision. The version is null.
The locator contributes to the record digest and stays out of the output.
The scanner rejects credentials, queries, fragments, mutable references and
markers. It makes no network requests and cannot establish whether the
revision exists or which distribution it builds.

### Locate incomplete inputs

For an unsupported expression in a Python profile, `unsupported_lines`
lists its one-based starting line number, counting comments and blank lines. Read the lines in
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

### Compare uv distribution files

For each package in `uv.lock`, compare `sdist_sha256` for the source archive and
`wheel_sha256` for the ordered list of wheels. Match the package name, source and
version first. Two locks can list different wheels for the same release when they
target different Python versions. Check each changed digest against the files for
the intended interpreter and platform before accepting a dependency update.

A missing field means the package declared no such entry. An empty list means the
lock explicitly listed zero wheels. When an artifact entry lacks a lowercase
SHA-256 digest or uses an unsupported format, the command withholds that file's
records and exits with code 3. Download URLs stay out of the report. The values
come from the lock and cannot confirm which file a user downloaded or installed.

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
