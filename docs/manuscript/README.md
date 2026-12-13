# A Reproducible Repository Readiness Standard for the Active Inference Institute

## Reading the cover

Before running Template stage 03, stage the page-two figure from the repository root. The cover itself resolves directly from the manuscript directory.

```sh
mkdir -p output/figures
for name in steps scope units incomplete; do
    cp "docs/manuscript/figures/$name.png" output/figures/
done
cp docs/manuscript/figures/figure_registry.json output/figures/
```

[How to compare two assessments](front_steps.md) follows the title page. The next pages distinguish [revisions](front_scope.md), [counting units](front_units.md) and [incomplete inputs](front_incomplete.md). Rebuild each drawing with the cover command below, substituting `steps`, `scope`, `units` or `incomplete` for `cover`.

Five readiness outcomes distinguish exclusions, unavailable evidence, passing tests, accepted failures and unresolved failures.

The [editable drawing](figures/cover.svg) supplies the [print image](figures/cover.png). To rebuild it from this directory, run `rsvg-convert -w 2240 -o figures/cover.png figures/cover.svg`.


## Source

- [Abstract](00_abstract.md)
- [The readiness model](01_model.md)
- [Replaying a readiness assessment](02_replay.md)
- [Publication boundary and limits](03_publication.md)
- [References](99_references.md)

The [render configuration](config.yaml) enables PDF and HTML. The [bibliography](references.bib) records the sources cited in the text. The [preamble](preamble.md) supplies PDF typesetting.

## Render and validate

Use a clean checkout of this repository and a separate checkout of the
[pinned docxology template](https://github.com/docxology/template/tree/87704feae0a4490ef7dad9c931d268e8c30273c2).
Install Git, uv, Pandoc, XeLaTeX, and the dependencies in the
[template setup guide](https://github.com/docxology/template/blob/87704feae0a4490ef7dad9c931d268e8c30273c2/docs/guides/startup-and-setup.md).
Clone this repository into a visible directory such as `org-readiness`,
then run from that checkout root. The template validator uses the directory
name when discovering the combined PDF.

```bash
source_checkout="$(pwd -P)"
slug="$(basename "$source_checkout")"
renderer_checkout="$(mktemp -d)/template"
git clone --filter=blob:none --no-checkout https://github.com/docxology/template.git "$renderer_checkout"
git -C "$renderer_checkout" sparse-checkout set infrastructure scripts projects
git -C "$renderer_checkout" checkout --detach 87704feae0a4490ef7dad9c931d268e8c30273c2
cd "$renderer_checkout"
uv sync --locked
mkdir -p projects/working
ln -s "$source_checkout" "projects/working/$slug"
uv run --no-sync python scripts/pipeline/stage_03_render.py --project "working/$slug"
uv run --no-sync python scripts/pipeline/stage_04_validate.py --project "working/$slug"
```

Check `output/pdf/` and `output/web/` in the source checkout for the assembled
paper. The validation verdict and provenance are recorded in `output/reports/`.
