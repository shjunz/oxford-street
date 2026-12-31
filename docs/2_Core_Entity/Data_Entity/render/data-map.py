"""
data-map.py - Write the three diagrams that explain data_registry.md and the table of where each entity is stored, in
docs/2_Core_Entity/Data_Entity/.

    R1-R2-domains-entities.svg    the domains and the entities in each
    R3-datasets.svg               the datasets of each layer and the entity each one holds
    R6-traceability.svg           entity -> dataset -> stored object -> steps that write and read it
    data-location.csv             for people: which folder and file each entity is in, one row per place

The diagrams are read from the tables of data_registry.md, so change those and rerun. data-location.csv takes the names from
the D1 diagram and the folders, files and retention from the D3.1 diagram, and stops if an entity of R2 is missing. The tables are read with the functions
of the core-entity deck (core_entity.py) and drawn with the helpers of the functional requirements (build.py). Run by
`make data-map`, which `make data-diagrams` runs too:

    uv run --no-project python docs/2_Core_Entity/Data_Entity/render/data-map.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import csv
import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "render/presentation"))

from core_entity import md_table, registry_sections, scenes  # noqa: E402

# %%
# Constants

# Inputs and outputs, relative to the repository root
DRAWING = Path("docs/1_Functional_requirements/render/build.py")
OUT_DIR = Path("docs/2_Core_Entity/Data_Entity")

# Diagrams data-location.csv is read from
NAMES = Path("docs/3_architecture/Data_architecture/D1_domain/D1-domain-model.puml")
STORAGE = Path("docs/3_architecture/Data_architecture/D3_physical/D3-1-storage-layout.puml")

# Columns of data-location.csv
LOCATION_COLUMNS = ["域", "实体编号", "中文名", "实体", "是什么", "S3 文件夹", "文件", "本机文件夹", "保留多久", "备注"]

# First folder of an S3 key -> folder of the repository it is in; the others have the same path in both
LOCAL = {"gold": "data/gold", "feature": "data/feature", "providers": "data/providers", "research": "data/research",
         "fund_record": "docs/6_fund_record/fund"}

# What the placeholders of a folder are today, so a path can be used as it is, and what to change for the others
TODAY = {"{name}": ("strategy_example", "别的策略：把 strategy_example 换成策略名"),
         "{provider}": ("ibkr", "Fed 的数据：把 ibkr 换成 fed"),
         "{fund}": ("fund_example", "示例基金只在本机，S3 上还没有真实基金")}

# Entities whose files are in the folder of a deployment, not of the strategy (R6)
PER_DEPLOYMENT = re.compile(r"EXE-|STR-[34]$")

# Entities that are only in the git repository, so not on the D3.1 diagram: folder, file, note
IN_GIT = {"STR-7": ("strategy/", "deployments.yaml", "只在 git 仓库")}

# Side margin, width of a group's panel, width of a card, cards per row, in inches
SIDE, PANEL_W, CARD_W, COLUMNS = 0.5, 4.3, 3.9, 3
GAP = 0.12

# One colour per group, in the order of the tables
COLOURS = ["#3A6EA5", "#0F766E", "#B8741A", "#B4483C", "#6A4C93", "#44566C", "#0B3C49", "#7A5C3E"]


# %%
# Reading

def load_module(path):
    """
    Import a script by its path.

    Parameters
    ----------
    path : Path
        Python file.

    Returns
    -------
    module : module
        The loaded module.
    """
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def number(entity_id):
    """
    Domain and number of an entity ID.

    Examples
    --------
    >>> number("STR-3"), number("EXE-10 MarginSnapshot")
    (('STR', 3), ('EXE', 10))
    """
    m = re.match(r"([A-Z]+)-(\d+)", entity_id)
    return m.group(1), int(m.group(2))


# %%
# Drawing

def draw_cards(d, title, subtitle, groups):
    """
    One band per group: its name and notes on the left, one card per member on the right.

    Parameters
    ----------
    d : module
        build.py.
    title, subtitle : str
        Heading and the line under it.
    groups : list of dict
        name, notes (list of str) and cards (list of (heading, line, line)).

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    # Cards without a third line are lower
    card_h = 0.74 if any(second for g in groups for *_, second in g["cards"]) else 0.54

    def height(g):
        rows = -(-len(g["cards"]) // COLUMNS)
        notes = sum(d.text_height(x, PANEL_W - 0.45, 9.5) + 0.03 for x in g["notes"])
        return max(rows * (card_h + GAP) - GAP, 0.35 + notes) + 0.28

    width = 2 * SIDE + PANEL_W + COLUMNS * (CARD_W + GAP)
    page = d.Page(w=width, h=1.4 + sum(height(g) + 0.12 for g in groups) + 0.5)
    page.text(title, SIDE, 0.3, width - 2 * SIDE, size=21, bold=True, color=d.DARK)
    page.text(subtitle, SIDE, 0.84, width - 2 * SIDE, size=11.5, color=d.GRAY)
    y = 1.4
    for g, colour in zip(groups, COLOURS):
        h = height(g)
        page.box(SIDE, y, width - 2 * SIDE, h, d.ROW)
        page.rect(SIDE, y, 0.09, h, colour, zorder=3)
        cy = y + 0.14 + page.text(g["name"], SIDE + 0.25, y + 0.14, PANEL_W - 0.4, size=14, bold=True, color=colour) + 0.03
        for note in g["notes"]:
            cy += page.text(note, SIDE + 0.25, cy, PANEL_W - 0.45, size=9.5) + 0.03
        for i, (head, first, second) in enumerate(g["cards"]):
            x = SIDE + PANEL_W + (i % COLUMNS) * (CARD_W + GAP)
            cy = y + 0.14 + (i // COLUMNS) * (card_h + GAP)
            page.box(x, cy, CARD_W, card_h, d.WHITE, edge=d.LINE, lw=0.8)
            page.text(head, x + 0.12, cy + 0.06, CARD_W - 0.24, size=10.5, bold=True, color=colour, max_lines=1)
            page.text(first, x + 0.12, cy + 0.28, CARD_W - 0.24, size=9, max_lines=1)
            page.text(second, x + 0.12, cy + 0.49, CARD_W - 0.24, size=8.5, color=d.GRAY, max_lines=1)
        y += h + 0.12
    page.text("由 make data-map 从 data_registry.md 生成，改内容时改登记表。", SIDE, y + 0.03, width - 2 * SIDE, size=9.5,
              color=d.GRAY)
    return page


def draw_entities(d, sections):
    """
    R1-R2: every entity in its domain, with what one row of it is.
    """
    domains = md_table(sections["R1"])
    entities = sorted(md_table(sections["R2"]), key=lambda e: number(e["编号"]))
    groups = [{"name": f"{x['ID']} · {x['域']}",
               "notes": [f"真相来源：{x['真相来源']}", f"写入步骤：{x['写入步骤']}"],
               "cards": [(f"{e['编号']}  {e['实体'].split('（')[0]}", "一行 = " + e["粒度"].split("（")[0], "")
                         for e in entities if e["域"] == x["ID"]]} for x in domains]
    return draw_cards(d, f"R1–R2 · {len(domains)} 个域，{len(entities)} 个实体",
                      "编号 = 域-序号，例如 STR-3 是域 STR（策略与调仓）的第 3 个实体 Run。同一个编号在所有图、数据字典和登记表里指同一个实体。",
                      groups)


def draw_datasets(d, sections):
    """
    R3: every dataset in its layer, with the entity it holds and how often it changes.
    """
    datasets = md_table(sections["R3"])
    layers = list(dict.fromkeys(x["层"] for x in datasets))
    groups = []
    for layer in layers:
        rows = [x for x in datasets if x["层"] == layer]
        groups.append({"name": layer, "notes": [f"{len(rows)} 个数据集"],
                       "cards": [(x["数据集"], x["实现的实体"].replace("—（外部 ", "来自外部系统（"),
                                  "更新：" + x["更新频率"]) for x in rows]})
    return draw_cards(d, f"R3 · {len(datasets)} 个数据集分在 {len(layers)} 层",
                      "数据集 ID = 层.名字，例如 gold.daily_bar。卡片第二行是它保存的实体，第三行是什么时候更新。", groups)


def draw_trace(d, root, sections):
    """
    R6: one row per entity, from the dataset to the stored object and the steps, grouped by domain.
    """
    rows = md_table(sections["R6"])
    names = {x["ID"]: x["域"] for x in md_table(sections["R1"])}
    cols = [d.Col("实体", 2.9, lambda r: r["实体"], bold=True, color=d.DARK),
            d.Col("数据集", 2.9, lambda r: r["数据集（D4.2）"], color=d.TEAL),
            d.Col("存放在哪（S3 key）", 5.6, lambda r: r["存放对象（D3.1）"]),
            d.Col("由哪一步写", 2.1, lambda r: r["写"], bold=True), d.Col("哪些步骤读", 3.0, lambda r: r["读"])]
    groups = []
    for key, name in names.items():
        mine = sorted((r for r in rows if number(r["实体"])[0] == key), key=lambda r: number(r["实体"]))
        groups.append((f"{key} · {name}", d.paginate(cols, mine, 0, 10, bottom=10 ** 6)[0]))
    assert sum(len(page) for _, page in groups) == len(rows), "R6 row outside the domains of R1"
    width, band = sum(c.w for c in cols) + 2 * d.M, 0.42
    prefixes = {p for r in rows for p in re.findall(r"\b([A-Z]{2})\d", r["写"] + r["读"])}
    used = [f"{p} {name}" for p, (name, _) in scenes(root).items() if p in prefixes]
    note = "步骤前缀：" + "、".join(used) + "。每一步做什么见 workflow_registry.md 的 R4。"
    note_h = d.text_height(note, width - 2 * d.M, 11)
    top = 0.8 + note_h + 0.1
    page = d.Page(w=width, h=top + sum(band + 0.34 + sum(h for _, h in p) + 0.2 for _, p in groups) + 0.5)
    page.text("R6 · 每个实体存在哪、由哪一步写、谁来读", d.M, 0.25, width - 2 * d.M, size=20, bold=True, color=d.DARK)
    page.text(note, d.M, 0.76, width - 2 * d.M, size=11, color=d.GRAY)
    y = top
    for name, table in groups:
        page.text(name, d.M, y, width - 2 * d.M, band, size=13, bold=True, color=d.TEAL, valign="middle")
        y = d.draw_table(page, cols, table, y + band, size=10) + 0.2
    page.text("由 make data-map 从 data_registry.md 生成，改内容时改登记表。实盘的实体按 deployment 存放，规则见 R6 的说明。", d.M,
              y + 0.03, width - 2 * d.M, size=9.5, color=d.GRAY)
    return page


# %%
# Location Table

def place(prefix, text):
    """
    Folder and file of one line of a file box on the D3.1 diagram.

    Examples
    --------
    >>> place("gold/", "daily_bar/year={YYYY}/daily_bar.parquet")
    ('gold/daily_bar/year={YYYY}/', 'daily_bar.parquet')
    >>> place("providers/{provider}/", "metadata/fields.csv、codes.csv")
    ('providers/{provider}/metadata/', 'fields.csv、codes.csv')
    >>> place("gold/", "每个 .parquet 旁边的同名 .json")
    ('gold/', '每个 .parquet 旁边的同名 .json')
    """
    first, *others = text.split("、")
    folder, slash, file = first.rpartition("/")
    return prefix + folder + slash, "、".join([file, *others])


def location_rows(root, sections):
    """
    Where each entity is stored, from the D1 and D3.1 diagrams.

    Parameters
    ----------
    root : Path
        Repository root.
    sections : dict
        Sections of data_registry.md.

    Returns
    -------
    rows : list of dict
        LOCATION_COLUMNS -> text, one per entity and place, in the order of R1 and the entity numbers.

    Raises
    ------
    ValueError
        If an entity of R2 has no name on D1 or no place on D3.1.
    """
    names = {}
    # A row of a domain's table: number | Chinese name, English name | what it is
    for key, name, meaning in re.findall(r"^\| ([A-Z]+-\d+) \| (.+) \w+ \| (.+) \|$", (root / NAMES).read_text(), re.M):
        names[key] = name, meaning

    # Folder cards hold the entity and file boxes; arrows join an entity box to its file box
    places, prefix, boxes, entities = [], "", {}, {}
    text = (root / STORAGE).read_text()
    for line in text.splitlines():
        if m := re.match(r'\s*package "([^\s"]+)', line):
            prefix = m.group(1)
        elif m := re.match(r'\s*rectangle "(.*)" as (\w+) <<\w+>> <<(entity|file)>>', line):
            (entities if m.group(3) == "entity" else boxes)[m.group(2)] = prefix, m.group(1)
        elif m := re.match(r"(\w+) --> (\w+)$", line):
            label = entities[m.group(1)][1]
            folder, box = boxes[m.group(2)]
            *files, kept = re.sub(r"</?(b|color[^>]*)>", "", box).split("\\n")
            scope = re.search(r"（(.+)）", label)
            for key in re.findall(r"[A-Z]{3}-\d+", label):
                places += [(key, *place(folder, re.sub(r"^[A-Z]{3}-[^　]*　", "", f)), kept.removeprefix("保留："),
                            scope.group(1) if scope else "") for f in files]
    places += [(key, folder, file, "永不删除", note) for key, (folder, file, note) in IN_GIT.items()]

    entities = {e["编号"]: e for e in md_table(sections["R2"])}
    missing = sorted(set(entities) - {p[0] for p in places} | set(entities) - set(names))
    if missing:
        raise ValueError(f"{', '.join(missing)}: in R2 of data_registry.md, but not on {NAMES.name} or {STORAGE.name}")
    domains = {x["ID"]: x["域"] for x in md_table(sections["R1"])}
    order = list(domains)
    rows = []
    for key, folder, file, kept, note in sorted(places, key=lambda p: (order.index(number(p[0])[0]), number(p[0])[1], p[1])):
        notes = [note] if note else []
        if "只在 fed" in note:
            folder = folder.replace("{provider}", "fed")
        for token, (value, change) in TODAY.items():
            if token in folder:
                folder = folder.replace(token, value)
                notes.append(change)
        if PER_DEPLOYMENT.match(key):
            notes.append("以后新建的 deployment 在 strategy/{策略}/deployments/{id}/records/")
        if key == "STR-4":
            notes.append("和 STR-3 在同一个文件里")
        top, _, rest = folder.partition("/")
        local = "—" if top == "accounts" else f"{LOCAL.get(top, top)}/{rest}"
        rows.append(dict(zip(LOCATION_COLUMNS, [
            domains[number(key)[0]], key, names[key][0], entities[key]["实体"].split("（")[0], names[key][1],
            "—" if key in IN_GIT else folder, file, local, kept, "；".join(notes)])))
    return rows


# %%
# Command Line

def main(argv=None):
    """
    Write the three SVGs and data-location.csv.

    Parameters
    ----------
    argv : list of str or None
        Arguments. sys.argv[1:] if None.

    Returns
    -------
    code : int
        0 on success.
    """
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", type=Path, help="repository root")
    parser.add_argument("--preview", type=Path, help="also write each diagram as a PNG into this folder")
    args = parser.parse_args(argv)
    d = load_module(args.root / DRAWING)
    sections = registry_sections(args.root)
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    for name, page in [("R1-R2-domains-entities", draw_entities(d, sections)), ("R3-datasets", draw_datasets(d, sections)),
                       ("R6-traceability", draw_trace(d, args.root, sections))]:
        page.save_svg(args.root / OUT_DIR / f"{name}.svg")
        print(f"wrote {OUT_DIR / name}.svg")
    # With a byte order mark, so Excel reads the Chinese text
    with open(args.root / OUT_DIR / "data-location.csv", "w", encoding="utf-8-sig", newline="") as f:
        table = csv.DictWriter(f, LOCATION_COLUMNS, lineterminator="\n")
        table.writeheader()
        table.writerows(location_rows(args.root, sections))
    print(f"wrote {OUT_DIR}/data-location.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
