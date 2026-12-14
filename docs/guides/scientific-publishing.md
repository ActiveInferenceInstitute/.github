# Reviewing a software change through to the manuscript

A dependency update can change a numerical result, a figure or a printed reference.
Rebuild a small example in each environment before changing a shared default.
These optional tools leave the [readiness standard](../reference/standard.md),
project-specific checks and release decisions with their existing owners.

| Question | Tool | Evidence to inspect |
| --- | --- | --- |
| Which projects pin different versions? | [aii-software](https://github.com/ActiveInferenceInstitute/aii-software) | Declared requirements, sibling locks and exceptions |
| Which assumptions belong to this result? | [aii-config](https://github.com/ActiveInferenceInstitute/aii-config) | Work and statement IDs, pinned sources, ontology terms and proof scope |
| Where does the argument appear in this edition? | [aii-publish](https://github.com/ActiveInferenceInstitute/aii-publish) | Numbered statements, linked references and the section index |
| Can a reader recover the plotted values? | [aii-visualize](https://github.com/ActiveInferenceInstitute/aii-visualize) | Editable SVG, accessible table and input manifest |

## Try the tools on trusted local clones

Start with clean sibling clones using the repository names below. Use Bash, Git, uv,
Python 3.11 or newer and Pandoc. Let uv create a separate environment in each
tool checkout. Review each tool revision before installing. Build only trusted
manuscripts and preambles. Use a fresh private output directory because reports
can contain repository names and paths. The example profile needs the pinned
commits available locally.

```bash
set -eu
out=$(mktemp -d)
printf 'Review directory %s\n' "$out"
for tool in aii-software aii-config aii-publish aii-visualize; do
    git -C "$tool" rev-parse HEAD > "$out/$tool.commit"
    (cd "$tool" && uv sync --frozen)
    export PATH="$PWD/$tool/.venv/bin:$PATH"
done
papers=(fep_formal Generalized_Notation_Notation)
profile=aii-config/examples/energies.json
aii-software scan "${papers[@]}" > "$out/software.json"
aii-config check "$profile" > "$out/profile.json"
aii-config verify "$profile" "${papers[@]}" Active_Inference_Ontology gnn-viz > "$out/sources.json"
aii-config audit "${papers[@]}" > "$out/manuscripts.json"
aii-config index "${papers[@]}" > "$out/statements.json"
```

`check` validates a profile locally. `verify` reads the pinned Git blobs and reports
checkout drift separately. `audit` discovers candidate chapters and metadata at
each current HEAD. Inspect chapter order, supplements, unrecognized layouts and
cover descriptions. `index` uses Pandoc and aii-publish to number the discovered
sources. Neither discovery nor indexing examines a rendered page.

## Compare a baseline and a candidate

1. Follow the [release and default inventory](dependency-inventory.md) to identify
   the original inputs. Record the installed artifacts, interpreter, platform,
   extras and lock digest. Review partial scans and differing pins individually.
2. Use `aii-software scan --catalog "$catalog" "${papers[@]}"` with a reviewed
   [release catalog](https://github.com/ActiveInferenceInstitute/aii-software/blob/main/docs/advancement.md).
   A version observed elsewhere may target a different runtime. Use the project's
   resolver to update a lock. Reserve `propose` for standalone exact root pins.
3. In separate environments, run the same installation, tests and model on both
   revisions. Fix the input data, backend, seeds, units and tolerances before
   comparing outputs. Document every changed dependency and unresolved check.
   Keep the previous release reproducible until the candidate passes review.

## Follow one equation across works

Identify a statement by work, revision and local label. In the sample profile,
`fep` uses `eq:eq_VFE_functional` and `gnn` uses `eq:vfe`. Both point to
`term-variational-free-energy`. Compare their assumptions before transferring a
claim. Expected and generalized free energy have separate term IDs. Check the
[ontology](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology)
and the [GNN](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation)
mapping explicitly. Leave unresolved mappings visible. Run the native Lean build
to check a theorem and read its hypotheses before citing its scope.

Give new profile extensions a versioned key such as `lab.units/v1`. Document
its meaning, owner and validation examples. The core lists uninterpreted
extensions. Test the extension with its own reader before relying on it.

## Inspect a rendered example and its underlying values

These independent fixtures exercise the publication and figure tools. Run
from the same shell. The PDF step also needs XeLaTeX and AMS fonts.

```bash
paper=aii-publish/examples/finite.md
aii-publish "$paper" --toc --index "$out/edition.json" -o "$out/edition.html"
aii-publish "$paper" --toc --side-mm 10 -o "$out/edition.pdf"
figure=aii-visualize/examples/bound
aii-visualize render "$figure.json" "$figure.csv" --out "$out/figure"
aii-visualize verify "$figure.json" "$figure.csv" --out "$out/figure"
```

Build each work separately in reading order. Use one counter per statement kind.
Insert a display in a copy, rebuild and follow the updated reference. Keep cited
external equation numbers, ontology IDs and Lean theorem names stable. Check
descriptive section subtitles, long equations, captions and footers at print size.
Inspect the cover and graphical abstracts in monochrome. Verify that line patterns,
alternative text and keyboard access to values convey the result without color.
Finally, reproduce the plotted values from the model. Matching figure bytes
establishes a reproducible rendering, while the model comparison tests the science.

## Trace a change in scientific evidence

The [Homeward profile](https://github.com/ActiveInferenceInstitute/aii-config/blob/ddd4deff759261422808647a03f7a43c109ec025/examples/homeward.json)
compares two observation laws. In both calculations the posterior at sea is
18/19. The cue probability falls from 57/128 to 19/128. A publication can
therefore show the correct belief and still misreport the cue probability.

From the [index checkout](https://github.com/ActiveInferenceInstitute/aii-evidence/tree/034fb0380d87001bd2a3189f88f4fcf738a3c575),
run the example locally.

```sh
uv run --frozen aii-evidence index examples/homeward.json --changed weak/evidence@1
```

Look for three rows under review in `impact`. The changed probability affects
the surprisal comparison and the figure. The posterior has a separate
calculation. Use the [replay instructions](https://github.com/ActiveInferenceInstitute/aii-evidence/blob/034fb0380d87001bd2a3189f88f4fcf738a3c575/docs/replay.md)
to connect the graph to the GNN export, the GEO calculation and the FEP
worksheet. Check each assumption before reusing the example for another model.
