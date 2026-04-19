# AIEOS Adapter — test.unit via pytest

This adapter satisfies the `test.unit` capability contract by wrapping pytest.

## Contract

This adapter claims: `test.unit` at contract version 1.0.0.
Contract file: `aieos-governance-foundation/contracts/test.unit.contract.yaml`

## Implementation plan

The full plan is at: `~/second-brain/AIEOS Spec-Driven CI-CD Implementation Plan.md`
Read the M4 section.

## Requirements

- Wrap pytest deterministically. Same inputs -> same outputs (modulo timings).
- Accept structured inputs per the contract's required_inputs.
- Emit canonical JUnit-JSON findings per findings/schemas/junit-xml.schema.json.
- Ship a passing conformance attestation.
- Document normalization decisions in MAPPING.md.

## Conformance

- Run the conformance suite from aieos-governance-foundation:
  conformance/test.unit-suite/
- On pass: produce a signed conformance attestation.
- On fail: fix the adapter. No attestation = no registration.

## Python conventions

- Type hints on public functions.
- `ruff` for linting.
- Tests in AAA shape. One behavior per test.
- Unit tests are independent of conformance tests. Both must pass.
