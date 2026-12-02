# Runtime versions and profiling

Use CPython 3.14.10 as the shared installation default and CPython 3.15.2 for
profiling and for projects whose required dependencies and gates pass on that
release. Both are stable CPython releases. The shared setup action defaults to
uv 0.13.12. The shared readiness workflow runs its checker with the
exact CPython 3.15.2 and uv 0.13.12 defaults. A project with an exact uv requirement can pass its own
`uv-version`. [CPython 3.14.10](https://www.python.org/downloads/release/python-31410/) ·
[CPython 3.15.2](https://www.python.org/downloads/release/python-3152/) ·
[uv 0.13.12](https://pypi.org/project/uv/0.13.12/)

Adopt a runtime in the project that owns the interpreter declaration, lockfile
and tests. Install the committed lock with the exact interpreter on each
affected operating system and architecture. Exercise selected extras and real
scientific or GUI backends when the project relies on them. Check published package compatibility, required CI context names and
edition-specific evidence when moving the developer runtime. [Reusable workflow contexts](workflows.md#required-context-reproduction)

Repositories that can qualify both Python versions can add 3.15 to their
existing matrix. Repositories with a narrower frozen environment can use
3.15 for a separately compatible workload, such as a standard-library parser
or an independent tool. Use the exact interpreter in release and profiling
receipts. For Node.js projects, use a supported LTS release whose runtime and
bundled package manager pass the locked build and tests. Check companion
packages' peer requirements when moving TypeScript or a test runner. [Node.js releases](https://nodejs.org/en/about/previous-releases)

## Profile a real workload

Run the same repository command, inputs and environment before and after an
edit. Use CPython 3.15's sampling profiler for longer workloads and its
deterministic tracer for exact Python call counts and cumulative times. A
wall profile includes time spent waiting. A CPU profile concentrates on
threads executing on the CPU. Native-heavy code can spend substantial time
outside Python. [CPython profiling documentation](https://docs.python.org/3.15/library/profiling.html)

This example uses the readiness checker's existing test suite. Run it from
this repository after `uv sync --frozen --python 3.15.2`. Save the generated
profiles outside tracked source.

```bash
profile_dir="$(mktemp -d)"
.venv/bin/python -m profiling.tracing -o "$profile_dir/readiness.pstats" \
  -m pytest -q tests/test_check_readiness.py
.venv/bin/python -m pstats "$profile_dir/readiness.pstats"
```

For a long-running module, the sampling command accepts the same module and
arguments. Set a capture duration appropriate to the workload and use
`--mode cpu` when investigating compute time.

```bash
.venv/bin/python -m profiling.sampling run --mode wall -d 5 \
  --pstats -o "$profile_dir/readiness-sample.pstats" \
  -m pytest -q tests/test_check_readiness.py
```

Measure improvement separately with repeated unprofiled timings. Record the
source revision, runtime and lock identities, workload, median and spread.
Check identical results or the project's numerical tolerances on both
versions, then run its normal gate.
