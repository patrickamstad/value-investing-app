"""
Renders the Penman formula images embedded in the Excel export (penman_*.png).

Dev-only: needs matplotlib, which is NOT a backend dependency. The PNGs are committed, so the
backend only reads them. Re-run after changing a formula:

    python -m venv /tmp/mpl && /tmp/mpl/bin/pip install matplotlib
    /tmp/mpl/bin/python quickfs_dj/excel_export/assets/render_formulas.py
"""
from io import BytesIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image as PILImage  # noqa: E402

matplotlib.rcParams["mathtext.fontset"] = "cm"   # Computer Modern = LaTeX look

HERE = Path(__file__).parent

# (file name, lines); each line is rendered as mathtext (a subset of LaTeX)
FORMULAS = {
    "penman_valuation.png": [
        r"$V_0 = B_0 + \dfrac{(\mathrm{RNOA}_1 - r)\,\mathrm{NOA}_0}{1 + r}"
        r" + \dfrac{(\mathrm{RNOA}_2 - r)\,\mathrm{NOA}_1}{(1 + r)(r - g)}$",
        r"$\mathrm{RE} = (\mathrm{RNOA} - r)\,\mathrm{NOA}_0 = \mathrm{NOPAT} - r \cdot \mathrm{NOA}_0"
        r"\qquad \Rightarrow \qquad V_0 = B_0 + \dfrac{\mathrm{RE}}{1 + r} + \dfrac{\mathrm{RE}}{(1 + r)(r - g)}$",
    ],
    "penman_implied_growth.png": [
        r"$P_0 = B_0 + \dfrac{\mathrm{RE}}{1 + r} + \dfrac{\mathrm{RE}}{(1 + r)(r - g)}"
        r"\qquad (P_0 = \mathrm{market\ cap})$",
        r"$\Leftrightarrow \quad (1 + r)(P_0 - B_0) - \mathrm{RE} = \dfrac{\mathrm{RE}}{r - g}$",
        r"$\Leftrightarrow \quad g = r - \dfrac{\mathrm{RE}}{(1 + r)(P_0 - B_0) - \mathrm{RE}}"
        r"\qquad \mathrm{defined\ only\ if}\ \ \dfrac{\mathrm{RE}}{(1 + r)(P_0 - B_0) - \mathrm{RE}} > 0$",
    ],
}


def _render_line(line, fontsize, dpi):
    fig = plt.figure(figsize=(14, 1))
    fig.text(0, 0, line, fontsize=fontsize, va="bottom", ha="left")
    buf = BytesIO()
    fig.savefig(buf, dpi=dpi, bbox_inches="tight", pad_inches=0.05, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return PILImage.open(buf).convert("RGB")


def render(name, lines, fontsize=20, dpi=110, gap=18, pad=16):
    """Each line is rendered on its own and stacked with a fixed gap (mathtext ignores linespacing)."""
    imgs = [_render_line(line, fontsize, dpi) for line in lines]
    width = max(i.width for i in imgs) + 2 * pad
    height = sum(i.height for i in imgs) + gap * (len(imgs) - 1) + 2 * pad
    out = PILImage.new("RGB", (width, height), "white")
    y = pad
    for img in imgs:
        out.paste(img, (pad, y))
        y += img.height + gap
    out.save(HERE / name)


if __name__ == "__main__":
    for name, lines in FORMULAS.items():
        render(name, lines)
        print("wrote", HERE / name)
