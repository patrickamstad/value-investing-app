"""T02: the package starts, without Django, and its runs stay out of Git."""
import subprocess
import sys
from pathlib import Path

import penman_report

PACKAGE = Path(penman_report.__file__).parent


def _python(*arguments):
    return subprocess.run([sys.executable, *arguments], cwd=PACKAGE.parent, capture_output=True, text=True)


def test_help_works():
    done = _python("-m", "penman_report", "--help")
    assert done.returncode == 0
    assert "new" in done.stdout and "status" in done.stdout


def test_loads_without_django():
    done = _python("-c", "import sys, penman_report.__main__; print(sum(m.split('.')[0] == 'django' for m in sys.modules))")
    assert done.stdout.strip() == "0", done.stderr


def test_runs_are_ignored_by_git():
    file = PACKAGE / "runs" / "GDEV" / "2026-12-28-a" / "evidence.json"
    assert subprocess.run(["git", "check-ignore", "-q", str(file)], cwd=PACKAGE).returncode == 0
    assert "penman_report/runs/" in (PACKAGE.parent / ".dockerignore").read_text().split()
