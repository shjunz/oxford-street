"""
owners.py - Owner role of every C3 component, whom to contact after a change, and the generated tables in the module READMEs.

workspace.dsl tags each component with one "Owner-<role>" (the role that is responsible for the file: a pull request of
anyone else that changes it needs this role's approval, .github/scripts/role_scope.py) and any number of "Collab-<role>"
(roles that use its results). compact-labels.py draws the owner on the C3 box.

Whom to contact when a file's rules, output fields or functions change (contacts) = the Collab tags plus the owners of the
files that import it. Ops is added from the tags only: it approves every pull request, so it sees a changed interface anyway.

This script writes, between the markers below, one table per module README. Run as a script (by `make diagrams`) it stops
with an error when a component has no owner or two, a tag names an unknown role, or a README has lost its markers. The roles
are listed in docs/2_Core_Entity/Role_Entity/roles.csv, one row each.

    uv run --no-project python docs/3_architecture/System_architecture/render/owners.py <repo root>
"""

# %%
# Imports
import ast
import csv
import re
import sys
from pathlib import Path

# %%
# Roles

# Role table: one row per role, in the order the READMEs list them
ROLES_CSV = Path(__file__).resolve().parents[3] / "2_Core_Entity" / "Role_Entity" / "roles.csv"
with open(ROLES_CSV, encoding="utf-8") as f:
    # Role key in the tags -> (name in the READMEs, short name on the C3 box)
    ROLES = {row["tag 代码"]: (row["岗位"], row["C3 简称"]) for row in csv.DictReader(f)}
OWNER = "Owner-"
COLLAB = "Collab-"

# Role that approves every pull request
REVIEWER = "Ops"

# Code status tags -> text in the README tables; no tag = implemented
CODE_STATUS = {"TBD": "待确认", "Planned": "计划", "Partial": "部分实现"}

# Container id in workspace.dsl -> its README, relative to the repository root
READMES = {
    "strategy": "strategy/README.md",
    "etl": "src/oxs/etl/README.md",
    "simulation": "src/oxs/simulation/README.md",
    "live": "src/oxs/live/README.md",
    "preTradeRisk": "src/oxs/risk/pre_trade/README.md",
    "postTradeRisk": "src/oxs/risk/post_trade/README.md",
    "execution": "src/oxs/execution/README.md",
    "research": "src/oxs/research/README.md",
    "hypothesis": "src/oxs/agent_hypothesis/README.md",
    "fund": "src/oxs/fund/README.md",
    "runtime": "src/oxs/runtime/README.md",
    "strategyLoader": "src/oxs/strategy_loader/README.md",
    "brokerInterface": "src/oxs/broker_interface/README.md",
}
START = "<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->"
END = "<!-- component-owners:end -->"

# %%
# Workspace Parsing

# "!element id {", "group "name" {", "id = component "name" ...", "tags "a" "b""
_ELEMENT = re.compile(r'^\s*!element (\w+) \{')
_GROUP = re.compile(r'^\s*group "([^"]+)" \{')
_COMPONENT = re.compile(r'^\s*(\w+) = component "([^"]+)"')
_TAGS = re.compile(r'^\s*tags (.*)$')


def parse_components(dsl):
    """
    Components of workspace.dsl with their container, C3 group and tags.

    Parameters
    ----------
    dsl : str
        Text of workspace.dsl.

    Returns
    -------
    components : dict
        Component id -> {"container", "group", "name", "text", "order", "tags"}, in declaration order; "text" is
        its description, "order" is the
        position of the component's group in its container, so components added later to a group sort with it.
    """
    components, groups, stack = {}, {}, []
    for line in dsl.splitlines():
        element, group = _ELEMENT.match(line), _GROUP.match(line)
        component, tags = _COMPONENT.match(line), _TAGS.match(line)
        if element:
            stack.append(("element", element.group(1)))
        elif group:
            stack.append(("group", group.group(1)))
        elif component:
            container = next((v for k, v in reversed(stack) if k == "element"), None)
            name = next((v for k, v in reversed(stack) if k == "group"), "")
            order = groups.setdefault(container, {}).setdefault(name, len(groups[container]))
            # The 4th quoted argument holds the tags given in the declaration ("name" "description" "tech" "tags")
            args = re.findall(r'"((?:[^"\\]|\\.)*)"', line)
            inline = {t.strip() for t in args[3].split(",")} if len(args) > 3 else set()
            components[component.group(1)] = {"container": container, "group": name,
                                              "name": component.group(2), "text": args[1].replace("\\n", ""),
                                              "order": order, "tags": inline}
        elif tags and stack and stack[-1][0] == "element" and stack[-1][1] in components:
            components[stack[-1][1]]["tags"] |= set(re.findall(r'"([^"]+)"', tags.group(1)))
        elif line.strip().endswith("{"):
            stack.append(("other", None))
        if line.strip() == "}" and stack:
            stack.pop()
    return components


def owner_of(tags):
    """
    Role keys of the owner tags of a component.

    Parameters
    ----------
    tags : set of str
        Tags of the component.

    Returns
    -------
    owners : list of str
        Role keys after "Owner-", sorted.
    """
    return sorted(t[len(OWNER):] for t in tags if t.startswith(OWNER))


def collaborators_of(tags):
    """
    Role keys of the collaborator tags of a component, in ROLES order.

    Parameters
    ----------
    tags : set of str
        Tags of the component.

    Returns
    -------
    collaborators : list of str
        Role keys after "Collab-".
    """
    keys = {t[len(COLLAB):] for t in tags if t.startswith(COLLAB)}
    return [k for k in ROLES if k in keys] + sorted(keys - set(ROLES))


# %%
# Contacts

def path_of(component):
    """
    File of a component.

    Parameters
    ----------
    component : dict
        One item of parse_components.

    Returns
    -------
    path : str
        Path from the repository root; the files of a strategy package as "strategy/*/<file>".
    """
    folder = str(Path(READMES[component["container"]]).parent)
    return f"{folder}/*/{component['name']}" if folder == "strategy" else f"{folder}/{component['name']}"


def imported_names(tree):
    """
    Dotted names a Python file imports, and the attributes it reads from them.

    Parameters
    ----------
    tree : ast.Module
        Parsed file.

    Returns
    -------
    names : set of str
        Dotted names.

    Examples
    --------
    >>> sorted(imported_names(ast.parse("from oxs import risk\\nrisk.margin(1)")))
    ['oxs.risk', 'oxs.risk.margin']
    """
    names, local = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            local |= {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
    names |= set(local.values())
    return names | {f"{local[node.value.id]}.{node.attr}" for node in ast.walk(tree) if isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name) and node.value.id in local}


def importers(root):
    """
    Files that import each file of src/.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    found : dict
        Path of the imported file -> set of paths of the importing files, strategy packages as "strategy/*/<file>". A name
        that a package passes on counts for the file it comes from.
    """
    files = {file.relative_to(root).as_posix(): ast.parse(file.read_text(encoding="utf-8"))
             for pattern in ("src/oxs/**/*.py", "strategy/*/*.py") for file in sorted(root.glob(pattern))}
    modules = {path.removeprefix("src/").removesuffix(".py").replace("/", "."): path for path in files if path.startswith("src/")}
    exports = {}
    for name, path in modules.items():
        if name.endswith(".__init__"):
            package = name.removesuffix(".__init__")
            exports |= {f"{package}.{alias.asname or alias.name}": f"{node.module}.{alias.name}" for node in ast.walk(files[path])
                        if isinstance(node, ast.ImportFrom) and node.module and not node.level for alias in node.names}

    def source(name):
        for _ in range(5):  # a name can be passed on by several packages
            name = exports.get(name, name)
        while name and name not in modules:
            name = name.rpartition(".")[0]
        return modules.get(name)

    found = {}
    for path, tree in files.items():
        if not path.endswith("__init__.py"):
            user = f"strategy/*/{Path(path).name}" if path.startswith("strategy/") else path
            for used in {source(name) for name in imported_names(tree)} - {None, path}:
                found.setdefault(used, set()).add(user)
    return found


def contacts(components, root):
    """
    Roles to contact after changing the rules, output fields or functions of each component.

    Parameters
    ----------
    components : dict
        Output of parse_components.
    root : Path
        Repository root.

    Returns
    -------
    found : dict
        Component id -> list of role keys in ROLES order, without the owner.
    """
    owner = {path_of(c): owner_of(c["tags"])[0] for c in components.values()}
    users, found = importers(root), {}
    for cid, c in components.items():
        path = path_of(c)
        keys = {owner[user] for user in users.get(path, ()) if user in owner} - {REVIEWER} | set(collaborators_of(c["tags"]))
        found[cid] = [key for key in ROLES if key in keys - {owner[path], "TBD"}]
    return found


# %%
# Checks and Tables

# Problems with the owner tags
def check(components, root):
    """
    Problems with the owner tags and the README markers.

    Parameters
    ----------
    components : dict
        Output of parse_components.
    root : Path
        Repository root.

    Returns
    -------
    errors : list of str
        One line per problem, empty if none.
    """
    errors = []
    for cid, c in components.items():
        owners = owner_of(c["tags"])
        if len(owners) != 1:
            errors.append(f"workspace.dsl: {cid}（{c['name']}）要有且只有一个 {OWNER}<岗位> tag，现在是 {owners}")
        for key in owners + collaborators_of(c["tags"]):
            if key not in ROLES:
                errors.append(f"workspace.dsl: {cid} 的岗位 {key} 不在 Core_Entity/Role_Entity/roles.csv 里")
        if c["container"] not in READMES:
            errors.append(f"workspace.dsl: {cid} 所在的 {c['container']} 没有 README（owners.py 的 READMES）")
    for path in READMES.values():
        text = (root / path).read_text(encoding="utf-8")
        if text.count(START) != 1 or text.count(END) != 1:
            errors.append(f"{path}: 要有一对 component-owners 标记")
    return errors


# Status text of a component
def status_of(tags):
    """
    Code status of a component as written in the README tables.

    Parameters
    ----------
    tags : set of str
        Tags of the component.

    Returns
    -------
    status : str
        待确认, 计划, 部分实现 or 已实现.
    """
    return next((text for tag, text in CODE_STATUS.items() if tag in tags), "已实现")


# Markdown table of one container
def owner_table(components, container, tell):
    """
    README table of the components of one container, in C3 group order.

    Parameters
    ----------
    components : dict
        Output of parse_components.
    container : str
        Container id in workspace.dsl.
    tell : dict
        Output of contacts.

    Returns
    -------
    table : str
        Markdown table, one row per component.
    """
    rows = sorted(((cid, c) for cid, c in components.items() if c["container"] == container), key=lambda item: item[1]["order"])
    lines = ["| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |", "| --- | --- | --- | --- | --- |"]
    for cid, c in rows:
        owner = "、".join(ROLES.get(k, (k,))[0] for k in owner_of(c["tags"]))
        others = "、".join(ROLES[k][0] for k in tell[cid]) or "—"
        # A file name is code; a planned box is named by what it will do
        name = f"`{c['name']}`" if re.search(r"\.\w+$", c["name"]) else c["name"]
        lines.append(f"| {c['group'] or '—'} | {status_of(c['tags'])} | {owner} | {others} | {name} |")
    return "\n".join(lines)


# Rewrite the table between the markers of every README
def write_tables(components, root):
    """
    Replace the text between the markers of each module README with its generated table.

    Parameters
    ----------
    components : dict
        Output of parse_components.
    root : Path
        Repository root.

    Returns
    -------
    changed : list of str
        READMEs whose table changed.
    """
    changed, tell = [], contacts(components, root)
    for container, path in READMES.items():
        file = root / path
        text = file.read_text(encoding="utf-8")
        head, rest = text.split(START, 1)
        _, tail = rest.split(END, 1)
        new = f"{head}{START}\n{owner_table(components, container, tell)}\n{END}{tail}"
        if new != text:
            file.write_text(new, encoding="utf-8")
            changed.append(path)
    return changed

# %%
# Command Line
if __name__ == "__main__":
    repo = Path(sys.argv[1])
    found = parse_components((repo / "docs/3_architecture/System_architecture/render/workspace.dsl").read_text(encoding="utf-8"))
    problems = check(found, repo)
    if problems:
        sys.exit("component 的负责岗位有问题：\n" + "\n".join(problems))
    for path in write_tables(found, repo):
        print(f"owners: {path} 的 component 表已更新")
    print(f"owners: {len(found)} 个 component 都有负责岗位")
