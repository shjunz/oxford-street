"""
catalogue.py - Write internal-functions.md: the functions and classes one container uses of another, read from the code.

Containers and their folders are those of the C4 diagrams (code-diagrams.py DIAGRAMS); infra/ counts as a caller too.
A name is listed when another container imports it (from oxs.x import f) or uses it through an imported module
(from oxs.runtime import storage; storage.save). Signature, first sentence and errors come from the code and its
docstring, so they are English. Calls through an object are not imports, so two interfaces get a section of their
own (INTERFACES): the methods of Broker and the functions of a strategy package. Run by `make api-diagrams`:

    uv run --no-project python docs/3_architecture/System_architecture/render/api/catalogue.py <repo root>
"""

# %%
# Imports
import ast
import importlib.util
import sys
from collections import defaultdict
from pathlib import Path

# %%
# Constants

# C4 script that knows the containers and how to read a signature
C4_RENDER = Path("docs/3_architecture/System_architecture/render")
OUT = Path("docs/3_architecture/System_architecture/render/api/internal-functions.md")

# Caller that is not a container: the CDK code
INFRA = "infra（CDK）"

# Interfaces called through an object: title, who calls it, file, class (None = the public functions of the file)
INTERFACES = [
    ("券商接口 Broker", "实盘交易、Pre-trade 风控、订单生成与提交通过 `broker` 对象调用，实现是 `src/oxs/live/brokers/ibkr.py` 的 `IBKRBroker`",
     ["src/oxs/broker_interface/base.py"], "Broker"),
    ("策略包接口", "实盘交易和仿真交易通过策略加载返回的 `Strategy` 对象调用；`limit_prices` 只有 `paper.order_type: limit` 的策略要写",
     ["strategy/strategy_template/data.py", "strategy/strategy_template/weights.py"], None),
]

# Longest text of a cell
MAX_TEXT = 110

HEAD = """# container 之间的公开函数

本文由 `make api-diagrams` 从代码生成，不手改。它列出每个 container 被别的 container 用到的函数和类：改其中一个的参数或返回值前，先看“谁在用”。通过对象调用的券商接口和策略包接口在最后两节。本文不列只在自己 container 里用的函数，见 [C4](../../C4_Code/)。

调用都在同一个进程里，是同步的：被调用的函数返回后，调用方才继续。“出错”一列是 docstring 写明会抛出的异常，空着表示没有写明。签名、说明和异常名摘自代码，是英文。
"""


# %%
# Reading the code

def load_c4(root):
    """
    Import code-diagrams.py, whose name is not a module name.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    module : module
        DIAGRAMS, signature, doc_parts and module_name are used.
    """
    sys.path.insert(0, str(root / C4_RENDER))
    spec = importlib.util.spec_from_file_location("code_diagrams", root / C4_RENDER / "code-diagrams.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_modules(root, c4):
    """
    Every Python file of the containers, of oxs itself and of infra/.

    Parameters
    ----------
    root : Path
        Repository root.
    c4 : module
        Output of load_c4.

    Returns
    -------
    modules : dict
        Module name -> {"owner": container or None, "path": Path, "tree": syntax tree, "defs": name -> node, "package": bool}.
    """
    folders = [(name, root / folder, prefix) for name, _, folder, prefix, _ in c4.DIAGRAMS.values()]
    folders += [(None, root / "src/oxs", "oxs"), (INFRA, root / "infra", "infra")]
    modules = {}
    for owner, folder, prefix in folders:
        for path in sorted(folder.rglob("*.py")):
            if {"cdk.out", "node_modules", ".venv", "__pycache__"} & set(path.parts):
                continue
            # The strategy package has no prefix: its files are named data, weights
            name = c4.module_name(path, folder, prefix or "strategy")
            if name in modules:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            defs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
            modules[name] = {"owner": owner, "path": path, "tree": tree, "defs": defs, "package": path.name == "__init__.py"}
    return modules


def imported_names(module, name):
    """
    What each local name of a file stands for.

    Parameters
    ----------
    module : dict
        Item of read_modules.
    name : str
        Its module name, for relative imports.

    Returns
    -------
    names : dict
        Local name -> (source module, name there).

    Examples
    --------
    >>> imported_names({"tree": ast.parse("from oxs.runtime import storage as s"), "package": False}, "oxs.live.x")
    {'s': ('oxs.runtime', 'storage')}
    """
    names, base = {}, name.split(".") if module["package"] else name.split(".")[:-1]
    for node in ast.walk(module["tree"]):
        if isinstance(node, ast.ImportFrom):
            source = node.module or ""
            if node.level:
                source = ".".join(base[:len(base) - node.level + 1] + ([node.module] if node.module else []))
            names.update({a.asname or a.name: (source, a.name) for a in node.names})
        elif isinstance(node, ast.Import):
            names.update({a.asname: tuple(a.name.rpartition(".")[::2]) for a in node.names if a.asname})
    return names


def resolve(modules, source, name):
    """
    Module that defines an imported name, through the re-exports of __init__.py files.

    Parameters
    ----------
    modules : dict
        Output of read_modules.
    source, name : str
        Module named in the import and the imported name.

    Returns
    -------
    found : tuple or None
        (module, name); name is None for a whole module. None for a constant or a name outside the repository.
    """
    for _ in range(5):
        if f"{source}.{name}" in modules:
            return f"{source}.{name}", None
        if source not in modules:
            return None
        if name in modules[source]["defs"]:
            return source, name
        target = imported_names(modules[source], source).get(name)
        if target is None:
            return None
        source, name = target
    return None


def find_uses(modules):
    """
    Names of a container that other containers use.

    Parameters
    ----------
    modules : dict
        Output of read_modules.

    Returns
    -------
    uses : dict
        (module, name) -> set of container names.
    """
    uses = defaultdict(set)
    for caller, module in modules.items():
        if module["owner"] is None:
            continue
        for local, (source, name) in imported_names(module, caller).items():
            found = resolve(modules, source, name)
            if found is None:
                continue
            # A whole module: the names used through it, storage.save
            targets = [found]
            if found[1] is None:
                attributes = {n.attr for n in ast.walk(module["tree"]) if isinstance(n, ast.Attribute)
                              and isinstance(n.value, ast.Name) and n.value.id == local}
                targets = [resolve(modules, found[0], a) for a in sorted(attributes)]
            for target in targets:
                if target and target[1] and modules[target[0]]["owner"] not in (None, module["owner"]):
                    uses[target].add(module["owner"])
    return uses


# %%
# Writing

def cell(text):
    """
    Text that fits one table cell.

    Parameters
    ----------
    text : str
        Any text.

    Returns
    -------
    text : str
        One line, pipes escaped, cut to MAX_TEXT characters.

    Examples
    --------
    >>> cell("a | b")
    'a \\\\| b'
    """
    text = " ".join(text.split())
    return (text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…").replace("|", "\\|")


def interface_section(root, c4, title, callers, files, class_name):
    """
    Section of one interface called through an object.

    Parameters
    ----------
    root : Path
        Repository root.
    c4 : module
        Output of load_c4.
    title, callers : str
        Heading and the sentence under it.
    files : list of str
        Files that define it.
    class_name : str or None
        Class whose methods are listed; None for the public functions of the files.

    Returns
    -------
    text : str
        Markdown section.
    """
    rows = []
    for file in files:
        body = ast.parse((root / file).read_text(encoding="utf-8")).body
        if class_name:
            body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == class_name).body
        rows += [f"| `{Path(file).name}` | `{c4.signature(n).replace('|', chr(92) + '|')}` | {cell(c4.doc_parts(n)[0])} |"
                 for n in body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
    return f"## {title}\n\n{callers}。\n\n| 文件 | 函数 | 做什么 |\n| --- | --- | --- |\n" + "\n".join(rows) + "\n"


def render(root, modules, uses, c4):
    """
    The Markdown file.

    Parameters
    ----------
    root : Path
        Repository root.
    modules, uses : dict
        Outputs of read_modules and find_uses.
    c4 : module
        Output of load_c4.

    Returns
    -------
    text : str
        One section per container that others use, in the order of DIAGRAMS, then INTERFACES.
    """
    parts, unused = [HEAD], []
    for owner, _, folder, _, _ in c4.DIAGRAMS.values():
        rows = []
        for (module, name), callers in sorted(uses.items()):
            if modules[module]["owner"] != owner:
                continue
            node = modules[module]["defs"][name]
            summary, sections = c4.doc_parts(node)
            label = c4.signature(node) if isinstance(node, ast.FunctionDef) else f"class {name}"
            errors = "、".join(f"`{error}`" for error, _, _ in sections.get("Raises", []))
            rows.append(f"| `{module.removeprefix('oxs.')}` | `{' '.join(label.split()).replace('|', chr(92) + '|')}` | "
                        f"{cell(summary)} | {errors} | {'、'.join(sorted(callers))} |")
        if rows:
            parts.append(f"## {owner} `{folder}`\n\n| 文件 | 函数或类 | 做什么 | 出错 | 谁在用 |\n| --- | --- | --- | --- | --- |\n"
                         + "\n".join(rows) + "\n")
        else:
            unused.append(owner)
    if unused:
        parts.append(f"## 没有被别的 container 导入的\n\n{'、'.join(unused)}。策略研究和基金从命令行启动；策略包由策略加载在运行时导入，接口见最后一节。\n")
    parts += [interface_section(root, c4, *interface) for interface in INTERFACES]
    return "\n".join(parts)


def main():
    """
    Write internal-functions.md.
    """
    root = Path(sys.argv[1]).resolve()
    c4 = load_c4(root)
    modules = read_modules(root, c4)
    uses = find_uses(modules)
    (root / OUT).write_text(render(root, modules, uses, c4), encoding="utf-8")
    print(f"wrote {OUT}: {len(uses)} functions and classes used across containers")


# %%
# Command Line
if __name__ == "__main__":
    main()
