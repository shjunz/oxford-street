"""
components.py - Draw the C3 interface diagrams, API-<container>: one container opened up, read from the code.

Nodes are the code files (C3 components) of the container, the other containers its process loads, and the outside
systems it reaches. A green box between two nodes holds the functions the left one calls of the right one. Nothing is
drawn by hand: the calls come from the syntax trees, so the diagrams follow the code. What the code does not say is in
the constants below (who starts a container, in which process it runs, what an object such as `broker` is).
The requests to outside systems come from interfaces.csv. Run by `make api-diagrams`, before PlantUML:

    uv run --no-project python docs/3_architecture/System_architecture/render/api/components.py <repo root> <output folder>

Order in time, answers and errors are not here: see the sequence diagrams of the workflows (API_<scene>) and
interface-catalogue.md.
"""

# %%
# Imports
import ast
import csv
import sys
from collections import defaultdict
from pathlib import Path

import catalogue

# %%
# Constants

API = Path("docs/3_architecture/System_architecture/render/api")
# Style of the diagrams, from the output folder build/diagrams/api-src/
STYLE = "../../../docs/3_architecture/System_architecture/render/api/style.iuml"

# Objects the code calls methods of: (receiver in the code, module it is used in or None) -> module that defines the
# methods, class. The syntax tree has no types, so the receivers are listed here
OBJECTS = {
    ("broker", None): ("oxs.broker_interface.base", "Broker"),
    ("strategy.data", None): ("strategy.data", None),
    ("strategy.weights", None): ("strategy.weights", None),
    ("s.data", None): ("strategy.data", None),
    ("s.weights", None): ("strategy.weights", None),
    ("desk", None): ("oxs.agent_hypothesis.common.desk", "Desk"),
    ("llm", None): ("oxs.agent_hypothesis.common.llm", "Llm"),
    ("self.llm", None): ("oxs.agent_hypothesis.common.llm", "Llm"),
    ("team", None): ("oxs.agent_hypothesis.engines.graph", "Team"),
    ("source", "oxs.etl.extraction.market.extract_market"): ("oxs.etl.extraction.market.ibkr.extract_ibkr", "IBKRMarket"),
    ("source", "oxs.etl.extraction.news.extract_news"): ("oxs.etl.extraction.news.fed.extract_fed", "FedNews"),
    ("transform", "oxs.etl.transform.market.transform_market"): ("oxs.etl.transform.market.ibkr.transform_ibkr", "IBKRTransform"),
    ("store", "oxs.fund.fund_files"): ("oxs.runtime.storage", "S3Store"),
    ("store", "oxs.runtime.task"): ("oxs.runtime.storage", "S3Store"),
    ("report", "oxs.fund.scorecard"): ("oxs.fund.report_page", "Report"),
    ("report", "oxs.fund.statement"): ("oxs.fund.report_page", "Report"),
    ("report", "oxs.fund.strategy_pages"): ("oxs.fund.report_page", "Report"),
}
# The Broker Protocol and the file that implements it
BROKER, IBKR = "oxs.broker_interface.base", "oxs.live.brokers.ibkr"

LOADER = "oxs.strategy_loader.loader"

# Who starts a container: (node, colour, command, file that reads it, subcommands checked against that file)
AWS_START, MAN_START = ("EventBridge Scheduler\\n经 ECS RunTask", "$AWS"), ("Ops\\n命令行", "$MAN")
STARTS = {
    "实盘交易": [(*AWS_START, "oxs.live", "__main__.py", ["rebalance", "performance"]),
             (*MAN_START, "oxs.live", "__main__.py", ["deployment", "status", "halt", "history", "schedule"])],
    "仿真交易": [(*AWS_START, "oxs.simulation", "__main__.py", ["daily-sim"]),
             (*MAN_START, "oxs.simulation", "__main__.py", ["backtest"])],
    "数据ETL": [(*AWS_START, "oxs.etl.workflow.workflow_md", "workflow/workflow_md.py", []),
              (*AWS_START, "oxs.etl.workflow.workflow_fn", "workflow/workflow_fn.py", [])],
    "经济假设": [(*AWS_START, "oxs.agent_hypothesis", "__main__.py", ["run"]),
             ("Researcher & PM\\n命令行", "$MAN", "oxs.agent_hypothesis", "__main__.py", ["list", "review"])],
    "基金": [(*MAN_START, "oxs.fund", "__main__.py", ["flow", "scorecard", "statement"])],
}
# The process a container runs in
CALLER = "和调用它的 container 在同一个 Python 进程"
PROCESS = {
    "实盘交易": "一个 Python 进程，ECS task oxs-live",
    "仿真交易": "一个 Python 进程；每日仿真是 ECS task oxs-live，回测在本机",
    "数据ETL": "一个 Python 进程，ECS task oxs-data-update；被别的 container 调用时在它的进程里",
    "经济假设": "一个 Python 进程，ECS task oxs-research",
    "基金": "一个 Python 进程，在本机",
}
# Group of interfaces.csv -> system, colour, protocol of the line to it
SYSTEMS = {
    "IBKR": ("IBKR Gateway", "$AWS", "TCP"), "S3": ("S3", "$AWS", "HTTPS"), "CW": ("CloudWatch Logs", "$AWS", "标准输出"),
    "BED": ("Amazon Bedrock", "$AWS", "HTTPS"), "FED": ("Fed 网站", "$EXT", "HTTPS"),
}
# Used by nearly every file, to save files, print logs and name files: one box without arrows, so it does not cover the rest
RUNTIME = "任务运行与存储"
PATHS = "oxs.etl.paths"
# Containers with too many calls for one box per set of callers: one box per provider instead
GROUPED = {"实盘交易", "数据ETL"}
# The functions a strategy may write are in the template, not all in the example read here
TEMPLATE = Path("strategy/strategy_template")


# %%
# Reading the calls

def called_names(modules, caller):
    """
    Functions and methods of other files that one file calls.

    Parameters
    ----------
    modules : dict
        Output of catalogue.read_modules.
    caller : str
        Module name.

    Returns
    -------
    calls : set of tuple
        (module, class or None, name). A function handed over by name, timed(f), counts as called; classes are left
        out, their instances are found through OBJECTS.
    """
    tree, calls = modules[caller]["tree"], set()
    names = catalogue.imported_names(modules[caller], caller)
    for node in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
        for item in [node.func, *node.args, *(k.value for k in node.keywords)]:
            found = None
            if isinstance(item, ast.Name) and item.id in names:
                found = catalogue.resolve(modules, *names[item.id])
            elif isinstance(item, ast.Attribute):
                receiver = ast.unparse(item.value)
                owner = OBJECTS.get((receiver, caller)) or OBJECTS.get((receiver, None))
                if owner and item is node.func and owner[0] != caller:
                    if defines(modules, *owner, item.attr):
                        calls.add((*owner, item.attr))
                    continue
                package = catalogue.resolve(modules, *names[receiver]) if receiver in names else None
                if package and package[1] is None:
                    found = catalogue.resolve(modules, package[0], item.attr)
            if found and found[1] and found[0] != caller and not found[1].startswith("_"):
                if isinstance(modules[found[0]]["defs"][found[1]], ast.FunctionDef):
                    calls.add((found[0], None, found[1]))
    return calls


def defines(modules, module, cls, name):
    """
    Whether a module, or a class in it, defines a function.

    Parameters
    ----------
    modules : dict
        Output of catalogue.read_modules.
    module : str
        Module name.
    cls : str or None
        Class name; None for a function of the module.
    name : str
        Function or method.

    Returns
    -------
    found : bool

    Raises
    ------
    SystemExit
        If OBJECTS names a module or class that does not exist.
    """
    if module not in modules or (cls and cls not in modules[module]["defs"]):
        sys.exit(f"components.py: OBJECTS 里的 {module} {cls or ''} 不存在")
    if cls is None:
        template = modules[module]["path"].parents[2] / TEMPLATE / f"{module.rpartition('.')[2]}.py"
        return name in modules[module]["defs"] or f"\ndef {name}(" in template.read_text(encoding="utf-8")
    return any(isinstance(n, ast.FunctionDef) and n.name == name for n in modules[module]["defs"][cls].body)


def read_calls(modules):
    """
    Every call between two files of the containers.

    Parameters
    ----------
    modules : dict
        Output of catalogue.read_modules.

    Returns
    -------
    calls : set of tuple
        (caller module, called module, class or None, name).
    """
    return {(caller, *call) for caller, module in modules.items()
            if module["owner"] not in (None, catalogue.INFRA) for call in called_names(modules, caller)}


# %%
# Drawing

def function_text(module, cls, name, inside):
    """
    A function as a green box shows it.

    Parameters
    ----------
    module, name : str
        Where it is and its name.
    cls : str or None
        Class of a method.
    inside : bool
        Called file is drawn as a node of its own, so the module name is left out.

    Returns
    -------
    text : str

    Examples
    --------
    >>> function_text("strategy.weights", None, "compute", False)
    'weights.compute()'
    >>> function_text("oxs.risk.pre_trade.weight_limits", None, "risk_weights", False)
    'risk_weights()'
    """
    if cls:
        return f"{cls}.{name}()"
    # risk_ and execution_ already say the container
    bare = inside or name.startswith(("risk_", "execution_"))
    return f"{name}()" if bare else f"{module.rpartition('.')[2]}.{name}()"


class Drawing:
    """
    PlantUML text of one container's diagram.

    Parameters
    ----------
    container : str
        Its name in C2.
    """

    def __init__(self, container):
        self.container, self.ids = container, {}
        # Lines by place: outside the process on the left, in the process, in the container, outside on the right
        self.places = {"start": [], "process": [], "container": [], "system": []}
        self.lines = []

    def node(self, key, place, text, colour):
        """
        Add a node once and return its alias.

        Parameters
        ----------
        key : tuple
            What it stands for.
        place : str
            Key of places.
        text, colour : str
            Label and colour.

        Returns
        -------
        alias : str
        """
        if key not in self.ids:
            self.ids[key] = f"N{len(self.ids)}"
            self.places[place].append(f'component "{text}" as {self.ids[key]} {colour}')
        return self.ids[key]

    def interface(self, place, lines, callers, provider, label=""):
        """
        Add a green box between its callers and its provider.

        Parameters
        ----------
        place : str
            Key of places.
        lines : list of str
            Functions, one per line.
        callers : list of str
            Aliases.
        provider : str
            Alias.
        label : str
            Protocol, written on the line to the provider.
        """
        alias = f"A{len(self.ids)}"
        self.ids[alias] = alias
        self.places[place].append(f'$API({alias}, "{"\\n".join(lines)}")')
        self.lines += [f"{c} --> {alias}" for c in callers]
        self.lines.append(f"{alias} --> {provider}" + (f" : {label}" if label else ""))

    def text(self, view, process):
        """
        The whole file.

        Parameters
        ----------
        view : str
            Diagram name, API-live.
        process : str
            Where the process runs.

        Returns
        -------
        text : str
        """
        block = lambda place, indent: [" " * indent + x for x in self.places[place]]
        return "\n".join([
            f"@startuml {view}", f"!include {STYLE}", "$COMPONENT_STYLE()",
            f'$HEAD("{view} {self.container}", "回答：打开{self.container}这个 container，里面的代码文件互相调用哪些函数，又调用别的 container 的哪些函数")',
            "legend top left",
            "  <b>箭头</b>　调用方 → 接口 → 提供方　　<b>颜色</b>　<back:$IFACE> 接口：函数 </back> <back:$INT> 这个 container 的代码文件 </back>"
            " <back:#ECEFF1> 别的 container </back> <back:$AWS> AWS </back> <back:$EXT> 外部系统 </back>",
            "  <b>虚线框</b>　运行边界：框里的调用都在同一个进程里　　<b>实线框</b>　这个 container 的代码",
            *["  一个绿框连着几个调用方时，框里是它们合起来用到的函数"] * (self.container in GROUPED),
            "  先后顺序看 workflow 的 API_xx；输入、输出和出错看接口目录。本图从代码生成",
            "endlegend",
            *block("start", 0),
            f'rectangle "运行边界：{process}" as PROCESS #line.dashed {{', *block("process", 2),
            f'  rectangle "{self.container}" as CONTAINER #F7FBFF {{', *block("container", 4), "  }", "}",
            *block("system", 0), *self.lines, "@enduml", ""])


def short_path(module, prefix, package):
    """
    Path of a module inside its container.

    Parameters
    ----------
    module, prefix : str
        Module name and the prefix of its container, oxs.live.
    package : bool
        Whether it is an __init__.py.

    Returns
    -------
    path : str

    Examples
    --------
    >>> short_path("oxs.live.workflow.workflow_rb", "oxs.live", False)
    'workflow/workflow_rb.py'
    """
    inner = module.removeprefix(prefix).strip(".").replace(".", "/")
    return f"{inner}/__init__.py".lstrip("/") if package else f"{inner}.py"


def draw(root, view, entry, modules, calls, requests, groups):
    """
    Diagram of one container.

    Parameters
    ----------
    root : Path
        Repository root.
    view : str
        Diagram name.
    entry : tuple
        Item of code-diagrams.py DIAGRAMS.
    modules, calls : dict, set
        Outputs of catalogue.read_modules and read_calls.
    requests : list of dict
        Rows of interfaces.csv of the outside systems.
    groups : dict
        C3 group -> files of the container.

    Returns
    -------
    text : str or None
        None when nothing calls the container and it calls nothing.
    """
    container, _, folder, prefix, _ = entry
    prefix = prefix or "strategy"
    drawing = Drawing(container)
    own = {m for m, x in modules.items() if x["owner"] == container}
    role = {file: group for group, files in groups.items() for file in files}

    def component(module):
        path = short_path(module, prefix, modules[module]["package"])
        # A container of one file named as its package: risk/__init__.py
        text = f"<b>{path.replace('__', '~__')}</b>" + (f"\\n{role[path]}" if path in role else "")
        return drawing.node(("file", module), "container", text, "$INT")

    def other(name):
        text = f"<b>{name}</b>" + ("\\nIBKR 实现在 live/brokers/ibkr.py" if name == modules[BROKER]["owner"] else "")
        return drawing.node(("container", name), "process", text, "#ECEFF1")

    # The broker object of live/ is the IBKR implementation; elsewhere only the interface is known
    if IBKR in own:
        calls = {(a, IBKR if cls == "Broker" and a in own else b, cls, f) for a, b, cls, f in calls}
    for node, colour, command, file, words in STARTS.get(container, []):
        text = (root / folder / file).read_text(encoding="utf-8")
        missing = [w for w in words if f'"{w}"' not in text]
        if missing:
            sys.exit(f"components.py: {folder}/{file} 没有子命令 {missing}，改 STARTS")
        target = component(next(m for m in own if short_path(m, prefix, modules[m]["package"]) == file))
        start = drawing.node(("start", node), "start", f"<b>{node.replace(chr(92) + 'n', '</b>' + chr(92) + 'n', 1)}", colour)
        drawing.interface("start", [f"python -m {command}", *words], [start], target, "启动进程")

    # One box per provider and set of callers: every function is written once, with exactly the callers it has
    callers = defaultdict(set)
    for caller, module, cls, name in calls:
        if caller in own or module in own:
            callers[module, cls, name].add(caller if caller in own else modules[caller]["owner"])
    boxes, helpers = defaultdict(list), defaultdict(list)
    for (module, cls, name), who in sorted(callers.items(), key=str):
        provider = module if module in own else modules[module]["owner"]
        if module == PATHS or (provider == RUNTIME and container != RUNTIME):
            helpers["文件名规则 etl/paths.py" if module == PATHS else RUNTIME].append(function_text(module, cls, name, False))
            continue
        # In one box per provider, the calls from other containers and the methods of an object stay apart
        kind = (cls, sorted(who - own)) if container in GROUPED else sorted(who)
        boxes[provider, str(kind)].append((module, cls, name, who))
    for title, names in helpers.items():
        rows = [names[i:i + 4] for i in range(0, len(names), 4)]
        drawing.node(("helpers", title), "container" if PATHS in own and title != RUNTIME else "process", f"<b>{title}</b>\\n多个文件都用，不画线：\\n"
                     + "\\n".join("、".join(row) for row in rows), "#ECEFF1")
    for (provider, _), functions in boxes.items():
        inside = provider in own
        who = sorted(set().union(*(f[3] for f in functions)))
        lines = [function_text(m, c, n, inside) for m, c, n, _ in functions]
        target = component(provider) if inside else other(modules[functions[0][0]]["owner"])
        aliases = [component(w) if w in own else other(w) for w in who]
        drawing.interface("container" if inside else "process", list(dict.fromkeys(lines)), aliases, target)

    for group, (system, colour, protocol) in SYSTEMS.items():
        for source in dict.fromkeys(r["source"] for r in requests if r["id"].split("-")[1] == group):
            module = next((m for m in own if (root / source) == modules[m].get("path")), None)
            if module:
                names = [s for r in requests if r["source"] == source and r["id"].split("-")[1] == group
                         for s in r["symbol"].split("、")]
                drawing.interface("system", list(dict.fromkeys(names)), [component(module)],
                                  drawing.node(("system", system), "system", f"<b>{system}</b>", colour), protocol)
    # The loader imports the strategy's files by path, which is not a call the syntax tree shows
    if LOADER in own or container == modules["strategy.data"]["owner"]:
        loader = component(LOADER) if LOADER in own else other(modules[LOADER]["owner"])
        for module in ("strategy.data", "strategy.weights") if LOADER not in own else ("strategy.data",):
            target = component(module) if module in own else other(modules[module]["owner"])
            drawing.lines.append(f"{loader} ..> {target} : 运行时导入")
    if container == modules[BROKER]["owner"]:
        drawing.lines.append(f"{other(modules[IBKR]['owner'])} ..> {component(BROKER)} : live/brokers/ibkr.py 实现 Broker")
    return drawing.text(view, PROCESS.get(container, CALLER)) if drawing.lines else None


def main():
    """
    Write one .puml per container into the output folder.
    """
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    c4 = catalogue.load_c4(root)
    modules = catalogue.read_modules(root, c4)
    calls = read_calls(modules)
    with open(root / API / "interfaces.csv", encoding="utf-8", newline="") as file:
        requests = [r for r in csv.DictReader(file) if r["id"].split("-")[1] in SYSTEMS]
    groups = c4.c3_files(root)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.puml"):
        old.unlink()
    for key, entry in c4.DIAGRAMS.items():
        view = key.replace("C4-", "API-")
        text = draw(root, view, entry, modules, calls, requests, groups[key])
        if text:
            (out / f"{view}.puml").write_text(text, encoding="utf-8")
    print(f"wrote {len(list(out.glob('*.puml')))} container API diagrams to {out}")


# %%
# Command Line
if __name__ == "__main__":
    main()
