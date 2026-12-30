"""Self-tests for the matrix gate and serializer. No browser required."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest

from sentinel.gate import ALL_CASES, problems
from sentinel.report import read_run, render
from tests.client import fixture_port

pytestmark = pytest.mark.report


def test_record_refuses_unmarked_cases_only_after_deselection(tmp_path):
    """An extra assertion must not share a mutant's expected exit code of 1."""
    root = Path(__file__).resolve().parents[1]
    copyfile(root / "tests" / "conftest.py", tmp_path / "conftest.py")
    copyfile(root / "pyproject.toml", tmp_path / "pyproject.toml")
    (tmp_path / "test_probe.py").write_text(
        """import pytest

@pytest.mark.case("API-07", "Stock case", "HTTP")
def test_known(expect):
    expect("Stock mismatch", 201, 409)

def test_extra(mode):
    assert mode != "stock"

@pytest.mark.report
def test_helper():
    pass
""",
        encoding="utf-8",
    )

    def probe(*selection):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--record",
                "--fault",
                "stock",
                *selection,
                "test_probe.py",
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(root),
                "PYTEST_ADDOPTS": "",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            },
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    rejected = probe("-m", "not report")
    assert rejected.returncode == pytest.ExitCode.USAGE_ERROR, rejected.stdout + rejected.stderr
    assert "test_probe.py::test_extra" in rejected.stderr
    assert "test_probe.py::test_helper" not in rejected.stderr
    accepted = probe("-k", "not extra")
    assert accepted.returncode == pytest.ExitCode.TESTS_FAILED, accepted.stdout + accepted.stderr
    run = json.loads((tmp_path / "artifacts/stock/run.json").read_text(encoding="utf-8"))
    assert [(case["id"], case["status"]) for case in run["cases"]] == [("API-07", "failed")]


def recorded(mode):
    html = (Path(__file__).resolve().parents[1] / "docs" / "index.html").read_text(encoding="utf-8")
    raw = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    return next(r for r in json.loads(raw) if r["mode"] == mode)


def test_regression_on_baseline_invalidates_gate():
    run = recorded("clean")
    assert not problems(run)
    run["cases"][0]["status"] = "error"
    assert problems(run)


def test_missing_case_or_duplicate_invalidates_gate():
    run = recorded("clean")
    assert len(run["cases"]) == len(ALL_CASES)
    run["cases"][1] = run["cases"][0]
    assert any("Duplicate" in error for error in problems(run))
    assert any("Missing" in error for error in problems(run))


def test_unexpected_failure_on_known_case_invalidates_gate():
    run = recorded("rounding")
    row = next(row for row in run["cases"] if row["id"] == "UI-01")
    row["checks"][-1]["actual"] = "$14.64"
    assert any("signature" in error for error in problems(run))


@pytest.mark.parametrize("status", ["skipped", "error", "passed"])
def test_missing_failure_cannot_count_as_detection(status):
    run = recorded("stock")
    next(row for row in run["cases"] if row["id"] == "API-07")["status"] = status
    assert problems(run)


def test_cli_crash_invalidates_gate_even_if_checks_match():
    run = recorded("retry")
    run["exit"] = 2
    assert problems(run)


def test_capture_required_for_browser_regression():
    run = recorded("rounding")
    next(row for row in run["cases"] if row["id"] == "UI-01").pop("screenshot")
    assert any("screenshot" in error for error in problems(run))


def test_attachment_path_is_constrained(tmp_path):
    mode = "rounding"
    folder = tmp_path / mode
    folder.mkdir()
    evidence = recorded(mode)
    next(row for row in evidence["cases"] if row["id"] == "UI-01")["screenshot"] = "../outside.png"
    (folder / "run.json").write_text(json.dumps(evidence), encoding="utf-8")
    with pytest.raises(ValueError, match="browser capture"):
        read_run(tmp_path, mode)


def test_external_targets_rejected():
    for url in ("http://example.invalid:80", "http://127.0.0.1:4200/extra", "http://127.0.0.1:0"):
        with pytest.raises(ValueError, match="local shop"):
            fixture_port(url)


def test_embedded_text_is_escaped():
    data = recorded("clean")
    data["cases"][0]["title"] = "display </script> & <demo>"
    text = render([data])
    assert "display </script>" not in text
    assert "display &lt;/script&gt; &amp; &lt;demo&gt;" in text
    assert r"display \u003c/script> & \u003cdemo>" in text
