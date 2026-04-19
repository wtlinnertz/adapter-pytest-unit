# adapter-pytest-unit

AIEOS adapter satisfying the `test.unit` capability contract. Wraps `pytest`
as a subprocess, collects its JUnit XML output, and normalizes it to the
canonical JUnit-JSON findings shape frozen at
`aieos-governance-foundation @ v1.0-findings-schemas`.

## Contract

Claims: `test.unit` at contract version 1.0.0.
Contract file: `aieos-governance-foundation/contracts/test.unit.contract.yaml`.

## Development

```bash
pip install -e '.[dev]'
pytest
ruff check .
```

## Conformance

After unit tests pass, run the governance-foundation conformance suite:

```bash
python -c "
from pathlib import Path
from conformance.harness.runner import load_suite, run_conformance
from aieos_adapter_pytest_unit import PytestUnitAdapter

suite = load_suite(Path('aieos-governance-foundation/conformance/test.unit-suite'))
result = run_conformance(
    suite=suite,
    adapter=PytestUnitAdapter(),
    adapter_id='adapter-pytest-unit',
    adapter_version='1.0.0',
    signing_identity='<ci-workflow-identity>',
)
print('PASS' if result.passed else 'FAIL', result.attestation or result.diagnostic)
"
```

Adapter CI produces the signed attestation via `cosign sign-blob --bundle`
around the payload this command emits.

## License

MIT. See `LICENSE`.
