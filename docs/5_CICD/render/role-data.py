"""
role-data.py - Write data.svg in docs/5_CICD/<role>/: which data each role looks at, the question each one answers, where
the file is and which fields to read first. Roles that share a folder in roles.csv (5_Ops) share one file, one section
per role.

Which role looks at what is decided in role-data.csv; everything else is read, so change the sources and rerun:

    role-data.csv             role, when it looks, the question, the entity and the fields to read first with a short meaning
    data-dictionary.csv       the name of each entity and its fields
    data_registry.md          R6: the stored object of each entity

An entity or a field that is not in the dictionary, or a role without data, stops the run. Drawn with the helpers of
role-map.py and of the functional requirements (build.py). Run by `make role-diagram`:

    uv run --no-project python docs/5_CICD/render/role-data.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import csv
import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "render/presentation"))

from core_entity import md_table, registry_sections  # noqa: E402

# %%
# Constants

# Inputs and outputs, relative to the repository root
ROLE_MAP = Path("docs/5_CICD/render/role-map.py")
ROLE_DATA = Path("docs/2_Core_Entity/Role_Entity/role-data.csv")
DICTIONARY = Path("docs/2_Core_Entity/Data_Entity/data-dictionary.csv")
OUT_DIR = Path("docs/5_CICD")

# Stored object of an entity whose R6 row names another row, a folder or several files: the file to open
STORED = {"STR-4": "strategy/{name}/records/{exec_session}T{HHMM}-rebalance.json",
          "STR-7": "strategy/deployments.yaml（Git 仓库，不在 S3）",
          "CAT-2": "providers/{provider}/metadata/datasets.csv",
          "CAT-4": "providers/{provider}/metadata/field_map.csv",
          "CAT-6": "providers/{provider}/bronze/{dataset}/{download_date}_{filters}.json",
          "CAT-9": "providers/{provider}/_meta/audit/{run_id}.json；strategy/{name}/_meta/audit/{run_id}.json；"
                   "research/_meta/audit/{run_id}.json",
          "CAT-11": "strategy/{name}/records/backtest-returns.csv"}

# Side margin and the columns: heading, note and width in inches
SIDE = 0.5
COLUMNS = [("要回答的问题", "", 3.7), ("看哪个数据", "编号和名字同 data-dictionary.csv", 2.9),
           ("先看这几个字段", "字段名和含义", 5.0), ("文件在哪", "没有另外注明的都在 S3", 5.2)]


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


def read_csv(path):
    """
    Rows of a CSV file, with or without a byte order mark.
    """
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def stored_objects(root):
    """
    Stored object of each entity.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    found : dict
        Entity number -> first path of its first row in R6.
    """
    found = {}
    for row in md_table(registry_sections(root)["R6"]):
        path = re.split("[；（]| \\+ ", row["存放对象（D3.1）"])[0].strip()
        for number in re.findall(r"[A-Z]{3}-\d+", row["实体"]):
            found.setdefault(number, path)
    # The files of a fund are also on the computer that runs the report, in another folder
    found = {n: f"{path}（S3）；本机在 docs/6_fund_record/fund/{{fund}}/" if n.startswith("FND") else path for n, path in found.items()}
    return found | STORED


def role_rows(root, keys):
    """
    Rows of role-data.csv with what the dictionary and the registry say about each entity.

    Parameters
    ----------
    root : Path
        Repository root.
    keys : list of str
        Tags of roles.csv.

    Returns
    -------
    rows : dict
        Role tag -> list of dict: when, question, number, entity, fields (text), path and note.

    Raises
    ------
    ValueError
        If a role, an entity or a field is unknown, or a role has no row.
    """
    names, fields = {}, {}
    for row in read_csv(root / DICTIONARY):
        names.setdefault(row["实体编号"], row["实体"])
        fields.setdefault(row["实体编号"], set()).add(row["字段"])
    paths, rows, problems = stored_objects(root), {key: [] for key in keys}, []
    for n, row in enumerate(read_csv(root / ROLE_DATA), 2):
        key, number = row["tag 代码"], row["实体编号"]
        wanted = [field.split(" ")[0] for field in row["先看的字段"].split("；")]
        if key not in rows:
            problems.append(f"第 {n} 行：roles.csv 里没有 {key}")
        elif number not in names or number not in paths:
            problems.append(f"第 {n} 行：数据字典或 R6 里没有 {number}")
        elif missing := [f for f in wanted if f not in fields[number]]:
            problems.append(f"第 {n} 行：{number} {names[number]} 没有字段 {'、'.join(missing)}")
        else:
            rows[key].append({"when": row["什么时候看"], "question": row["要回答的问题"], "number": number,
                              "entity": names[number], "fields": row["先看的字段"].replace("；", " · "),
                              "path": paths[number], "note": row["现状"]})
    problems += [f"{key} 没有要看的数据" for key, found in rows.items() if not found]
    if problems:
        raise ValueError(f"{ROLE_DATA}：" + "；".join(problems))
    return rows


# %%
# Drawing

def draw_data(d, chart, role, rows):
    """
    data.svg of one role: a band per moment it looks, a row per question.

    Parameters
    ----------
    d : module
        build.py.
    chart : module
        role-map.py.
    role : dict
        One item of role_groups.
    rows : list of dict
        The role's rows of role_rows.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    size, panel, top = 10, 1.7, 2.15
    widths = [w for *_, w in COLUMNS]
    width = 2 * SIDE + panel + sum(widths)
    bands = {}
    for row in rows:
        cells = [row["question"], f"{row['number']} {row['entity']}", row["fields"], row["path"]]
        used = max(d.text_height(text, w - 0.2, size) for text, w in zip(cells, widths, strict=True))
        bands.setdefault(row["when"], []).append((row, cells, max(used, 0.45 if row["note"] else 0) + 0.18))
    height = top + sum(sum(h for *_, h in band) + 0.12 for band in bands.values()) + 0.85
    page = d.Page(w=width, h=height)
    chart.draw_title(page, d, role, "该看哪些数据", f"{len(rows)} 个问题，每个问题看一种数据；从上往下看")

    x = SIDE + panel
    page.text("什么时候看", SIDE + 0.25, 1.55, panel, size=12, bold=True, color=d.DARK)
    for head, note, w in COLUMNS:
        page.text(head, x, 1.55, w, size=12, bold=True, color=d.DARK)
        page.text(note, x, 1.81, w, size=9.5, color=d.GRAY)
        x += w

    y = top
    for when, band in bands.items():
        h = sum(used for *_, used in band)
        page.box(SIDE, y, width - 2 * SIDE, h, d.ROW)
        page.rect(SIDE, y, 0.09, h, role["colour"], zorder=3)
        page.text(when, SIDE + 0.25, y + 0.09, panel - 0.35, size=12, bold=True, color=role["colour"])
        for i, (row, cells, used) in enumerate(band):
            if i:
                page.ax.plot([SIDE + panel, width - SIDE - 0.1], [y] * 2, color=d.LINE, linewidth=0.5, zorder=2)
            x = SIDE + panel
            for n, (text, w) in enumerate(zip(cells, widths, strict=True)):
                page.text(text, x, y + 0.09, w - 0.2, size=size, bold=n < 2, color=role["colour"] if n == 1 else d.TEXT)
                x += w
            if row["note"]:
                page.tag(SIDE + panel + widths[0], y + 0.33, row["note"], d.AMBER, size=8.5, h=0.21)
            y += used
        y += 0.12
    page.text("想看全部字段：打开 docs/2_Core_Entity/Data_Entity/data-dictionary.csv，按“实体编号”筛选。路径里的 {name} 是策略名，{fund} 是基金名；"
              "strategy_example 的实盘文件就在 strategy/strategy_example/records/，以后新上线的在 strategy/{name}/deployments/{id}/records/。"
              "由 make role-diagram 生成，改内容时改 role-data.csv。", SIDE, y + 0.03, width - 2 * SIDE, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

def main(argv=None):
    """
    Write data.svg of every role folder.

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
    parser.add_argument("--preview", type=Path, help="also write each chart as a PNG into this folder")
    args = parser.parse_args(argv)
    chart = load_module(args.root / ROLE_MAP)
    d = load_module(args.root / chart.DRAWING)
    groups, _ = chart.role_groups(d.load(args.root), args.root)
    rows = role_rows(args.root, [g["key"] for g in groups])
    pages = {}
    for role in groups:
        pages.setdefault(role["folder"], []).append((role, draw_data(d, chart, role, rows[role["key"]])))
    for folder, drawn in pages.items():
        if args.preview:
            args.preview.mkdir(parents=True, exist_ok=True)
            for role, page in drawn:
                page.fig.savefig(args.preview / f"{role['key']}.png", dpi=80, facecolor=d.WHITE)
        charts = [page for _, page in drawn]
        cover = [chart.draw_cover(d, folder, [role for role, _ in drawn], charts[0].w)] if len(drawn) > 1 else []
        chart.save_pages(cover + charts, args.root / OUT_DIR / folder / "data.svg")
        print(f"wrote {OUT_DIR / folder}/data.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
