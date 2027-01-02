"""
interfaces.py - Write interface-catalogue.md, and check the sequence diagrams of diagrams/ against the code.

The C3 diagrams API-<container> need no check: components.py draws them from the code. Their calls are used here to
list every caller of an interface and to index the interfaces by diagram.

interfaces.csv lists the interfaces by hand: a stable id, where the function is, its protocol, mode and what happens
on an error. Everything the code or the diagrams already say is read from there instead: inputs, outputs and
exceptions from the docstring, callers from the code, steps from the arrows of the diagrams. An interface outside our code
(EXTERNAL) has no docstring, so its inputs, outputs and steps are written in the csv. Run by `make api-diagrams`:

    uv run --no-project python docs/3_architecture/System_architecture/render/api/interfaces.py <repo root>

It stops with an error when:
    1. a row names a file, function or step that does not exist, or an id twice
    2. an arrow of a diagram names a function that is not in the catalogue, or not in the program it points to
    3. the program at the start of an arrow has no code that calls the function
    4. a row is in no diagram, or a diagram links to a file that does not exist
"""

# %%
# Imports
import ast
import csv
import importlib.util
import re
import sys
from collections import defaultdict
from pathlib import Path

import catalogue
import components

# %%
# Constants

API = Path("docs/3_architecture/System_architecture/render/api")
C4_RENDER = Path("docs/3_architecture/System_architecture/render")
# The overview of all interfaces is a component diagram, without arrows to check
OVERVIEW = "C2_Container_API"
OUT = API / "interface-catalogue.md"

# Group of an id (IF-<group>-NN) -> heading, in the order of the catalogue
GROUPS = {
    "RUN": "任务运行与存储", "LIVE": "实盘交易", "SIM": "仿真交易", "LOAD": "策略加载", "STR": "策略包", "ETL": "数据ETL",
    "RISK": "风控", "EXE": "订单生成与提交", "BRK": "券商接口", "HYP": "经济假设", "FUND": "基金",
    "SCH": "EventBridge Scheduler、ECS", "SSM": "SSM Parameter Store", "IBKR": "IBKR", "S3": "S3",
    "CW": "CloudWatch Logs", "BED": "Amazon Bedrock", "FED": "Fed 网站",
}
EXTERNAL = {"SCH", "SSM", "IBKR", "S3", "CW", "BED", "FED"}

# Participant of the diagrams (common/style.iuml, or declared in the diagram) -> container name, its files.
# The first matching file decides, so the brokers are listed apart from the rest of live/
LIVE = ["src/oxs/live/workflow/", "src/oxs/live/shared.py", "src/oxs/live/deployments.py", "src/oxs/live/operations.py",
        "src/oxs/live/__main__.py", "src/oxs/live/backtest_returns.py", "src/oxs/live/simulation_results.py"]
ALIASES = {
    "TASK": ("任务运行与存储", ["src/oxs/runtime/"]),
    "LIVE": ("实盘交易", LIVE),
    "SIM": ("仿真交易", ["src/oxs/simulation/"]),
    "LOAD": ("策略加载", ["src/oxs/strategy_loader/"]),
    "STR": ("策略包", ["strategy/strategy_template/"]),
    "ETL": ("数据ETL", ["src/oxs/etl/"]),
    "EXT": ("数据ETL", ["src/oxs/etl/extraction/"]),
    "TRF": ("数据ETL", ["src/oxs/etl/transform/", "src/oxs/etl/unify.py"]),
    "GLD": ("数据ETL", ["src/oxs/etl/gold.py"]),
    "FEA": ("数据ETL", ["src/oxs/etl/feature.py"]),
    "RISK": ("风控", ["src/oxs/risk/"]),
    "EXE": ("订单生成与提交", ["src/oxs/execution/"]),
    "BRK": ("券商接口的实现", ["src/oxs/live/brokers/"]),
    "HYP": ("经济假设", ["src/oxs/agent_hypothesis/"]),
    "LLM": ("经济假设", ["src/oxs/agent_hypothesis/common/llm.py"]),
    "TEAM": ("经济假设", ["src/oxs/agent_hypothesis/engines/graph.py", "src/oxs/agent_hypothesis/agents/"]),
    "CHAT": ("经济假设", ["src/oxs/agent_hypothesis/agents/", "src/oxs/agent_hypothesis/common/chat_agent.py"]),
    "DESK": ("经济假设", ["src/oxs/agent_hypothesis/common/desk.py"]),
    "FUND": ("基金", ["src/oxs/fund/"]),
    "WF": ("workflow 的代码", ["src/oxs/live/workflow/", "src/oxs/simulation/workflow/", "src/oxs/etl/",
                            "src/oxs/agent_hypothesis/workflow_hy.py"]),
}
# Systems outside the process -> group of their ids: an arrow to them names the function of the caller, or of runtime/, that reaches them
SYSTEMS = {"S3": "S3", "IB": "IBKR", "FED": "FED", "CW": "CW", "BED": "BED", "SSM": "SSM", "SCH": "SCH"}
# Who starts a command: the code that calls the function is then the command line of the container itself
STARTERS = {"OPS", "RPM", "TASK"}
# Written like a call but not a function of ours: the closure run_task receives
NOT_FUNCTIONS = {"run"}

ARROW = re.compile(r"^\s*(\w+)\s+(<?-+(?:\[[^\]]*\])?-*>*)\s+(\w+)\s*:\s*(.*)$")
CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\(")
LINK = re.compile(r"\[\[([^\s\]]+)")

HEAD = """# 接口目录

本文由 `make api-diagrams` 生成，不手改。它列出图上两个程序之间的接口。接口编号 `IF-<被调用方>-<序号>` 固定，不重复使用。

怎么看：

- **输入、输出**：名字和类型摘自代码的 docstring。
- **出错**：只写专门的处理。写“—”的没有专门处理：抛出的异常一直传到命令的最外层，在 AWS 上运行的任务以 2 结束。数字是 exit code。
- **执行方式**：没有特别写的都是同步，函数返回后调用方才继续。
- **调用方**：代码里调用它的全部文件；签名和导入关系见 [internal-functions.md](internal-functions.md)。
- **步骤**：编号的意思见 [workflow_registry.md](../../../../2_Core_Entity/Workflow_Entity/workflow_registry.md)。

最后一节按图列出接口编号。
"""

COLUMNS = "| 编号 | 步骤 | 调用方 | 被调用方 | 接口 | 输入 | 输出 | 协议 | 执行方式 | 出错 | 代码 |\n" + "| --- " * 11 + "|\n"


# %%
# Reading

def load_script(root, name):
    """
    Import a script of the C4 render folder; code-diagrams.py has a name that is not a module name.

    Parameters
    ----------
    root : Path
        Repository root.
    name : str
        File name without .py.

    Returns
    -------
    module : module
        The loaded script.
    """
    sys.path.insert(0, str(root / C4_RENDER))
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), root / C4_RENDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_node(path, symbol):
    """
    Syntax tree of one function or method.

    Parameters
    ----------
    path : Path
        Python file.
    symbol : str
        "function" or "Class.method".

    Returns
    -------
    node : ast.AST or None
        None when the file does not define it.
    """
    node = ast.parse(path.read_text(encoding="utf-8"))
    for part in symbol.split("."):
        node = next((n for n in node.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == part), None)
        if node is None:
            return None
    return node


def files_of(root, alias):
    """
    Python files of one participant.

    Parameters
    ----------
    root : Path
        Repository root.
    alias : str
        Key of ALIASES.

    Returns
    -------
    files : list of Path
        Sorted, without __init__.py unless it is the only place, as in live/brokers/.
    """
    files = []
    for prefix in ALIASES[alias][1]:
        path = root / prefix
        files += sorted(path.rglob("*.py")) if path.is_dir() else [path]
    return files


def container_of(source):
    """
    Container a file belongs to.

    Parameters
    ----------
    source : str
        Path inside the repository.

    Returns
    -------
    name : str
        First match in ALIASES; "AWS" for infra/, whose calls AWS makes.

    Examples
    --------
    >>> container_of("src/oxs/risk/pre_trade/order_limits.py")
    '风控'
    """
    return next((name for name, prefixes in ALIASES.values() if source.startswith(tuple(prefixes))), "AWS")


def calls(path, source, symbol):
    """
    Whether a file calls a function, or hands it over by name: wrapper(f), def g(get=f).

    Parameters
    ----------
    path : Path
        Python file that may be the caller.
    source, symbol : str
        File and "function" or "Class.method" of a catalogue row.

    Returns
    -------
    found : bool
        A method counts when any object calls it, x.method(). A function must come from its own file: imported or
        defined under its name, or used through its module or package, storage.save, risk.risk_weights.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    function, method = symbol.split(".")[-1], "." in symbol
    modules = {*Path(source).parent.parts, Path(source).stem}
    local = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names if a.name == function}
    local |= {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function}
    for node in ast.walk(tree):
        items = []
        if isinstance(node, ast.Call):
            items = [node.func] if method else [node.func, *node.args, *(k.value for k in node.keywords)]
        elif isinstance(node, ast.arguments) and not method:
            items = [*node.defaults, *node.kw_defaults]
        for item in items:
            if isinstance(item, ast.Name) and item.id in local and not method:
                return True
            if isinstance(item, ast.Attribute) and item.attr == function:
                base = item.value
                if method or (base.id if isinstance(base, ast.Name) else getattr(base, "attr", None)) in modules:
                    return True
    return False


def diagram_lines(path):
    """
    Lines of one diagram, with the parts it takes from another one (!includesub FILE!PART).

    Parameters
    ----------
    path : Path
        A .puml file.

    Returns
    -------
    lines : list of tuple
        ("file:line", text), comments left out.
    """
    lines = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        part = re.match(r"\s*!includesub (\S+)!(\w+)", line)
        if part:
            file, name = part.groups()
            body = (path.parent / file).read_text(encoding="utf-8")
            body = re.findall(rf"^!startsub {name}$(.*?)^!endsub$", body, re.M | re.S)
            lines += [(f"{path.name}:{number}（{file} 的 {name}）", x) for x in "".join(body).splitlines()]
        elif not line.lstrip().startswith("'"):
            lines.append((f"{path.name}:{number}", line))
    return lines


def read_arrows(path):
    """
    Calls drawn in one diagram; the dashed answers are left out.

    Parameters
    ----------
    path : Path
        A .puml file.

    Returns
    -------
    arrows : list of tuple
        ("file:line", caller alias, callee alias, label, function names).
    """
    arrows = []
    for where, line in diagram_lines(path):
        m = ARROW.match(line)
        if m and not m.group(2).startswith("<"):
            caller, _, callee, label = m.groups()
            arrows.append((where, caller, callee, label, [n for n in CALL.findall(label) if n not in NOT_FUNCTIONS]))
    return arrows


# %%
# Checking

def match_rows(rows, name, caller, callee):
    """
    Catalogue rows a name on an arrow stands for.

    Parameters
    ----------
    rows : list of dict
        Rows of interfaces.csv.
    name : str
        "function" or "module.function".
    caller, callee : str
        Aliases of both ends.

    Returns
    -------
    found : list of dict
        Rows with this function in a file of the callee; for a system, in a file of the caller or of runtime/.
    """
    module, _, function = name.rpartition(".")
    owner = [*ALIASES.get(caller, ("", []))[1], *ALIASES["TASK"][1]] if callee in SYSTEMS else ALIASES[callee][1]
    return [r for r in rows if r["group"] not in EXTERNAL and r["symbol"].split(".")[-1] == function
            and (not module or Path(r["source"]).stem == module) and r["source"].startswith(tuple(owner))]


def check_diagram(root, path, rows, steps, errors):
    """
    Compare the arrows of one diagram with the catalogue and the code; adds callers and steps to the rows.

    Parameters
    ----------
    root : Path
        Repository root.
    path : Path
        A .puml file.
    rows : list of dict
        Rows of interfaces.csv; "callers" and "drawn" are filled here.
    steps : module
        steps.py.
    errors : list of str
        Messages are appended.

    Returns
    -------
    used : set of str
        Ids drawn in the diagram.
    """
    used, text = set(), path.read_text(encoding="utf-8")
    for link in LINK.findall(text):
        # A link is the bare name of another diagram: place-svgs.py turns it into the path between the two folders
        if not (path.parent / link).with_suffix(".puml").exists():
            errors.append(f"{path.name}: 链接的图不存在：{link}")
    for where, caller, callee, label, names in read_arrows(path):
        bold = set().union(*(steps.step_refs(b, root) for b in re.findall(r"\*\*(.+?)\*\*", label)))
        # Requests of an outside system need no brackets: reqHistoricalData
        words = set(re.findall(r"\w+", label))
        external = [r for r in rows if r["group"] == SYSTEMS.get(callee) and words & set(re.split(r"[、.]", r["symbol"]))
                    and r["source"].startswith((*ALIASES.get(caller, ("", []))[1], "infra/"))]
        used.update(r["id"] for r in external)
        for name in names:
            function = name.rpartition(".")[2]
            if any(function in re.split(r"[、.]", r["symbol"]) for r in external):
                continue
            if callee not in ALIASES and callee not in SYSTEMS:
                errors.append(f"{where}: 不认识的参与者 {callee}，先加进 ALIASES")
                continue
            found = match_rows(rows, name, caller, callee)
            if caller == callee:
                if any(defines(f, function) for f in files_of(root, callee)):
                    continue
                # A function of another program, mentioned inside a step of this one: RB1 load_strategy()
                found = [r for r in rows if r["symbol"] == function]
            if not found:
                errors.append(f"{where}: {name}()（{caller} → {callee}）不在接口目录里，或不在被调用方的代码里")
                continue
            search = callee if caller in STARTERS and callee not in SYSTEMS else caller
            for row in found:
                callers = [f for f in files_of(root, search) if calls(f, row["source"], row["symbol"])]
                if not callers:
                    errors.append(f"{where}: {search} 的代码没有调用 {name}()")
                used.add(row["id"])
                row["drawn"] |= bold
                for file in callers:
                    row["callers"][container_of(str(file.relative_to(root)))].add(file.name)
    return used


def check_components(root, c4, rows):
    """
    Add the calls of the C3 diagrams to the rows: who calls an interface, and in which diagram it is.

    Parameters
    ----------
    root : Path
        Repository root.
    c4 : module
        code-diagrams.py.
    rows : list of dict
        Rows of interfaces.csv; "callers" is filled here.

    Returns
    -------
    used : dict of str to set of str
        Diagram name -> ids in it.
    """
    modules = catalogue.read_modules(root, c4)
    views = {entry[0]: key.replace("C4-", "API-") for key, entry in c4.DIAGRAMS.items()}
    ids = {}
    for row in rows:
        # A strategy package is read from the example, its interfaces are described in the template
        name = f"strategy.{Path(row['source']).stem}" if row["group"] == "STR" else next(
            (m for m, x in modules.items() if x["path"] == root / row["source"]), None)
        cls, _, function = row["symbol"].rpartition(".")
        ids[(components.BROKER, "Broker", function) if cls == "IBKRBroker" else (name, cls or None, function)] = row
    used = defaultdict(set)
    for caller, *call in components.read_calls(modules):
        row = ids.get(tuple(call))
        if row is None or row["group"] in EXTERNAL:
            continue
        path = modules[caller]["path"]
        row["callers"][container_of(str(path.relative_to(root)))].add(path.name)
        for owner in (modules[caller]["owner"], modules[call[0]]["owner"]):
            used[views[owner]].add(row["id"])
    return {view: used[view] for view in views.values() if used[view]}


def defines(path, function):
    """
    Whether a file defines a function or method of this name, at any level.

    Parameters
    ----------
    path : Path
        Python file.
    function : str
        Name without its class.

    Returns
    -------
    found : bool
    """
    return re.search(rf"^\s*(?:async )?def {re.escape(function)}\(", path.read_text(encoding="utf-8"), re.M) is not None


def check_rows(root, rows, steps, errors):
    """
    Check that every row names code and steps that exist; adds the syntax tree of our functions.

    Parameters
    ----------
    root : Path
        Repository root.
    rows : list of dict
        Rows of interfaces.csv; "node" is filled here.
    steps : module
        steps.py.
    errors : list of str
        Messages are appended.
    """
    known, seen = steps.load_steps(root), set()
    for row in rows:
        if row["id"] in seen:
            errors.append(f"interfaces.csv: {row['id']} 写了两行")
        seen.add(row["id"])
        if row["group"] not in GROUPS:
            errors.append(f"interfaces.csv: {row['id']} 的分组不在 GROUPS 里")
        errors += [f"interfaces.csv: {row['id']} 的步骤 {s} 不在 workflow_registry.md 里"
                   for s in row["drawn"] if s not in known]
        path = root / row["source"]
        if not path.exists():
            errors.append(f"interfaces.csv: {row['id']} 的文件不存在：{row['source']}")
        elif row["group"] in EXTERNAL:
            text = path.read_text(encoding="utf-8")
            errors += [f"interfaces.csv: {row['id']}：{row['source']} 里没有 {s}" for s in row["symbol"].split("、")
                       if s not in text]
        else:
            row["node"] = find_node(path, row["symbol"])
            if row["node"] is None:
                errors.append(f"interfaces.csv: {row['id']}：{row['source']} 里没有 {row['symbol']}")


# %%
# Writing

def cell(text):
    """
    Text that fits one table cell: one line, pipes escaped, "—" when empty.

    Parameters
    ----------
    text : str
        Any text.

    Returns
    -------
    text : str

    Examples
    --------
    >>> cell("")
    '—'
    """
    return " ".join(text.split()).replace("|", "\\|") or "—"


def entries(items):
    """
    Names and types of docstring entries.

    Parameters
    ----------
    items : list of tuple
        (name, type, text) of code-diagrams.py doc_parts.

    Returns
    -------
    text : str
        "`name`: type", joined by <br>; an entry without a name keeps its type.
    """
    return "<br>".join(f"`{name}`: {kind}" if kind else f"`{name}`" for name, kind, _ in items if name != "None")


def row_text(row, c4, steps):
    """
    One line of the catalogue.

    Parameters
    ----------
    row : dict
        Row of interfaces.csv, filled by check_rows and check_diagram.
    c4, steps : module
        code-diagrams.py and steps.py.

    Returns
    -------
    text : str
        Markdown table row.
    """
    parents = {s.rpartition(".")[0] for s in row["drawn"] if "." in s}
    numbers = "、".join(sorted(row["drawn"] - parents, key=steps.step_key))
    source = Path(row["source"])
    link = f"[{source.name}](../../../../../{source})"
    if row["group"] in EXTERNAL:
        # The program that owns the file is the caller
        caller = container_of(row["source"])
        name = "、".join(f"`{s}`" for s in row["symbol"].split("、"))
        values = [caller, GROUPS[row["group"]], name, row["input"], row["output"], row["protocol"], row["mode"], row["error"]]
    else:
        _, sections = c4.doc_parts(row["node"])
        caller = "<br>".join(f"{name}：{'、'.join(f'`{f}`' for f in sorted(files))}" for name, files in row["callers"].items())
        module = source.parent.name if source.stem == "__init__" else source.stem
        name = row["symbol"].replace("IBKRBroker", "Broker") if "." in row["symbol"] else f"{module}.{row['symbol']}"
        errors = "、".join(f"`{e}`" for e, _, _ in sections.get("Raises", []))
        values = [caller, GROUPS[row["group"]], f"`{name}`",
                  entries(sections.get("Parameters", [])), entries(sections.get("Returns", []) + sections.get("Yields", [])),
                  row["protocol"] or "Python 函数", row["mode"] or "同步", row["error"] or errors]
    return "| " + " | ".join([row["id"], numbers or "—", *map(cell, values), link]) + " |"


def render(rows, used, c4, steps, path_of):
    """
    The Markdown file.

    Parameters
    ----------
    rows : list of dict
        Filled rows.
    used : dict of str to set of str
        Diagram name -> ids drawn in it.
    c4, steps : module
        code-diagrams.py and steps.py.
    path_of : callable
        place.py path_of: diagram name -> path in System_architecture/ without extension.

    Returns
    -------
    text : str
        One section per group, then the index by diagram.
    """
    parts = [HEAD]
    for title, external in (("内部接口", False), ("外部接口", True)):
        parts.append(f"## {title}\n")
        for group, name in GROUPS.items():
            lines = [row_text(r, c4, steps) for r in rows if r["group"] == group]
            if lines and (group in EXTERNAL) == external:
                parts.append(f"### {name}\n\n{COLUMNS}" + "\n".join(lines) + "\n")
    index = [f"| [{name}](../../{path_of(name)}.svg) | {'、'.join(sorted(ids)) or '—'} |" for name, ids in used.items()]
    parts.append("## 按图查接口\n\n| 图 | 接口编号 |\n| --- | --- |\n" + "\n".join(index) + "\n")
    return "\n".join(parts)


def main():
    """
    Check the diagrams and write interface-catalogue.md.
    """
    root = Path(sys.argv[1]).resolve()
    c4, steps = load_script(root, "code-diagrams"), load_script(root, "steps")
    with open(root / API / "interfaces.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        row.update(group=row["id"].split("-")[1], callers=defaultdict(set), drawn=steps.step_refs(row["steps"], root))
    errors, used = [], {}
    check_rows(root, rows, steps, errors)
    for path in sorted((root / API / "diagrams").glob("*.puml")):
        if path.stem != OVERVIEW:
            used[path.stem] = check_diagram(root, path, rows, steps, errors)
    used.update(check_components(root, c4, rows))
    drawn = set().union(*used.values())
    errors += [f"interfaces.csv: {r['id']}（{r['symbol']}）不在任何图里" for r in rows
               if r["group"] not in EXTERNAL and r["id"] not in drawn]
    if errors:
        sys.exit("\n".join(errors))
    (root / OUT).write_text(render(rows, used, c4, steps, load_script(root, "place").path_of), encoding="utf-8")
    print(f"wrote {OUT}: {len(rows)} interfaces, {len(used)} diagrams")


# %%
# Command Line
if __name__ == "__main__":
    main()
