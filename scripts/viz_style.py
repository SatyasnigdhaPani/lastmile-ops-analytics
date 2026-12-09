"""Shared chart style for notebooks and README figures.

Dark "control tower" look that matches the Power BI theme. The six series
colours were checked for colour-blind separation and contrast against the
panel colour; the bright neon accents are for titles and highlights only.
"""
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

BG = "#0B1020"
PANEL = "#141B34"
GRID = "#2A3366"
TEXT = "#E6ECFF"
MUTED = "#8B95C9"
NEON = "#00E5FF"      # accent for titles / callouts, not a data series

SERIES = ["#1FA8E0", "#E8508F", "#CC9008", "#9D86F0", "#14A37F", "#EE6A2C"]
CYAN, MAGENTA, AMBER, VIOLET, GREEN, ORANGE = SERIES
GOOD, WARN, BAD = "#2BD67B", "#FFB020", "#FF4D6D"

# one-hue sequential ramp (dark -> bright) for heatmaps on the dark surface
SEQ = mpl.colors.LinearSegmentedColormap.from_list("seq_magenta", ["#1B2547", "#5B2B5E", "#A83A78", "#E8508F", "#FFB3D1"])

FIG_DIR = Path(__file__).resolve().parents[1] / "reports" / "figures"


def apply() -> None:
    mpl.rcParams.update({
        "figure.facecolor": BG,
        "axes.facecolor": PANEL,
        "savefig.facecolor": BG,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": TEXT,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelsize": 10,
        "axes.grid": True,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.prop_cycle": mpl.cycler(color=SERIES),
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "grid.alpha": 0.7,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "text.color": TEXT,
        "legend.frameon": False,
        "legend.labelcolor": TEXT,
        "lines.linewidth": 2,
        "lines.markersize": 6,
        "font.family": "DejaVu Sans",
        "figure.dpi": 110,
        "savefig.dpi": 160,
        "savefig.bbox": "tight",
    })


def subtitle(ax, text: str) -> None:
    """Grey one-line takeaway under the chart title (call after set_title)."""
    ax.set_title(ax.get_title(loc="left"), loc="left", pad=24)
    ax.text(0, 1.012, text, transform=ax.transAxes, color=MUTED, fontsize=9.5, va="bottom")


def save(fig, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path)
    return path


def pct(ax, axis: str = "y", decimals: int = 0) -> None:
    fmt = mpl.ticker.PercentFormatter(1.0, decimals=decimals)
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)
