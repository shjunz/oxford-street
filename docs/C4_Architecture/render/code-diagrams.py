"""
code-diagrams.py - Draw the C4 code diagrams (one per C3 container) from the Python source.

Files are grouped into folder boxes, one per C3 component (COMPONENT_FILES), so each C3 box maps
to its files here. Each .py file is one box listing its public functions (arguments -> return type from the
docstring's Returns section, or the annotation) and its public classes (fields and methods,
drawn inside the file's box with the UML nesting mark); a config .yaml lists its top-level keys. Dashed arrows are imports between
files of the container, labelled with the imported names; imports from other containers
point to grey boxes. Private names (leading "_") and empty files are left out.
Run by `make diagrams`, which renders the .puml files to SVG.

    uv run --no-project python docs/C4_Architecture/render/code-diagrams.py <repo root> <output dir>
"""

# %%
# Imports
import ast
import re
import sys
from pathlib import Path

# %%
# Diagrams

# C4 view key -> (container name, folder shown in the title, source folder, module prefix, C3 view key)
DIAGRAMS = {
    "C4-live": ("实盘交易", "/src/oxs/live", "src/oxs/live", "oxs.live", "C3-live"),
    "C4-risk-pre-trade": ("Pre-trade 风控", "/src/oxs/risk/pre_trade", "src/oxs/risk/pre_trade",
                          "oxs.risk.pre_trade", "C3-risk-pre-trade"),
    "C4-risk-post-trade": ("Post-trade 风控", "/src/oxs/risk/post_trade", "src/oxs/risk/post_trade",
                           "oxs.risk.post_trade", "C3-risk-post-trade"),
    "C4-execution": ("订单生成与提交", "/src/oxs/execution", "src/oxs/execution", "oxs.execution",
                     "C3-execution"),
    "C4-simulation": ("仿真交易", "/src/oxs/simulation", "src/oxs/simulation", "oxs.simulation",
                       "C3-simulation"),
    "C4-etl": ("数据ETL", "/src/oxs/etl", "src/oxs/etl", "oxs.etl", "C3-etl"),
    "C4-strategy": ("策略包", "/strategy/{name}（示例：strategy_example）", "strategy/strategy_example",
                    "", "C3-strategy"),
    "C4-research": ("策略研究", "/src/oxs/research", "src/oxs/research", "oxs.research", "C3-research"),
}
# C4 view key -> {C3 component name: files or folders (ending in "/") relative to the source folder}.
# Each C3 component becomes a folder box around its files, so a box in C3 maps to a group of files here.
# Adding, moving or deleting a file under a source folder means updating this table: `make diagrams`
# stops with an error when a file is not listed, a listed path does not exist, or a component name is
# not a component in workspace.dsl.
COMPONENT_FILES = {
    "C4-live": {
        "命令行入口": ["__main__.py", "__init__.py"],
        "运行流程": ["runner.py", "backtest_returns.py"],
        "策略加载": ["loader.py"],
        "券商接口": ["brokers/"],
    },
    "C4-risk-pre-trade": {
        "上一轮订单核对": ["previous_round.py"],
        "调仓权重检查": ["data_freshness.py", "weight_limits.py", "account_status.py"],
        "整股订单检查": ["order_limits.py", "margin_limits.py"],
    },
    "C4-risk-post-trade": {
        "成交核对": ["fills.py", "strategy_pnl.py"],
        "表现评估报告": ["live_report.py", "performance_metrics.py", "report_table.py"],
    },
    "C4-execution": {
        "调仓日历": ["rebalance_sessions.py", "rebalance_schedule.py"],
        "订单生成": ["tradable_assets.py", "futures_contracts.py", "order_plan.py"],
        "订单提交": ["order_submit.py"],
    },
    "C4-simulation": {
        "Backtest 运行流程": ["__main__.py", "__init__.py", "backtest_run.py", "loader.py", "backtest_returns.py"],
        "仿真引擎": ["simulation_engine.py"],
        "仿真报告": ["simulation_report.py", "performance_metrics.py", "report_table.py", "sample_split.py"],
    },
    "C4-etl": {
        "原始数据下载": ["provider/ibkr/extract.py"],
        "数据清洗": ["provider/ibkr/pipeline.py", "provider/ibkr/instruments.py", "unify.py", "gold.py"],
        "文件布局": ["paths.py"],
    },
    "C4-strategy": {
        "策略配置": ["config.yaml"],
        "数据获取": ["data.py"],
        "权重计算": ["weights.py"],
    },
    "C4-research": {
        "因子算子": ["factor/"],
        "样本收益": ["sample/"],
        "因子评价": ["eval/"],
    },
}
# Argument defaults longer than this are shown as "…"
MAX_DEFAULT = 14
# Imported names per line of an arrow label
NAMES_PER_LINE = 2
# Docstring sentences in a box are cut to this many characters
MAX_TEXT = 90
NOTE_COLOUR = "#5A6B7B"
# Straight, right-angled arrows, as in C1-C3; path relative to the output folder build/diagrams/
LAYOUT_INCLUDE = "!include ../../docs/C4_Architecture/render/layout-elk.puml"
# How to read a C4 diagram, drawn in the top-left corner
LEGEND = [
    "**怎么读这张图**",
    "文件夹框 = C3 图里同名的组件，框里是组成它的文件",
    "深蓝标题的方框 = 一个文件；每个公开函数占一段：",
    "    **函数名(参数) → 返回类型**",
    "    <i>一句话说明这个函数做什么</i>",
    "    <color:#2E7D32>输入</color> 参数 : 类型  含义",
    "    <color:#C62828>输出</color> 返回值 : 类型  含义",
    "浅蓝标题的方框 = 文件里定义的类（数据结构的字段，或对象的方法），用 ⊕ 线连到所在文件",
    "虚线箭头 A ⇢ B = A 的代码里调用了 B 的函数（或用到 B 的类、常量），箭头上写调用了什么",
    "    箭头不是数据流向；数据流向和先后顺序看 C3",
    "灰色方框 = 其他容器的代码",
    "说明文字摘自代码的 docstring（英文）",
]
STYLE = """skinparam defaultFontName "PingFang SC"
skinparam defaultFontSize 16
skinparam titleFontSize 22
skinparam shadowing false
skinparam nodesep 60
skinparam ranksep 70
skinparam packageStyle folder
skinparam packageBorderColor #3C7FC0
skinparam packageFontColor #3C7FC0
skinparam class {
  BackgroundColor #EEF5FC
  BorderColor #3C7FC0
  HeaderBackgroundColor #438DD5
  FontColor #FFFFFF
  StereotypeFontColor #FFFFFF
  AttributeFontColor #1F2D3D
  ArrowColor #707070
  ArrowFontColor #505050
  ArrowFontSize 14
}
skinparam class<<other>> {
  BackgroundColor #F2F2F2
  BorderColor #999999
  HeaderBackgroundColor #999999
}
skinparam class<<config>> {
  HeaderBackgroundColor #6A9FD4
}
skinparam class<<class>> {
  HeaderBackgroundColor #85BBF0
  FontColor #1F2D3D
  StereotypeFontColor #1F2D3D
}
hide circle
hide empty members
"""


# %%
# Source Reading

# Module name of a file: src/oxs/live/brokers/ibkr.py -> oxs.live.brokers.ibkr; strategy files -> data
def module_name(path, root, prefix):
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join([prefix] + parts if prefix else parts) or prefix


# Return type from the numpy docstring's Returns section: "name : type" lines at the section indent
def docstring_returns(node):
    doc = ast.get_docstring(node) or ""
    m = re.search(r"^Returns\n-+\n(.*?)(?:\n\n\S[^\n]*\n-+\n|\Z)", doc, re.M | re.S)
    if not m:
        return ""
    types = [t.strip() for t in re.findall(r"^\w+ : (.+)$", m.group(1), re.M)]
    return types[0] if len(types) == 1 else f"({', '.join(types)})" if types else ""


# "name(a, b=1, /, *, c=…)" from a function definition, without self
def signature(node):
    a = node.args
    positional = a.posonlyargs + a.args
    defaults = [None] * (len(positional) - len(a.defaults)) + list(a.defaults)
    parts = []
    for i, (arg, default) in enumerate(zip(positional, defaults)):
        if arg.arg in ("self", "cls"):
            continue
        parts.append(arg.arg + _default(default))
        if a.posonlyargs and i == len(a.posonlyargs) - 1:
            parts.append("/")
    if a.vararg:
        parts.append(f"*{a.vararg.arg}")
    elif a.kwonlyargs:
        parts.append("*")
    parts += [k.arg + _default(d) for k, d in zip(a.kwonlyargs, a.kw_defaults)]
    if a.kwarg:
        parts.append(f"**{a.kwarg.arg}")
    returns = ast.unparse(node.returns) if node.returns else docstring_returns(node)
    return f"{node.name}({', '.join(parts)})" + (f" → {returns}" if returns else "")


# First sentence of a text, cut to MAX_TEXT characters
def first_sentence(text):
    text = " ".join(text.split())
    m = re.match(r"(.+?\.)(\s|$)", text)
    text = m.group(1) if m else text
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + "…"


# Summary and the "name : type  description" entries of each numpy docstring section
def doc_parts(node):
    doc = ast.get_docstring(node) or ""
    summary = first_sentence(doc.split("\n\n")[0]) if doc else ""
    sections = {}
    for m in re.finditer(r"^(\w[\w ]*)\n-+\n(.*?)(?=\n\w[\w ]*\n-+\n|\Z)", doc, re.M | re.S):
        entries = []
        for e in re.finditer(r"^(\*{0,2}\w+(?:, \w+)*)(?: : (.+))?\n((?:[ \t]+.*\n?)*)", m.group(2), re.M):
            entries.append((e.group(1), (e.group(2) or "").strip(), first_sentence(e.group(3))))
        sections[m.group(1)] = entries
    return summary, sections


# Box lines of one function: signature, what it does, each input and output with type and meaning
def function_members(node):
    summary, sections = doc_parts(node)
    lines = [f"<b>{signature(node)}</b>"]
    if summary:
        lines.append(f"<color:{NOTE_COLOUR}><i>{summary}</i></color>")
    for name, kind, text in sections.get("Parameters", []):
        lines.append(f"<color:#2E7D32>输入</color> {name} : {kind}  <color:{NOTE_COLOUR}>{text}</color>")
    for name, kind, text in sections.get("Returns", []):
        lines.append(f"<color:#C62828>输出</color> {name} : {kind}  <color:{NOTE_COLOUR}>{text}</color>")
    # {field}: keep the written order (PlantUML moves lines with "(" into a methods section below)
    return ["{field} " + x for x in lines]


# Arrow label for names imported from another file, by naming convention:
# UPPER_CASE = constant, CapWords = class, anything else = function
def import_label(names):
    calls = [f"{n}()" for n in names if not n.isupper() and not n[:1].isupper()]
    classes = [n for n in names if n[:1].isupper() and not n.isupper()]
    constants = [n for n in names if n.isupper()]
    rows = []
    for verb, items in (("调用", calls), ("用到类", classes), ("用到常量", constants)):
        for i in range(0, len(items), NAMES_PER_LINE):
            rows.append(f"{verb if i == 0 else ''} {'、'.join(items[i: i + NAMES_PER_LINE])}".strip())
    return "\\n".join(rows)


# "=value" for a short default, "=…" for a long one
def _default(node):
    if node is None:
        return ""
    text = ast.unparse(node)
    return f"={text}" if len(text) <= MAX_DEFAULT else "=…"


# Public fields (annotated class attributes) and methods of a class
def class_members(node):
    fields, methods = [], []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) \
                and not item.target.id.startswith("_"):
            fields.append(f"{item.target.id} : {ast.unparse(item.annotation)}")
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and (not item.name.startswith("_") or item.name == "__init__"):
            summary = doc_parts(item)[0]
            methods.append(signature(item) + (f"  <color:{NOTE_COLOUR}><i>{summary}</i></color>" if summary else ""))
    return fields, methods


# Names imported from each module (relative imports resolved against `module`)
def imports_of(tree, module, is_package):
    found = {}
    base = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                parts = base[: len(base) - node.level + 1]
                source = ".".join(parts + ([node.module] if node.module else []))
            else:
                source = node.module or ""
            for name in node.names:
                found.setdefault(source, []).append(name.name)
        elif isinstance(node, ast.Import):
            for name in node.names:
                found.setdefault(name.name, [])
    return found


# %%
# Diagram Building

# PlantUML alias from a module name
def alias(module):
    return "m_" + re.sub(r"\W", "_", module or "root")


# Problems with COMPONENT_FILES found while drawing; any of them fails the run (exit code 1)
ERRORS = []


# C3 component a file belongs to (COMPONENT_FILES), or its folder (and an error) if it is not listed
def component_of(key, rel):
    for component, entries in COMPONENT_FILES[key].items():
        if any(rel == e or (e.endswith("/") and rel.startswith(e)) for e in entries):
            return component
    folder = rel.rpartition("/")[0]
    ERRORS.append(f"{key}: {rel} is in no C3 component; add it to COMPONENT_FILES")
    return f"{folder}/" if folder else "（未归类）"


# COMPONENT_FILES against the repo: every listed file or folder exists, and every component name is a
# component in workspace.dsl, so each C4 folder box matches a C3 box
def check_component_files(repo):
    dsl = (repo / "docs/C4_Architecture/workspace.dsl").read_text(encoding="utf-8")
    names = set(re.findall(r'=\s*component\s+"([^"]+)"', dsl))
    for key, components in COMPONENT_FILES.items():
        src = DIAGRAMS[key][2]
        for component, entries in components.items():
            if component not in names:
                ERRORS.append(f"{key}: {component} is not a component in workspace.dsl")
            for entry in entries:
                if not (repo / src / entry).exists():
                    ERRORS.append(f"{key}: {src}/{entry} does not exist; update COMPONENT_FILES")


# Box listing the top-level keys of a YAML file (the strategy config), without parsing YAML
def yaml_box(path, a):
    keys = re.findall(r"^([A-Za-z_]\w*):", path.read_text(encoding="utf-8"), re.M)
    return [f'class "{path.name}" as {a} <<config>> {{'] + [f"  {k}" for k in keys] + ["}"]


# PlantUML text of one C4 code diagram
def build(key, repo):
    name, shown_path, src, prefix, parent = DIAGRAMS[key]
    root = repo / src
    modules = {}  # module -> (path, tree)
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules[module_name(path, root, prefix)] = (path, tree)

    # Module of this container that `source` names (longest match), or None
    def owner(source):
        for m in sorted(modules, key=len, reverse=True):
            if source == m or (m and source.startswith(m + ".")):
                return m
        return None

    boxes = {}  # C3 component -> lines of class blocks
    drawn = set()
    # Non-Python files named in COMPONENT_FILES (config.yaml): a box of top-level keys
    for component, entries in COMPONENT_FILES[key].items():
        for entry in entries:
            if entry.endswith((".yaml", ".yml")) and (root / entry).exists():
                boxes.setdefault(component, []).extend(yaml_box(root / entry, alias(entry)))
    for module, (path, tree) in modules.items():
        functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and not n.name.startswith("_")]
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and not n.name.startswith("_")]
        if not functions and not classes:
            continue
        drawn.add(module)
        a = alias(module)
        rel = path.relative_to(root).as_posix()
        block = [f'class "{rel}" as {a} {{']
        for i, f in enumerate(functions):
            if i:
                block.append("  ..")
            block += [f"  {x}" for x in function_members(f)]
        block.append("}")
        for c in classes:
            fields, methods = class_members(c)
            bases = ", ".join(ast.unparse(b) for b in c.bases)
            title = f"{c.name}({bases})" if bases else c.name
            ca = f"{a}__{c.name}"
            block.append(f'class "{title}" as {ca} <<class>> {{')
            block += [f"  {f}" for f in fields]
            if fields and methods:
                block.append("  --")
            block += [f"  {m}" for m in methods]
            block.append("}")
            block.append(f"{a} +-- {ca}")
        boxes.setdefault(component_of(key, rel), []).extend(block)

    arrows, others = set(), set()
    for module, (path, tree) in modules.items():
        if module not in drawn:
            continue
        for source, names in imports_of(tree, module, path.name == "__init__.py").items():
            # "from oxs.live import runner" imports the module oxs.live.runner
            if len(names) == 1 and f"{source}.{names[0]}" in modules:
                source, names = f"{source}.{names[0]}", []
            target = owner(source)
            if target is None:
                # Other containers of this system only; standard and third-party libraries are left out
                if not source.startswith("oxs.") or (prefix and source.startswith(prefix + ".")):
                    continue
                target = source
                others.add(source)
            elif target == module or target not in drawn:
                continue
            names = [n for n in names if not n.startswith("_")]
            label = f" : {import_label(names)}" if names else " : 导入整个模块"
            arrows.add(f"{alias(module)} ..> {alias(target)}{label}")

    title = f"C4 代码：{name} {shown_path}｜每个组件由哪些文件组成、文件里有哪些函数｜流程见 {parent}"
    legend = ["legend top left"] + LEGEND + ["endlegend"]
    lines = ["@startuml", LAYOUT_INCLUDE, STYLE, f"title {title}"] + legend
    # Components in the order of COMPONENT_FILES, then any unlisted folders
    order = list(COMPONENT_FILES[key]) + sorted(set(boxes) - set(COMPONENT_FILES[key]))
    for component in order:
        if component in boxes:
            lines.append(f'package "{component}" {{')
            lines += [f"  {x}" for x in boxes[component]]
            lines.append("}")
    if others:
        lines.append('package "其他容器" {')
        lines += [f'  class "{s}" as {alias(s)} <<other>>' for s in sorted(others)]
        lines.append("}")
    lines += sorted(arrows)
    lines.append("@enduml")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    repo, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    check_component_files(repo)
    for key in DIAGRAMS:
        (out / f"code-{key}.puml").write_text(build(key, repo), encoding="utf-8")
        print(f"{out / f'code-{key}.puml'}: drawn from {DIAGRAMS[key][2]}")
    if ERRORS:
        print("\n".join(f"error: {e}" for e in ERRORS), file=sys.stderr)
        sys.exit(1)
