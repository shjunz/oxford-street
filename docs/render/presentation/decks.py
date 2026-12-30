"""
decks.py - Save a generated deck in docs/6_presentation/ with the date of its last change in the file name.

One file per deck, `<name>_<YYYY-MM-DD>.pdf`. The date moves only when the content changes: the new PDF is compared with
the saved one, an equal one is thrown away, a different one takes its place and the old one moves to
docs/6_presentation/archive/. A file in the archive is never overwritten or deleted.

Decks are written only when a person asks for it, by `make presentation`; no other make command runs this.
"""

# %%
# Imports
import tempfile
from datetime import date
from pathlib import Path

from matplotlib.backends.backend_pdf import PdfPages

# %%
# Constants

# Folder of the decks, relative to the repository root
DECK_DIR = Path("docs/6_presentation")

# Folder in DECK_DIR of the replaced decks
ARCHIVE = "archive"

# File-name pattern of the date
DATE_PATTERN = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"


# %%
# Archive one deck
def archive_deck(path):
    """
    Move a deck to the archive under its own name, with _2, _3, ... added if the name is taken.

    Parameters
    ----------
    path : Path
        Deck in docs/6_presentation/.

    Returns
    -------
    target : Path
        The deck in the archive.
    """
    folder = path.parent / ARCHIVE
    folder.mkdir(exist_ok=True)
    target, n = folder / path.name, 1
    while target.exists():
        n += 1
        target = folder / f"{path.stem}_{n}{path.suffix}"
    return path.rename(target)


# %%
# Save one deck
def save_deck(root, name, title, draw, today=None):
    """
    Draw a deck and save it under its dated name; the deck it replaces moves to the archive.

    Parameters
    ----------
    root : str or Path
        Repository root.
    name : str
        File name without the date, e.g. "roadmap".
    title : str
        Title in the PDF metadata.
    draw : callable
        Receives the open PdfPages and draws every page into it.
    today : date or None
        Date for the file name. Today if None.

    Returns
    -------
    path : Path
        The deck in docs/6_presentation/.
    changed : bool
        True if the content differs from the deck saved before.
    pages : int
        Number of pages.

    Examples
    --------
    >>> import matplotlib.pyplot as plt
    >>> def page(text):
    ...     def draw(pdf):
    ...         fig = plt.figure(figsize=(2, 1))
    ...         _ = fig.text(0.1, 0.5, text)
    ...         pdf.savefig(fig)
    ...         plt.close(fig)
    ...     return draw
    >>> with tempfile.TemporaryDirectory() as root:
    ...     for text, day in [("a", 1), ("a", 2), ("b", 3), ("c", 3), ("d", 3)]:
    ...         path, changed, _ = save_deck(root, "roadmap", "Roadmap", page(text), today=date(2026, 1, day))
    ...         print(path.name, changed, len(list(path.parent.glob("*.pdf"))))
    ...     print(sorted(p.name for p in (path.parent / ARCHIVE).iterdir()))
    roadmap_2026-01-01.pdf True 1
    roadmap_2026-01-01.pdf False 1
    roadmap_2026-01-03.pdf True 1
    roadmap_2026-01-03.pdf True 1
    roadmap_2026-01-03.pdf True 1
    ['roadmap_2026-01-01.pdf', 'roadmap_2026-01-03.pdf', 'roadmap_2026-01-03_2.pdf']
    """
    folder = Path(root) / DECK_DIR
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        new = Path(temporary) / "deck.pdf"
        # No creation date, so that the same content gives the same bytes
        with PdfPages(new, metadata={"Title": title, "Author": "Oxford Street", "CreationDate": None}) as pdf:
            draw(pdf)
            pages = pdf.get_pagecount()
        content = new.read_bytes()
    saved = sorted(folder.glob(f"{name}_{DATE_PATTERN}.pdf"))
    if saved and saved[-1].read_bytes() == content:
        return saved[-1], False, pages
    # The deck this one replaces
    for old in saved:
        archive_deck(old)
    path = folder / f"{name}_{today or date.today()}.pdf"
    path.write_bytes(content)
    return path, True, pages
