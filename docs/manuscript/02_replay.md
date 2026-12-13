# Replaying a readiness assessment

The checker accepts either an identified repository and checkout or a caller-provided fleet scope table. Choose a checkout revision and waiver assessment date before comparing reports. JSON reports use repository-relative paths and sorted keys and omit timestamps, run identifiers, and absolute checkout paths. Tests exercise each evaluation kind, report determinism, waiver expiry, and the distinction between unavailable and failed criteria [@aii-readiness-tests].

```sh
uv sync --frozen
uv run pytest -q
uv run python scripts/check_readiness.py \
  --repo ActiveInferenceInstitute/.github --path . --json
```

This yields a report. For a blocking verdict use `--check`, and use `--github` only when authenticated API measurements are in scope. The offline suite supplies an injected API client for the API evaluation kind. Its success establishes the behavior under the exercised inputs.

## Placements, versions and names

A small example illustrates why the unit of observation matters. We read the
[committed Bun lock](https://github.com/ActiveInferenceInstitute/active_inference_battleship/blob/847d0b88bce1d361dbd5bd910908a6827a7646ff/bun.lock)
at revision `847d0b88`. Each of 477 package placements contributes one row.
Grouping by the ordered pair of name and version leaves 467 groups. Grouping by name
alone leaves 421. Ten placements therefore repeat a pair. The 46 excess versions
sum the number of versions beyond the first across names. A name with three versions
contributes two to this sum. Counting the names with multiple versions requires a
separate grouping. The [inventory procedure](../guides/dependency-inventory.md)
specifies the input subset and the three reductions.

A different ambiguity appears when coverage is incomplete. Consider three successive
lines `a==1.0`, `-r more.txt` and `b>=2`. The first line is exact. The remaining
lines require an external file and a selection rule. Reporting only `a` would turn a
limitation of the reader into a property of the project. The inventory instead returns
status 3, identifies lines 2 and 3, and withholds the file's rows. A separate
measurement of a concrete installation can still succeed. Pair each decision with
the evidence available at its own revision and scope.
