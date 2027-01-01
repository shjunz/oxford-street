"""
layout.py - Shared parts of the decks made for one audience each: a table, a row of cards, and writing the deck.

Used by getting_started.py and, on the machine that has it, founder_decisions.py (git-ignored). Both run with
`make audience-decks`, only when a person asks for it.
"""

# %%
# Imports
import argparse
from pathlib import Path

import yaml

import build as deck
from build import DARK, LIGHT_TEAL, M, TEAL, TEXT, TINT, W, WHITE, Slide
from decks import save_deck

# %%
# Constants

# Width between the side margins, and the lowest point of the content above the footer
INNER, BOTTOM = W - 2 * M, 6.9

# Requirements registry, relative to the repository root
REQUIREMENTS = Path("docs/1_Functional_requirements/requirements.yaml")

# Progress of a requirement, dark to light: done, partly done, not started or not decided
PROGRESS = [("已做完", TEAL, WHITE), ("做了一部分", LIGHT_TEAL, TEXT), ("还没做", "#DDE3E8", TEXT)]


# %%
# Counts

def requirements(root):
    """
    Capabilities and requirements of requirements.yaml.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    data : dict
        The parsed file.
    """
    return yaml.safe_load((root / REQUIREMENTS).read_text(encoding="utf-8"))


def progress(data):
    """
    Number of requirements done, partly done and not done of each capability.

    Parameters
    ----------
    data : dict
        Output of requirements.

    Returns
    -------
    rows : list of (str, list of int)
        Capability and its three counts, the most complete capability first.

    Examples
    --------
    >>> caps = [{"id": "A", "name": "a"}, {"id": "B", "name": "b"}]
    >>> items = [{"cap": "A", "status": "planned"}, {"cap": "B", "status": "implemented"}, {"cap": "B", "status": "partial"}]
    >>> progress({"capabilities": caps, "requirements": items})
    [('b', [1, 1, 0]), ('a', [0, 0, 1])]
    """
    rows = []
    for cap in data["capabilities"]:
        states = [r["status"] for r in data["requirements"] if r["cap"] == cap["id"]]
        done, part = states.count("implemented"), states.count("partial")
        rows.append((cap["name"], [done, part, len(states) - done - part]))
    return sorted(rows, key=lambda row: -row[1][0] / sum(row[1]))


# %%
# Drawing

def table(s, y, widths, head, rows, size=13, pad=0.11, marked=None):
    """
    Draw a table over the full width; each row is as high as its longest cell.

    Parameters
    ----------
    s : Slide
        Slide to draw on.
    y : float
        Top of the table in inches.
    widths : list of float
        Relative column widths.
    head : list of str
        Column names.
    rows : list of list of str
        Cells.
    size : int
        Font size.
    pad : float
        Space above and below the text of a row in inches.
    marked : int or None
        Column with a coloured background: the recommended option.

    Returns
    -------
    bottom : float
        Bottom of the table in inches.

    Raises
    ------
    ValueError
        If the table runs into the footer.
    """
    unit = INNER / sum(widths)
    lefts = [M + unit * sum(widths[:i]) for i in range(len(widths))]
    step = size * deck.LINE_SPACING / 72
    for n, row in enumerate([head, *rows]):
        lines = max(len(deck.wrap(cell, w * unit - 0.3, deck._font(size, n == 0 or i == 0)))
                    for i, (cell, w) in enumerate(zip(row, widths)))
        height = lines * step + 2 * pad
        if n == 0:
            s.box(M, y, INNER, height, DARK, radius=0.05)
        else:
            if marked is not None:
                s.ax.add_patch(deck.plt.Rectangle((lefts[marked], y), widths[marked] * unit, height, facecolor=TINT))
            s.ax.plot([M, W - M], [y + height, y + height], color="#D5DCE2", linewidth=0.8)
        for i, (cell, w) in enumerate(zip(row, widths)):
            s.text(cell, lefts[i] + 0.15, y, w * unit - 0.3, height, size=size, bold=n == 0 or i == 0, valign="middle",
                   color=WHITE if n == 0 else DARK if i == 0 else TEXT)
        y += height
    if y > BOTTOM:
        raise ValueError(f"table ends at {y:.2f} in, below {BOTTOM}: {head}")
    return y


# Row of equal cards: (heading, body, colour of the heading)
def cards(s, items, y, h, cols, gap=0.3, size=14):
    w = (INNER - (cols - 1) * gap) / cols
    for i, (head, body, color) in enumerate(items):
        s.card(M + i % cols * (w + gap), y + i // cols * (h + gap), w, h, head, body, head_color=color, body_size=size)


# Bars of progress: one row per capability, with a legend above
def progress_chart(s, rows, x0, y0, width, step=0.405):
    unit, x = width / max(sum(c) for _, c in rows), x0
    for label, fill, _ in PROGRESS:
        s.box(x, y0 - 0.5, 0.22, 0.22, fill, radius=0.03)
        s.text(label, x + 0.3, y0 - 0.55, 1.4, size=13)
        x += 1.75
    for i, (name, counts) in enumerate(rows):
        y, x = y0 + i * step, x0
        s.text(name, M, y, x0 - M - 0.2, 0.28, size=13, align="right", valign="middle")
        for count, (_, fill, ink) in zip(counts, PROGRESS):
            if count:
                s.ax.add_patch(deck.plt.Rectangle((x, y), count * unit - 0.03, 0.28, facecolor=fill))
                s.text(str(count), x, y, count * unit - 0.03, 0.28, size=12, color=ink, align="center", valign="middle")
            x += count * unit


# %%
# Deck

def write(root, name, title, footer, pages, preview_dir=None):
    """
    Write one deck to docs/7_presentation/ under `root`.

    Parameters
    ----------
    root : Path
        Repository root.
    name : str
        File name without the date.
    title : str
        Title in the PDF metadata.
    footer : str
        Foot of every page but the first.
    pages : list of callable
        All pages, the first page included; each takes (pdf, page number).
    preview_dir : Path or None
        Folder to also write one PNG per page into, for checking the layout; None to skip.

    Returns
    -------
    path : Path
        The deck.
    changed : bool
        True if its content changed.
    count : int
        Number of pages.
    """
    Slide.root, Slide.preview_dir, deck.FOOTER = root, preview_dir and preview_dir / name, footer
    if Slide.preview_dir:
        Slide.preview_dir.mkdir(parents=True, exist_ok=True)

    def draw(pdf):
        for number, page in enumerate(pages, start=1):
            page(pdf, number)

    return save_deck(root, name, title, draw)


# Command line of a deck script
def run(description, name, title, footer, pages):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("root", nargs="?", default=".", type=Path, help="repository root")
    parser.add_argument("--preview", type=Path, help="also write one PNG per page into this folder")
    args = parser.parse_args()
    path, changed, count = write(args.root, name, title, footer, pages, args.preview)
    print(f"{'wrote' if changed else 'unchanged'} {path} ({count} pages)")
