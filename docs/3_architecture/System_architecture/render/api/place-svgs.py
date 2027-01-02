"""
place-svgs.py - Copy the rendered API diagrams into the folders of System_architecture/ that place.py names.

The sources are in diagrams/ (written by hand) and in the output folder of components.py. They link to each other by file name only, [[API_RB.svg API_RB]]. Here each link becomes the path
from the folder of the diagram to the folder of the linked one, so it opens from any folder. Run by `make api-diagrams`
after PlantUML:

    uv run --no-project python docs/3_architecture/System_architecture/render/api/place-svgs.py <repo root> <folder of the SVGs> <folder of the .puml of components.py>
"""

# %%
# Imports
import os
import re
import sys
from pathlib import Path

# %%
# Constants
SYSTEM = Path("docs/3_architecture/System_architecture")
SOURCES = Path("docs/3_architecture/System_architecture/render/api/diagrams")
# A link as PlantUML writes it, in href, xlink:href, title and xlink:title
LINK = re.compile(r'(?<==")((?:API[-_]|C2_Container_API)[\w-]*)\.svg(?=")')


# %%
# Placing

def relink(text, view, path_of):
    """
    Turn the links of one diagram into paths between folders.

    Parameters
    ----------
    text : str
        SVG file.
    view : str
        Name of the diagram.
    path_of : callable
        place.py path_of.

    Returns
    -------
    text : str
        The SVG with relative links.

    Examples
    --------
    >>> relink('<a href="API_BT.svg">', "API-etl", lambda v: {"API-etl": "C3/etl/API-etl", "API_BT": "C2/API_BT"}[v])
    '<a href="../../C2/API_BT.svg">'
    """
    folder = os.path.dirname(path_of(view))
    return LINK.sub(lambda m: os.path.relpath(path_of(m[1]), folder) + ".svg", text)


def main():
    """
    Place every diagram; stops if System_architecture/ keeps an API diagram that has no source any more.
    """
    root, rendered, generated = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
    sys.path.insert(0, str(root / SYSTEM / "render"))
    from place import path_of

    views = sorted(p.stem for folder in (root / SOURCES, generated) for p in folder.glob("*.puml"))
    placed = set()
    for view in views:
        target = root / SYSTEM / f"{path_of(view)}.svg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(relink((rendered / f"{view}.svg").read_text(encoding="utf-8"), view, path_of), encoding="utf-8")
        placed.add(target)
    left = [str(p.relative_to(root)) for p in (root / SYSTEM).rglob("*API*.svg") if p not in placed]
    if left:
        sys.exit("这些图没有源文件，先删掉：\n" + "\n".join(left))
    print(f"placed {len(views)} API diagrams in {SYSTEM}")


# %%
# Command Line
if __name__ == "__main__":
    main()
