"""The dependency rules of the layers (0038) must really fail on a violation: the linter is tested, not only run.

Each test copies the project to a temporary folder, adds a module that breaks the rule, and runs lint-imports there.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[2]
PACKAGE = next(path.name for path in (PROJECT / "src").iterdir() if path.is_dir() and not path.name.startswith("__"))

VIOLATIONS = {
    "domain imports application": ("domain", f"from {PACKAGE} import application  # noqa: F401\n"),
    "domain imports infrastructure": ("domain", f"from {PACKAGE} import infrastructure  # noqa: F401\n"),
    "domain imports presentation": ("domain", f"from {PACKAGE} import presentation  # noqa: F401\n"),
    "application imports infrastructure": ("application", f"from {PACKAGE} import infrastructure  # noqa: F401\n"),
    "application imports presentation": ("application", f"from {PACKAGE} import presentation  # noqa: F401\n"),
    "presentation imports infrastructure": ("presentation", f"from {PACKAGE} import infrastructure  # noqa: F401\n"),
    "infrastructure imports presentation": ("infrastructure", f"from {PACKAGE} import presentation  # noqa: F401\n"),
    "domain imports a framework": ("domain", "import fastapi  # noqa: F401\n"),
    "application imports a framework": ("application", "import fastapi  # noqa: F401\n"),
}


@pytest.fixture
def project_copy(tmp_path: Path) -> Path:
    shutil.copytree(PROJECT / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(PROJECT / "pyproject.toml", tmp_path / "pyproject.toml")
    return tmp_path


def lint_imports(workdir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(workdir / "src")}
    command = Path(sys.executable).parent / "lint-imports"
    return subprocess.run([str(command)], cwd=workdir, env=env, capture_output=True, text=True)


def test_the_unchanged_project_passes(project_copy: Path):
    assert lint_imports(project_copy).returncode == 0


@pytest.mark.parametrize("name", VIOLATIONS)
def test_a_violation_fails_the_check(name: str, project_copy: Path):
    layer, line = VIOLATIONS[name]
    (project_copy / "src" / PACKAGE / layer / "violation.py").write_text(line)

    result = lint_imports(project_copy)

    assert result.returncode != 0, result.stdout
