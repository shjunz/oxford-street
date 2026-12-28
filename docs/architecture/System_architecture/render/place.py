"""
place.py - Folder of a rendered view, relative to docs/architecture/System_architecture/.

C1 sits in System_architecture/ itself, the full C2 in C2_Container/, each task workflow (Workflow_<scene>) and its
own C2 (C2_<scene>) together in C2_Container/<scene folder>/ (steps.py SCENE_FOLDERS), every C3 in C3_Component/, every
C4 in C4_Code/, and the deployment view in docs/architecture/Infra_architecture/ as I0. Run by `make diagrams` for each SVG it copies.

    uv run --no-project python docs/architecture/System_architecture/render/place.py <view>
"""

# %%
# Imports
import sys

from steps import SCENE_FOLDERS

# %%
# Folders
C2_FOLDER = "C2_Container/"


def folder_of(view: str) -> str:
    """
    Folder of one view, ending in "/" unless it is System_architecture/ itself.

    Parameters
    ----------
    view : str
        View key, e.g. "C1-context", "C2_RB", "Workflow_RB", "C3-etl", "C4-live", "I0-deployment-ibkr".

    Returns
    -------
    folder : str
        Folder relative to docs/architecture/System_architecture/; "" for C1.

    Raises
    ------
    SystemExit
        If the view key has no folder.
    """
    if view.startswith("C1-"):
        return ""
    if view.startswith("C2-"):
        return C2_FOLDER
    for prefix in ("C2_", "Workflow_"):
        if view.startswith(prefix) and view[len(prefix):] in SCENE_FOLDERS:
            return C2_FOLDER + SCENE_FOLDERS[view[len(prefix):]] + "/"
    if view.startswith("C3-"):
        return "C3_Component/"
    if view.startswith("C4-"):
        return "C4_Code/"
    if view.startswith("I0-"):
        return "../Infra_architecture/"
    sys.exit(f"place.py: 不知道 {view} 放在哪个文件夹")


if __name__ == "__main__":
    print(folder_of(sys.argv[1]))
