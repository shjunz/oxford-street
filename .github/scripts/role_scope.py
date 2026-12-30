"""
role_scope.py - Commit status "role-scope" of a pull request: every changed file must belong to a role of the author, or
the person who holds the role it belongs to has approved the pull request.

Who holds a role is read from docs/2_Core_Entity/Role_Entity/roles.csv, which role a code file belongs to from the
"Owner-<role>" tags of workspace.dsl (owners.py). What has no tag:

    tests/unit_test/<module>/test_x.py      the role of src/oxs/<module>/x.py
    docs/5_CICD/<role>/next_update/         the roles of that folder
    other tests, other docs, *.md           nobody: anyone may change them, since every change updates them
    everything else                         Developer: infra/, .github/, .claude/, Makefile, files of src/ without a tag

An approval counts for the commit it was given for, so new commits need a new one. Run by .github/workflows/role-scope.yml
from the checked-out base branch, so no code of the pull request runs. It stops mistakes, not intent: whoever can push a
branch can also push a workflow that writes this status, which then shows up in the pull request.
Needs GITHUB_TOKEN, GITHUB_REPOSITORY and GITHUB_EVENT_PATH; only the standard library.
"""

# %%
# Imports
import csv
import importlib.util
import json
import os
import sys
import urllib.request
from pathlib import Path, PurePosixPath

# %%
# Constants

ROOT = Path(__file__).resolve().parents[2]
ROLES = "docs/2_Core_Entity/Role_Entity/roles.csv"
WORKSPACE = "docs/3_architecture/System_architecture/render/workspace.dsl"
OWNERS = "docs/3_architecture/System_architecture/render/owners.py"
CICD = "docs/5_CICD/"

CONTEXT = "role-scope"
API = "https://api.github.com"

# Role of the code that has no owner of its own, and text of a GitHub user name that is not known yet
DEFAULT, UNKNOWN = "Developer", "待填"

# Files that decide who owns what: not free to change like the rest of docs/
GUARDED = (ROLES, WORKSPACE, OWNERS)


# %%
# Registries

def read_roles(root):
    """
    Rows of roles.csv that a person holds.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    roles : dict
        Role key -> row of roles.csv.
    """
    with open(root / ROLES, encoding="utf-8") as f:
        return {row["tag 代码"]: row for row in csv.DictReader(f) if row["负责人"]}


def read_owners(root):
    """
    Role of every code file that workspace.dsl names.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    owners : dict
        Path from the repository root -> role key; the files of a strategy package as "strategy/*/<file>".
    """
    spec = importlib.util.spec_from_file_location("owners", root / OWNERS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    owners = {}
    for c in module.parse_components((root / WORKSPACE).read_text(encoding="utf-8")).values():
        folder = PurePosixPath(module.READMES[c["container"]]).parent
        folder = folder / "*" if str(folder) == "strategy" else folder
        owners[str(folder / c["name"])] = module.owner_of(c["tags"])[0]
    return owners


# %%
# Rules

def roles_of(path, owners, roles):
    """
    Roles a file belongs to.

    Parameters
    ----------
    path : str
        Path from the repository root.
    owners : dict
        Output of read_owners.
    roles : dict
        Output of read_roles.

    Returns
    -------
    keys : set of str
        Role keys, any of them is enough; empty if anyone may change the file.

    Examples
    --------
    >>> owners = {"src/oxs/risk/pre_trade/order_limits.py": "Risk", "strategy/*/weights.py": "PM", "src/oxs/etl/x.py": "TBD"}
    >>> roles = {"Risk": {"文件夹": "3_Risk"}, "PM": {"文件夹": "2_PM"}, "Developer": {"文件夹": "5_Ops"}}
    >>> for path in ["src/oxs/risk/pre_trade/order_limits.py", "tests/unit_test/risk/pre_trade/test_order_limits.py",
    ...              "strategy/new/weights.py", "src/oxs/etl/x.py", "infra/app.py", ".claude/rules/doc-style.md",
    ...              "docs/5_CICD/3_Risk/next_update/next_update.md", "docs/5_CICD/3_Risk/owner.svg", "src/oxs/etl/README.md",
    ...              "tests/fakes.py", ROLES]:
    ...     print(sorted(roles_of(path, owners, roles)))
    ['Risk']
    ['Risk']
    ['PM']
    ['Developer']
    ['Developer']
    ['Developer']
    ['Risk']
    []
    []
    []
    ['Developer']
    """
    parts = PurePosixPath(path).parts
    if path.startswith("tests/unit_test/"):
        path = "/".join(("src/oxs", *parts[2:-1], parts[-1].removeprefix("test_")))
        return {owners[path]} & set(roles) if path in owners else set()
    if path.startswith(CICD) and len(parts) > 3 and parts[3] == "next_update":
        return {key for key, row in roles.items() if row["文件夹"] == parts[2]}
    if path.startswith("strategy/") and len(parts) == 3:
        path = f"strategy/*/{parts[2]}"
    if path in owners:
        return {owners[path]} if owners[path] in roles else {DEFAULT}
    if path not in GUARDED and not path.startswith((".claude/", ".github/")) \
            and (path.startswith(("tests/", "docs/")) or path.endswith(".md")):
        return set()
    return {DEFAULT}


def check(paths, author, approvers, owners, roles):
    """
    Files of a pull request that still need the approval of their role.

    Parameters
    ----------
    paths : list of str
        Changed files.
    author : str
        GitHub user name of the author.
    approvers : set of str
        GitHub user names that approved the last commit.
    owners, roles : dict
        Output of read_owners and read_roles.

    Returns
    -------
    missing : dict
        Role key -> files. Empty if the pull request may be merged.

    Examples
    --------
    >>> owners = {"src/oxs/risk/pre_trade/order_limits.py": "Risk", "src/oxs/research/factor/operators.py": "Researcher"}
    >>> roles = {"Risk": {"文件夹": "3_Risk", "GitHub 用户名": "gg"}, "Researcher": {"文件夹": "1_Researcher", "GitHub 用户名": "ZZ"},
    ...          "Developer": {"文件夹": "5_Ops", "GitHub 用户名": "ll"}}
    >>> check(["src/oxs/research/factor/operators.py", "README.md"], "zz", set(), owners, roles)
    {}
    >>> check(["src/oxs/risk/pre_trade/order_limits.py"], "zz", {"ll"}, owners, roles)
    {'Risk': ['src/oxs/risk/pre_trade/order_limits.py']}
    >>> check(["src/oxs/risk/pre_trade/order_limits.py"], "zz", {"GG"}, owners, roles)
    {}
    """
    allowed = {name.lower() for name in approvers | {author}} - {UNKNOWN}
    missing = {}
    for path in paths:
        keys = roles_of(path, owners, roles)
        if keys and not any(roles[key]["GitHub 用户名"].lower() in allowed for key in keys):
            missing.setdefault(sorted(keys)[0], []).append(path)
    return missing


def approvals(reviews, head):
    """
    Users whose last verdict approves the last commit.

    Parameters
    ----------
    reviews : list of dict
        Reviews of the GitHub API, oldest first.
    head : str
        Sha of the last commit.

    Returns
    -------
    names : set of str
        GitHub user names.

    Examples
    --------
    >>> def review(name, state, sha="new"):
    ...     return {"user": {"login": name}, "state": state, "commit_id": sha}
    >>> sorted(approvals([review("a", "APPROVED"), review("a", "COMMENTED"), review("b", "APPROVED", "old"),
    ...                   review("c", "APPROVED"), review("c", "CHANGES_REQUESTED")], "new"))
    ['a']
    """
    last = {r["user"]["login"]: r for r in reviews if r["user"] and r["state"] != "COMMENTED"}
    return {name for name, r in last.items() if r["state"] == "APPROVED" and r["commit_id"] == head}


# %%
# GitHub

# One request to the GitHub API, answered as JSON
def request(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    with urllib.request.urlopen(urllib.request.Request(f"{API}/{path}", data=data, headers=headers), timeout=30) as answer:
        return json.load(answer)


# Every item of a list that comes in pages
def pages(path):
    items, page = [], 1
    while found := request(f"{path}?per_page=100&page={page}"):
        items += found
        page += 1
    return items


# %%
# Command Line

def main():
    """
    Check the pull request of the event and write its commit status.

    Returns
    -------
    code : int
        0 once the status is written, whatever it says: the status blocks the merge, not this run.
    """
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pull, repository = event["pull_request"], os.environ["GITHUB_REPOSITORY"]
    head, url = pull["head"]["sha"], f"repos/{repository}/pulls/{pull['number']}"
    files = pages(f"{url}/files")
    # A renamed file also leaves its old place
    paths = sorted({f["filename"] for f in files} | {f["previous_filename"] for f in files if "previous_filename" in f})
    roles = read_roles(ROOT)
    missing = check(paths, pull["user"]["login"], approvals(pages(f"{url}/reviews"), head), read_owners(ROOT), roles)
    # The API lists at most 3000 files
    complete = len(files) == pull.get("changed_files", len(files))

    lines = []
    for key, found in missing.items():
        row = roles[key]
        name = f"@{row['GitHub 用户名']}" if row["GitHub 用户名"] != UNKNOWN else f"{row['负责人']}（roles.csv 里还没填 GitHub 用户名）"
        lines += [f"- **{row['岗位']}**：要 {name} 批准", *(f"  - `{path}`" for path in found)]
    if not complete:
        lines.append("- 改动的文件太多，GitHub 没有全部列出，请拆成几个 PR")
    text = "\n".join(lines) or "改动都在作者的职责范围内，或者负责的岗位已经批准。"
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(summary).write_text(f"## 岗位职责范围\n\n{text}\n", encoding="utf-8")

    short = f"要批准：{'、'.join(roles[key]['岗位'] for key in missing)}" if missing else "在职责范围内，或已批准"
    request(f"repos/{repository}/statuses/{head}",
            {"state": "failure" if lines else "success", "context": CONTEXT,
             "description": short if complete else "改动的文件太多，请拆成几个 PR",
             "target_url": f"https://github.com/{repository}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
