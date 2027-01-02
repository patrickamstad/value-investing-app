"""T26: LaTeX in Docker. The test with the real Docker runs only on request: pytest tests/penman_report -p no:django -m docker"""
import io
import subprocess
import tarfile
from pathlib import Path

import pytest
from pypdf import PdfReader

from penman_report.files import PenmanError
from penman_report.render import latex

V3 = Path(__file__).parent / "fixtures" / "gdev_v3"


@pytest.fixture
def docker(monkeypatch):
    """Replaces Docker. Gives the calls and lets a test choose the answers."""
    calls, answers = [], {}

    def run(command, input=None, **other):
        calls.append((command, input))
        code, out, err = answers.get(command[1], (0, b"%PDF-1.5", b""))
        return subprocess.CompletedProcess(command, code, out, err)
    monkeypatch.setattr(subprocess, "run", run)
    return calls, answers


def test_only_needed_files_go_in(docker):
    calls, _ = docker
    assert latex.make_pdf(V3 / "source" / "GDEV report v3.tex") == b"%PDF-1.5"
    command, packed = calls[-1]
    assert command[:5] == ["docker", "run", "--rm", "-i", "--network"] and command[5] == "none"
    names = tarfile.open(fileobj=io.BytesIO(packed)).getnames()
    assert len(names) == 16 and "sources.tex" in names and not any(n.endswith(".py") for n in names)


def test_the_image_is_built_only_once(docker):
    calls, answers = docker
    latex.make_pdf(V3 / "source" / "sources.tex")
    assert [c[1] for c, _ in calls] == ["image", "run"]
    answers["image"] = (1, b"", b"No such image")
    latex.make_pdf(V3 / "source" / "sources.tex")
    assert [c[1] for c, _ in calls[2:]] == ["image", "build", "run"]


@pytest.mark.parametrize("step, answer, message", [
    ("run", (1, b"", b"./r.tex:2: Undefined control sequence."), "r.tex:2: Undefined control sequence"),
    ("run", (0, b"", b""), "no PDF was made"),
    ("image", (1, b"", b"Cannot connect to the Docker daemon at unix:///var/run/docker.sock"), "start Docker Desktop")])
def test_clear_messages(docker, step, answer, message):
    docker[1][step] = answer
    with pytest.raises(PenmanError, match=message):
        latex.make_pdf(V3 / "source" / "sources.tex")


def test_docker_is_not_installed(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(PenmanError, match="isn't installed"):
        latex.make_pdf(V3 / "source" / "sources.tex")


@pytest.mark.docker
def test_the_approved_report_comes_out_the_same():
    """Same number of pages, and the same text on each of them."""
    def pages(file):
        return [" ".join(page.extract_text().split()) for page in PdfReader(file).pages]
    made = latex.make_pdf(V3 / "source" / "GDEV report v3.tex")
    assert pages(io.BytesIO(made)) == pages(V3 / "GDEV report v3.pdf")
    assert made == latex.make_pdf(V3 / "source" / "GDEV report v3.tex"), "the same source gives the same file"
