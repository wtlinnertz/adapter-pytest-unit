"""Unit tests for adapter-pytest-unit.

Exercises the adapter against small fixture projects. Conformance testing
(against the governance-foundation test.unit-suite) is a separate concern
documented in the README; these tests cover the adapter's own
normalization and subprocess handling.
"""

from __future__ import annotations

from pathlib import Path

from aieos_adapter_pytest_unit import PytestUnitAdapter, junit_xml_to_canonical_json


def test_valid_input_produces_canonical_findings(tmp_path: Path):
    """A fixture dir with one passing test produces a findings doc with
    tests=1, failures=0, errors=0."""
    fixture = tmp_path / "fixtures"
    fixture.mkdir()
    (fixture / "test_ok.py").write_text("def test_ok():\n    assert True\n")

    result = PytestUnitAdapter().execute({"fixtures_dir": str(fixture)})

    assert result.exit_code == 0
    assert result.findings is not None
    assert result.findings["tests"] == 1
    assert result.findings["failures"] == 0
    assert result.findings["errors"] == 0
    # Evidence includes a junit-report reference
    assert any(e.startswith("junit-report:") for e in result.evidence)


def test_findings_validate_against_schema(tmp_path: Path):
    """The canonical JSON shape the adapter emits validates against the
    vendored JUnit JSON schema shape (simple presence-of-fields check)."""
    fixture = tmp_path / "fixtures"
    fixture.mkdir()
    (fixture / "test_ok.py").write_text("def test_a():\n    assert 1 == 1\n")

    result = PytestUnitAdapter().execute({"fixtures_dir": str(fixture)})

    assert result.findings is not None
    for key in ("name", "tests", "failures", "errors", "testsuite"):
        assert key in result.findings
    for suite in result.findings["testsuite"]:
        for key in ("name", "tests", "failures", "errors", "testcase"):
            assert key in suite
        for case in suite["testcase"]:
            assert "name" in case and "classname" in case


def test_error_input_returns_structured_error(tmp_path: Path):
    """Missing fixtures directory -> exit_code != 0, findings None."""
    result = PytestUnitAdapter().execute({"fixtures_dir": str(tmp_path / "does-not-exist")})

    assert result.findings is None
    assert result.exit_code != 0


def test_deterministic_output(tmp_path: Path):
    """Same fixtures -> same findings structure (timings differ, everything
    else is identical)."""
    fixture = tmp_path / "fixtures"
    fixture.mkdir()
    (fixture / "test_deterministic.py").write_text(
        "def test_a():\n    assert 1 == 1\ndef test_b():\n    assert 2 == 2\n"
    )
    adapter = PytestUnitAdapter()

    r1 = adapter.execute({"fixtures_dir": str(fixture)})
    r2 = adapter.execute({"fixtures_dir": str(fixture)})

    # Elide timing fields before comparison
    def _strip_times(findings):
        clone = dict(findings)
        clone.pop("time", None)
        clone["testsuite"] = [
            {
                **s,
                "time": 0,
                "testcase": [{**tc, "time": 0} if "time" in tc else tc for tc in s["testcase"]],
            }
            for s in clone["testsuite"]
        ]
        return clone

    assert _strip_times(r1.findings) == _strip_times(r2.findings)


def test_xml_to_json_failing_case():
    """Direct test of the normalizer's handling of a failure element."""
    xml = """<?xml version="1.0"?>
<testsuites name="sample">
  <testsuite name="mysuite" tests="1" failures="1" errors="0" time="0.003">
    <testcase name="test_fail" classname="mysuite" time="0.001">
      <failure message="boom" type="AssertionError">assert 1 == 2</failure>
    </testcase>
  </testsuite>
</testsuites>"""

    findings = junit_xml_to_canonical_json(xml)

    assert findings["failures"] == 1
    suite = findings["testsuite"][0]
    tc = suite["testcase"][0]
    assert tc["failure"]["message"] == "boom"
    assert tc["failure"]["type"] == "AssertionError"


def test_xml_to_json_skipped_case():
    xml = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="s" tests="1" failures="0" errors="0" time="0.001">
    <testcase name="test_skipped" classname="s">
      <skipped message="out of scope"/>
    </testcase>
  </testsuite>
</testsuites>"""

    findings = junit_xml_to_canonical_json(xml)

    assert findings["testsuite"][0]["testcase"][0]["skipped"]["message"] == "out of scope"


# ---- Track F: pytest-cov integration ---------------------------------------


def test_parse_cobertura_coverage_percent_happy():
    from aieos_adapter_pytest_unit import parse_cobertura_coverage_percent

    xml = '<?xml version="1.0" ?><coverage line-rate="0.85"/>'
    assert parse_cobertura_coverage_percent(xml) == 85.0


def test_parse_cobertura_coverage_percent_missing_attr():
    from aieos_adapter_pytest_unit import parse_cobertura_coverage_percent

    xml = '<?xml version="1.0" ?><coverage/>'
    assert parse_cobertura_coverage_percent(xml) is None


def test_parse_cobertura_coverage_percent_malformed_xml():
    from aieos_adapter_pytest_unit import parse_cobertura_coverage_percent

    assert parse_cobertura_coverage_percent("not-xml") is None


def test_execute_emits_coverage_when_pytest_cov_available(tmp_path: Path):
    """When pytest-cov is installed, findings include coverage_percent
    and evidence references a real coverage report file."""
    fixture = tmp_path / "fixtures"
    fixture.mkdir()
    (fixture / "covered.py").write_text("def add(a, b):\n    return a + b\n")
    (fixture / "test_covered.py").write_text(
        "import covered\ndef test_a():\n    assert covered.add(1, 1) == 2\n"
    )

    result = PytestUnitAdapter().execute({"fixtures_dir": str(fixture), "coverage_target": "."})

    assert result.exit_code == 0
    # If the runner has pytest-cov, coverage_percent should be a number
    if any("coverage-report:" in e and "not-computed" not in e for e in result.evidence):
        assert "coverage_percent" in result.findings
        assert isinstance(result.findings["coverage_percent"], (int, float))
