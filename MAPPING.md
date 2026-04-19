# MAPPING — adapter-pytest-unit

Normalization decisions and edge cases for the `test.unit` contract.

## Tool

pytest invoked via `python -m pytest` with `--junit-xml=<tmp>/junit.xml`.
The Python runtime is the adapter's process by default; override via the
`python_executable` constructor argument if you need a pinned version.

Pytest flags passed:

- `-q --no-header` — quieter output (noise suppression; adapter reads JUnit XML, not stdout).
- `-p no:cacheprovider` — disable pytest's cache so runs are bit-identical aside from timings.

## Canonical JUnit JSON

Input: JUnit 4 XML from pytest. Output: JSON matching
`findings/schemas/junit-xml.schema.json`.

Mapping rules:

| XML | JSON |
|---|---|
| `<testsuites>` | root object (auto-synthesized if pytest emits a bare `<testsuite>`) |
| `<testsuite>` attrs | `testsuite[].{name,tests,failures,errors,time}` |
| `<testcase>` attrs | `testsuite[].testcase[].{name,classname,time}` |
| `<failure>` | `testsuite[].testcase[].failure.{message,type,text}` |
| `<error>` | `testsuite[].testcase[].error.{message,type,text}` |
| `<skipped>` | `testsuite[].testcase[].skipped.{message}` |

Root-level totals (`tests`, `failures`, `errors`, `time`) are **summed across
testsuites** — the adapter computes them even when pytest itself doesn't
emit an outer `<testsuites>` wrapper.

## Evidence

Emits three evidence entries regardless of test outcome:

- `junit-report:<filename>` — the JUnit XML artifact (written to a temp path).
- `coverage-report:not-computed` — v1 placeholder; coverage computation is
  a v1.1 addition that will invoke pytest-cov and emit `coverage_percent`
  in findings.
- `exit-code:<N>` — the pytest exit code.

## Exit code

The adapter returns `exit_code=0` when pytest produced a JUnit XML
artifact, regardless of whether pytest itself exited non-zero due to test
failures. Test outcomes live in the findings; the run validator evaluates
them. The adapter's exit code signals whether the *tool* ran to completion,
not whether the tests passed.

`exit_code=2` is returned when the fixtures directory does not exist or
pytest failed to produce a JUnit XML artifact. These are tool-plumbing
errors, not test-outcome errors.

## Determinism

Repeat runs against the same fixtures produce identical JSON except for
timing fields. The conformance suite's `structural_match` criterion
tolerates `any-non-negative-number` at:

- `testsuite[*].testcase[*].time`
- `testsuite[*].time`
- `time` (root)

## Future (v1.1)

- pytest-cov integration for `coverage_percent` in findings.
- Optional test-selection filters (via spec's `criteria.include` /
  `criteria.exclude` mapped to pytest `-k` / `-m`).
- Configurable python version / virtualenv path.
