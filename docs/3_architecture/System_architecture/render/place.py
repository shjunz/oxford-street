"""
place.py - Path of a rendered view, relative to docs/3_architecture/System_architecture/.

C1 sits in System_architecture/ itself, the full C2 in C2_Container/, each task workflow (Workflow_<scene>) and its
own C2 (C2_<scene>) together in C2_Container/9_Workflows/<group>/<scene folder>/ (steps.py SCENE_FOLDERS), every C3 in
C3_Component/, every C4 in C4_Code/. The file name is the view key, except the full C2 (key C2-containers), saved as
C2_Container.svg. Run by `make diagrams` for each SVG it copies.

    uv run --no-project python docs/3_architecture/System_architecture/render/place.py <view>
"""

# %%
# Imports
import sys

from steps import SCENE_FOLDERS

# %%
# Folders
C2_FOLDER = "C2_Container/"
WORKFLOW_FOLDER = C2_FOLDER + "9_Workflows/"


def path_of(view: str) -> str:
    """
    Path of one view without its extension.

    Parameters
    ----------
    view : str
        View key, e.g. "C1-context", "C2_RB", "Workflow_RB", "C3-etl", "C4-live".

    Returns
    -------
    path : str
        Path relative to docs/3_architecture/System_architecture/, e.g. "C3_Component/C3-etl".

    Raises
    ------
    SystemExit
        If the view key has no folder.
    """
    if view.startswith("C1-"):
        return view
    if view == "C2-containers":
        return C2_FOLDER + "C2_Container"
    for prefix in ("C2_", "Workflow_"):
        if view.startswith(prefix) and view[len(prefix):] in SCENE_FOLDERS:
            return WORKFLOW_FOLDER + SCENE_FOLDERS[view[len(prefix):]] + "/" + view
    if view.startswith("C3-"):
        return "C3_Component/" + view
    if view.startswith("C4-"):
        return "C4_Code/" + view
    sys.exit(f"place.py: 不知道 {view} 放在哪个文件夹")


if __name__ == "__main__":
    print(path_of(sys.argv[1]))
