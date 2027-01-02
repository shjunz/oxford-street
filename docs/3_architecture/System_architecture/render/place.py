"""
place.py - Path of a rendered view, relative to docs/3_architecture/System_architecture/.

C1 sits in System_architecture/ itself, the two full C2s in C2_Container/: the data flow (key C2-containers, saved as
C2_Container_Dataflow.svg) and the interfaces (C2_Container_API). Each task workflow (Workflow_<scene>), its own C2
(C2_<scene>) and its sequence diagrams (API_<scene>, API_<scene>_<n>_<part>) are together in
C2_Container/9_Workflows/<group>/<scene folder>/ (steps.py SCENE_FOLDERS); API_TK, shared by every AWS task, is in 3_AWS/. Each container has a folder in C3_Component/
with its C3 (C3-<container>) and its interfaces (API-<container>). Every C4 is in C4_Code/.
The file name is the view key, except the data flow C2. Run by `make diagrams` for each SVG it copies; `make
api-diagrams` places the API diagrams, whose sources are in render/api/diagrams/ or drawn from the code by render/api/components.py, with place-svgs.py.

    uv run --no-project python docs/3_architecture/System_architecture/render/place.py <view>
"""

# %%
# Imports
import re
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
        View key, e.g. "C1-context", "C2_RB", "Workflow_RB", "API_RB_5_orders", "C3-etl", "API-etl", "C4-live".

    Returns
    -------
    path : str
        Path relative to docs/3_architecture/System_architecture/, e.g. "C3_Component/etl/C3-etl".

    Raises
    ------
    SystemExit
        If the view key has no folder.

    Examples
    --------
    >>> path_of("API_RB_5_orders")
    'C2_Container/9_Workflows/3_AWS/RB_Rebalance/API_RB_5_orders'
    >>> path_of("API-etl")
    'C3_Component/etl/API-etl'
    """
    if view.startswith("C1-"):
        return view
    if view == "C2-containers":
        return C2_FOLDER + "C2_Container_Dataflow"
    if view == "C2_Container_API":
        return C2_FOLDER + view
    # The start and end every AWS task shares (TK steps) belong to no single workflow
    if view == "API_TK":
        return WORKFLOW_FOLDER + "3_AWS/API_TK"
    # Parts of a sequence diagram are numbered after the scene: API_RB_5_orders
    scene = re.fullmatch(r"(?:(?:C2|Workflow)_([A-Z]{2})|API_([A-Z]{2})(?:_\d_\w+)?)", view)
    if scene and (scene[1] or scene[2]) in SCENE_FOLDERS:
        return f"{WORKFLOW_FOLDER}{SCENE_FOLDERS[scene[1] or scene[2]]}/{view}"
    container = re.fullmatch(r"(?:C3|API)-(.+)", view)
    if container:
        return f"C3_Component/{container[1]}/{view}"
    if view.startswith("C4-"):
        return "C4_Code/" + view
    sys.exit(f"place.py: 不知道 {view} 放在哪个文件夹")


if __name__ == "__main__":
    print(path_of(sys.argv[1]))
