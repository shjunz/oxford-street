"""
svg-numbers.py - Draw the arrow numbers of C1 and C2 at their natural width.

PlantUML gives every text a fixed width (textLength) measured with its own font; a viewer whose bold digits are
narrower spreads the digits apart, so "13" reads like "1 3". Texts made only of digits lose that fixed width. Run by
`make diagrams` on the static C views and by `make infra-diagrams` on every I diagram.

    uv run --no-project python docs/3_architecture/System_architecture/render/svg-numbers.py <file.svg> [...]
"""

# %%
# Imports
import re
import sys
from pathlib import Path

# %%
# Digit-only texts

# A <text> element whose content is only digits, with its fixed width
NUMBER_TEXT = re.compile(r'(<text\b[^>]*?) lengthAdjust="spacing" textLength="[\d.]+"([^>]*>\d+</text>)')


def natural_width(svg):
    """
    Drop the fixed width of every text made only of digits.

    Parameters
    ----------
    svg : str
        SVG document.

    Returns
    -------
    svg : str
        The same document, digit-only texts without lengthAdjust and textLength.
    """

    return NUMBER_TEXT.sub(r"\1\2", svg)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        file = Path(path)
        file.write_text(natural_width(file.read_text(encoding="utf-8")), encoding="utf-8")
