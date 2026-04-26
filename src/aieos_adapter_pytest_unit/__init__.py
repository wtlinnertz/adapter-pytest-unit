"""AIEOS adapter: test.unit via pytest.

Wraps pytest as a subprocess, captures its JUnit XML output, normalizes it
to the canonical JUnit-JSON findings shape, and returns an AdapterResult.

Deterministic: same inputs -> same findings (timings aside). The harness's
conformance suite tolerances allow timings to differ.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__version__ = "1.0.0"


@dataclass
class AdapterResult:
    findings: dict[str, Any] | None
    evidence: list[str]
    exit_code: int


class PytestUnitAdapter:
    """Runs pytest on a fixtures directory and returns canonical JUnit-JSON."""

    def __init__(self, python_executable: str | None = None) -> None:
        self._python = python_executable or sys.executable

    def execute(self, inputs: dict[str, Any]) -> AdapterResult:
        fixtures_dir = Path(inputs["fixtures_dir"]).resolve()
        if not fixtures_dir.is_dir():
            return AdapterResult(
                findings=None,
                evidence=["exit-code:2"],
                exit_code=2,
            )

        # Coverage is computed via pytest-cov when it's importable. The adapter
        # doesn't take it as a hard dep so test environments without coverage
        # tooling still get a JUnit report; coverage_percent in findings is
        # absent in that case and the run validator's min_coverage criterion
        # falls through to its 'no coverage_percent' diagnostic.
        coverage_target = inputs.get("coverage_target") or "."
        coverage_available = _pytest_cov_available(self._python)

        with tempfile.TemporaryDirectory() as tmp:
            junit_path = Path(tmp) / "junit.xml"
            coverage_xml = Path(tmp) / "coverage.xml"
            cmd = [
                self._python,
                "-m",
                "pytest",
                ".",
                "--rootdir=.",
                f"--junit-xml={junit_path}",
                "-o",
                "junit_suite_name=smoke",
                "-q",
                "--no-header",
                "-p",
                "no:cacheprovider",
            ]
            if coverage_available:
                cmd.extend(
                    [
                        f"--cov={coverage_target}",
                        f"--cov-report=xml:{coverage_xml}",
                        "--cov-report=term",
                    ]
                )
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                cwd=fixtures_dir,
            )
            if not junit_path.is_file():
                return AdapterResult(
                    findings=None,
                    evidence=[
                        f"exit-code:{proc.returncode}",
                        f"stderr:{proc.stderr[:200]}",
                    ],
                    exit_code=proc.returncode,
                )
            findings = junit_xml_to_canonical_json(junit_path.read_text())
            coverage_evidence = "coverage-report:not-computed"
            if coverage_available and coverage_xml.is_file():
                pct = parse_cobertura_coverage_percent(coverage_xml.read_text())
                if pct is not None:
                    findings["coverage_percent"] = pct
                coverage_evidence = f"coverage-report:{coverage_xml.name}"
            return AdapterResult(
                findings=findings,
                evidence=[
                    f"junit-report:{junit_path.name}",
                    coverage_evidence,
                    f"exit-code:{proc.returncode}",
                ],
                exit_code=0,  # harness's exit_code criterion expects 0 on well-formed output
            )


def _pytest_cov_available(python: str) -> bool:
    """Return True if pytest-cov can be imported by the target python."""
    proc = subprocess.run(
        [python, "-c", "import pytest_cov"],
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def parse_cobertura_coverage_percent(xml_text: str) -> float | None:
    """Extract the line-rate percentage from a Cobertura-format coverage XML.

    pytest-cov's --cov-report=xml emits Cobertura. The root <coverage> element
    has a line-rate attribute as a fraction (0.0–1.0); we return it as a
    percent (0–100). Returns None on parse error.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    rate = root.get("line-rate")
    if rate is None:
        return None
    try:
        return round(float(rate) * 100, 2)
    except (TypeError, ValueError):
        return None


def junit_xml_to_canonical_json(xml_text: str) -> dict[str, Any]:
    """Convert JUnit 4 XML (testsuites/testsuite/testcase) to the canonical
    JSON representation frozen at findings/schemas/junit-xml.schema.json."""
    root = ET.fromstring(xml_text)
    suites = root if root.tag == "testsuites" else ET.Element("testsuites", {})
    if root.tag == "testsuite":
        # JUnit producers sometimes omit the outer testsuites element.
        suites = ET.Element("testsuites", root.attrib)
        suites.append(root)

    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_time = 0.0
    testsuites_json = []
    for ts in suites.findall("testsuite"):
        tests = int(ts.get("tests", 0))
        failures = int(ts.get("failures", 0))
        errors = int(ts.get("errors", 0))
        time = float(ts.get("time", 0.0) or 0.0)
        total_tests += tests
        total_failures += failures
        total_errors += errors
        total_time += time
        testcases_json = []
        for tc in ts.findall("testcase"):
            testcase = {
                "name": tc.get("name", ""),
                "classname": tc.get("classname", ""),
            }
            if "time" in tc.attrib:
                testcase["time"] = float(tc.get("time", 0.0) or 0.0)
            fail_el = tc.find("failure")
            if fail_el is not None:
                testcase["failure"] = {
                    "message": fail_el.get("message", ""),
                    "type": fail_el.get("type", ""),
                    "text": (fail_el.text or "").strip(),
                }
            err_el = tc.find("error")
            if err_el is not None:
                testcase["error"] = {
                    "message": err_el.get("message", ""),
                    "type": err_el.get("type", ""),
                    "text": (err_el.text or "").strip(),
                }
            skip_el = tc.find("skipped")
            if skip_el is not None:
                testcase["skipped"] = {"message": skip_el.get("message", "")}
            testcases_json.append(testcase)
        testsuites_json.append(
            {
                "name": ts.get("name", ""),
                "tests": tests,
                "failures": failures,
                "errors": errors,
                "time": time,
                "testcase": testcases_json,
            }
        )

    return {
        "name": suites.get("name", "") or (testsuites_json[0]["name"] if testsuites_json else ""),
        "tests": total_tests,
        "failures": total_failures,
        "errors": total_errors,
        "time": total_time,
        "testsuite": testsuites_json,
    }
