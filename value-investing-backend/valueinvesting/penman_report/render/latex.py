"""
Turns LaTeX into a PDF, in Docker. Nothing has to be installed on the computer except Docker itself.

  python -m penman_report.render.latex "report.tex" --to report.pdf

The files go in and the PDF comes out through the pipe: the container sees no folder of the computer and has no internet.
"""
import argparse
import hashlib
import io
import subprocess
import sys
import tarfile
from pathlib import Path

from ..files import PenmanError, fail

FOLDER = Path(__file__).parent
NEEDED = {".tex", ".pdf", ".png", ".jpg", ".jpeg", ".sty"}
LONGEST_BUILD, LONGEST_RUN = 1800, 300  # seconds; the first build downloads LaTeX


def image() -> str:
    """The name contains a fingerprint of the recipe, so a changed recipe is built again by itself."""
    recipe = b"".join((FOLDER / name).read_bytes() for name in ("Dockerfile", "compile.sh"))
    return f"penman-report-latex:{hashlib.sha256(recipe).hexdigest()[:12]}"


def make_pdf(source: Path) -> bytes:
    """The PDF of a .tex file. All pictures and other files next to it can be used."""
    if not source.is_file():
        raise fail("latex", f"there is no file '{source}'")
    _prepare()
    done = _docker(["run", "--rm", "-i", "--network", "none", image(), source.name], _packed(source), LONGEST_RUN)
    if done.returncode or not done.stdout.startswith(b"%PDF"):
        raise fail("latex", done.stderr.decode("utf-8", "replace").strip()[-2000:] or "no PDF was made")
    return done.stdout


def _prepare() -> None:
    """Build the image if it isn't there yet. Only the first time takes a few minutes."""
    if _docker(["image", "inspect", image()]).returncode == 0:
        return
    print("Preparing LaTeX in Docker. This happens once and takes a few minutes.", file=sys.stderr)
    built = _docker(["build", "--tag", image(), str(FOLDER)], seconds=LONGEST_BUILD, show=True)
    if built.returncode:
        raise fail("docker", "LaTeX couldn't be prepared; the reason is in the lines above")


def _packed(source: Path) -> bytes:
    """Only what LaTeX needs: no scripts, no data, no subfolders."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as packed:
        for file in sorted(source.parent.iterdir()):
            if file.is_file() and file.suffix.lower() in NEEDED:
                packed.add(file, arcname=file.name)
    return buffer.getvalue()


def _docker(arguments: list[str], data: bytes | None = None, seconds: int = 60, show: bool = False) -> subprocess.CompletedProcess:
    try:
        output = {} if show else {"capture_output": True}  # a long build shows its progress
        done = subprocess.run(["docker", *arguments], input=data, timeout=seconds, **output)
    except FileNotFoundError:
        raise fail("docker", "isn't installed; the PDF is made in Docker") from None
    except subprocess.TimeoutExpired:
        raise fail("docker", f"gave no answer within {seconds} seconds") from None
    message = done.stderr or b""
    if b"Cannot connect to the Docker daemon" in message or b"docker daemon is not running" in message:
        raise fail("docker", "isn't running; start Docker Desktop and try again")
    return done


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--to", type=Path, required=True)
    args = parser.parse_args()
    try:
        content = make_pdf(args.source)
    except PenmanError as error:
        print(error, file=sys.stderr)
        return 1
    args.to.write_bytes(content)
    print(f"{args.to} is ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
