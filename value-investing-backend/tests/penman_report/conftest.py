"""Shared examples and a run folder that is deleted after each test. Nothing here uses the internet or Django."""
import json

import pytest

from penman_report.__main__ import run_command


def pytest_configure(config):
    config.addinivalue_line("markers", "live: asks the real SEC or EODHD; runs only with -m live")


def pytest_collection_modifyitems(config, items):
    if "live" not in (config.option.markexpr or ""):
        for item in items:
            if "live" in item.keywords:
                item.add_marker(pytest.mark.skip(reason="asks a real service; run it with -m live"))


@pytest.fixture(autouse=True)
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("PENMAN_RUNS_DIR", str(tmp_path / "runs"))
    return tmp_path / "runs"


@pytest.fixture
def run(runs):
    """An empty run for the invented company Bean & Co."""
    answer = run_command(["new", "BEAN", "--date", "2026-12-28"])
    return runs / answer.result["run"]


@pytest.fixture
def add(run, tmp_path):
    """Add an entry through the command, as the agent does it."""
    def _add(what, entry, *options):
        file = tmp_path / "entry.json"
        file.write_text(entry if isinstance(entry, str) else json.dumps(entry))
        return run_command(["add", what, "--run", f"BEAN/{run.name}", "--file", str(file), *options])
    return _add
