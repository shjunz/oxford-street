"""
code-diagrams.py - Draw the C4 code diagrams (one per C3 container) from the Python source.

Files and their groups are the ones C3 shows (c3_files reads them from workspace.dsl): one C3 box = one file
box here, with the same name. Files C3 does not list are drawn in an extra group "其他文件（C3 未列出）"; the run fails
only if a file listed in C3 no longer exists. Each .py file is one box listing its public functions (arguments -> return type from the
docstring's Returns section, or the annotation) and its public classes (fields and methods,
drawn inside the file's box with the UML nesting mark); a config .yaml lists its top-level keys. Dashed arrows are imports between
files of the container, labelled with the imported names; imports from other containers
point to grey boxes. Private names (leading "_") and empty files are left out. Step numbers quoted in the
docstrings get a key row each, named as in workspace.dsl; the run fails if workspace.dsl has no such step.
Run by `make diagrams`, which renders the .puml files to SVG.

    uv run --no-project python docs/3_architecture/System_architecture/render/code-diagrams.py <repo root> <output dir>
"""

# %%
# Imports
import ast
import re
import sys
from pathlib import Path

from steps import MAPPING, load_steps, step_key, step_refs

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
    "C4-agent_hypothesis": ("经济假设", "/src/oxs/agent_hypothesis", "src/oxs/agent_hypothesis",
                      "oxs.agent_hypothesis", "C3-agent_hypothesis"),
    "C4-fund": ("基金", "/src/oxs/fund", "src/oxs/fund", "oxs.fund", "C3-fund"),
    "C4-runtime": ("任务运行与存储", "/src/oxs/runtime", "src/oxs/runtime", "oxs.runtime", "C3-runtime"),
    "C4-strategy-loader": ("策略加载", "/src/oxs/strategy_loader", "src/oxs/strategy_loader", "oxs.strategy_loader",
                           "C3-strategy-loader"),
    "C4-broker-interface": ("券商接口定义", "/src/oxs/broker_interface", "src/oxs/broker_interface", "oxs.broker_interface",
                            "C3-broker-interface"),
}
# Argument defaults longer than this are shown as "…"
MAX_DEFAULT = 14
# Imported names per line of an arrow label
NAMES_PER_LINE = 2
# Docstring sentences in a box are cut to this many characters
MAX_TEXT = 90
NOTE_COLOUR = "#5A6B7B"
# Straight, right-angled arrows, as in C1-C3; path relative to the output folder build/diagrams/
LAYOUT_INCLUDE = "!include ../../docs/3_architecture/System_architecture/render/layout-elk.puml"
# How to read a C4 diagram, drawn in the top-left corner
LEGEND = [
    "**怎么读这张图**",
    "文件夹框 = C3 图里同名的分组框",
    "深蓝标题的方框 = 一个文件，和 C3 图里同名的小蓝块是同一个文件；每个公开函数占一段：",
    "    **函数名(参数) → 返回类型**",
    "    <i>一句话说明这个函数做什么</i>",
    "    <color:#2E7D32>输入</color> 参数 : 类型  含义",
    "    <color:#C62828>输出</color> 返回值 : 类型  含义",
    "浅蓝标题的方框 = 文件里定义的类（数据结构的字段，或对象的方法）",
    "灰色方框 = 其他 container 的代码",
    "说明文字摘自代码的 docstring（英文）",
]
# Step codes quoted in the docstrings: one row each, named as in workflow_registry.md
STEP_HEAD = ["**步骤编号**　说明文字里的 RB5 这类编号是业务步骤，和任务流程图同一套（见 workflow_registry.md）", "|= 编号 |= 转移数据 |"]
# Below LEGEND: one row per kind of line the view draws
ARROW_RULE = ("**箭头怎么看**　箭头 = 代码依赖：起点的代码用到终点的代码，箭头上写用到的名字；"
              "不是数据流，方向常和 C3 相反（C3 画数据从哪来、到哪去）")
ARROWS = {
    "file": "| 代码文件 ⇢ 代码文件 | 起点文件调用终点文件的函数，或用到它的类、常量 |",
    "other": "| 代码文件 ⇢ 其他 container 的代码 | 起点文件用到另一个 container 的函数、类、常量（灰色方框） |",
    "class": "| 代码文件 ⊕— 类 | 这个类定义在这个文件里 |",
}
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


# Differences between C3 and the code found while drawing; any of them fails the run (exit code 1)
ERRORS = []


# C3 groups and files of each container, read from the "!element {container} {" blocks of workspace.dsl, so C3 and C4
# always show the same files. Boxes tagged "Planned" (not written yet) and boxes named by what they will do (no file
# name, tag "TBD") have no file and are left out
def c3_files(repo):
    dsl = (repo / "docs/3_architecture/System_architecture/render/workspace.dsl").read_text(encoding="utf-8")
    ids = {name: i for i, name in re.findall(r'^\s*(\w+) = container "([^"]+)"', dsl, re.M)}
    files = {}
    for key, (name, _, src, _, _) in DIAGRAMS.items():
        block = re.search(rf"^        !element {ids[name]} \{{\n(.*?)^        \}}", dsl, re.M | re.S).group(1)
        groups, group = {}, None
        for line in block.split("\n"):
            if m := re.match(r'\s*group "([^"]+)"', line):
                group = m.group(1)
            elif m := re.match(r'\s*\w+ = component "([^"]+)"', line):
                args = re.findall(r'"((?:[^"\\]|\\.)*)"', line)
                tags = {t.strip() for t in args[3].split(",")} if len(args) > 3 else set()
                if "Planned" in tags or not re.search(r"\.\w+$", m.group(1)):
                    continue
                groups.setdefault(group, []).append(m.group(1))
                if not (repo / src / m.group(1)).is_file():
                    ERRORS.append(f"{key}: {src}/{m.group(1)} does not exist; update the C3 files in workspace.dsl")
        files[key] = groups
    return files


# C3 group a file belongs to. C3 lists only the files that carry a C4 step or are a container's entry point
# (.claude/rules/architecture-docs.md), so the other files go to one extra group instead of failing the run
OTHER = "其他文件（C3 未列出）"


def component_of(key, rel, files):
    for component, entries in files[key].items():
        if rel in entries:
            return component
    return OTHER


# Box listing the top-level keys of a YAML file (the strategy config), without parsing YAML
def yaml_box(path, a):
    keys = re.findall(r"^([A-Za-z_]\w*):", path.read_text(encoding="utf-8"), re.M)
    return [f'class "{path.name}" as {a} <<config>> {{'] + [f"  {k}" for k in keys] + ["}"]


# PlantUML text of one C4 code diagram
# Key rows for the step numbers written in the boxes, in step order; none when the boxes quote no step
def step_table(boxes):
    refs = step_refs("\n".join(x for block in boxes.values() for x in block))
    if not refs:
        return []
    steps = load_steps()
    missing = sorted(refs - set(steps), key=step_key)
    if missing:
        sys.exit(f"code-diagrams: {MAPPING} 里没有这些步骤：{'、'.join(missing)}")
    return [" "] + STEP_HEAD + [f"| {r} | {steps[r]['转移数据']} |" for r in sorted(refs, key=step_key)]


def build(key, repo, files):
    name, shown_path, src, prefix, parent = DIAGRAMS[key]
    root = repo / src
    modules = {}  # module -> (path, tree)
    # A folder inside this one that has its own C4 diagram is drawn there only
    nested = [repo / d[2] for k, d in DIAGRAMS.items() if k != key and (repo / d[2]).is_relative_to(root)
              and repo / d[2] != root]
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts or any(path.is_relative_to(n) for n in nested):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules[module_name(path, root, prefix)] = (path, tree)

    # Module of this container that `source` names (longest match), or None
    def owner(source):
        for m in sorted(modules, key=len, reverse=True):
            if source == m or (m and source.startswith(m + ".")):
                return m
        return None

    boxes = {}  # C3 group -> lines of class blocks
    drawn = set()
    # Non-Python files in C3 (config.yaml): a box of top-level keys
    for component, entries in files[key].items():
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
        boxes.setdefault(component_of(key, rel, files), []).extend(block)

    arrows, others, kinds = set(), set(), set()
    for module, (path, tree) in modules.items():
        if module not in drawn:
            continue
        # "from oxs.live import shared" imports the module oxs.live.shared
        imports = []
        for source, names in imports_of(tree, module, path.name == "__init__.py").items():
            files_named = [n for n in names if f"{source}.{n}" in modules
                           or (repo / "src" / source.replace(".", "/") / f"{n}.py").is_file()]
            imports += [(f"{source}.{n}", []) for n in files_named]
            if len(files_named) < len(names) or not names:
                imports.append((source, [n for n in names if n not in files_named]))
        for source, names in imports:
            target = owner(source)
            if target is None:
                # Other containers of this system only; standard and third-party libraries are left out
                if not source.startswith("oxs.") or (prefix and source.startswith(prefix + ".")):
                    continue
                target = source
                others.add(source)
            elif target == module or target not in drawn:
                continue
            kinds.add("other" if target in others else "file")
            names = [n for n in names if not n.startswith("_")]
            label = f" : {import_label(names)}" if names else " : 导入整个模块"
            arrows.add(f"{alias(module)} ..> {alias(target)}{label}")

    title = f"C4 Code：{name} {shown_path}｜C3 的每个文件里有哪些函数和类｜流程见 {parent}"
    if any(" +-- " in x for block in boxes.values() for x in block):
        kinds.add("class")
    guide = [" ", ARROW_RULE, "|= 连线 |= 含义 |"] + [text for kind, text in ARROWS.items() if kind in kinds]
    if not kinds:
        guide = [" ", "**箭头怎么看**　本图没有箭头：这些文件互相不调用，也不用其他 container 的代码"]
    legend = ["legend top left"] + LEGEND + guide + step_table(boxes) + ["endlegend"]
    lines = ["@startuml", LAYOUT_INCLUDE, STYLE, f"title {title}"] + legend
    # Groups in the order of C3, then files C3 does not show
    order = list(files[key]) + sorted(set(boxes) - set(files[key]))
    for component in order:
        if component in boxes:
            lines.append(f'package "{component}" {{')
            lines += [f"  {x}" for x in boxes[component]]
            lines.append("}")
    if others:
        lines.append('package "其他 container" {')
        lines += [f'  class "{s}" as {alias(s)} <<other>>' for s in sorted(others)]
        lines.append("}")
    lines += sorted(arrows)
    lines.append("@enduml")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    repo, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    files = c3_files(repo)
    for key in DIAGRAMS:
        (out / f"code-{key}.puml").write_text(build(key, repo, files), encoding="utf-8")
        print(f"{out / f'code-{key}.puml'}: drawn from {DIAGRAMS[key][2]}")
    if ERRORS:
        print("\n".join(f"error: {e}" for e in ERRORS), file=sys.stderr)
        sys.exit(1)
