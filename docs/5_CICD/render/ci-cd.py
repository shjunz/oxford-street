"""
ci-cd.py - Write docs/5_CICD/ci-cd-overview.svg: how the roles work together on one feature
update, from the requirement to the check after deployment.

The steps, what each role does in them and what is automated today are written here (STEPS, ACTIONS); they follow
section 4 (release process) of docs/3_architecture/Infra_architecture/I2_Compute/README.md, so change them together.
Everything else is read:

    roles.csv                 the roles; those that share a folder (5_Ops) are drawn as one lane
    requirements.yaml         which roles work on requirements and accept them, and the code modules those are in
    workspace.dsl             the role that signs off each code file, counted per module (module_owners of role-map.py)
    6_fund_record/            the reports a role reads after deployment (REPORTS); a missing one stops the script

Run by `make role-diagram`:

    uv run --no-project python docs/5_CICD/render/ci-cd.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import importlib.util
import sys
from collections import Counter
from pathlib import Path

# %%
# Constants

# Inputs and output, relative to the repository root
ROLE_MAP = Path("docs/5_CICD/render/role-map.py")
OUT = Path("docs/5_CICD/ci-cd-overview.svg")
REPORT_DIR = Path("docs/6_fund_record")

# Side margin, width of the role column, of a step and least height of a role's lane, in inches
SIDE, LANE_W, STEP_W, LANE_H = 0.5, 2.5, 2.35, 1.5

# Lane of the developers and the module only it writes; a module it writes together with another role is listed at that
# role only
DEVELOPERS, PLATFORM = "Ops", "infra"

# How a step runs today: label -> fill and text colour
MODES = {"手动": ("#E0B12E", "#1B2430"), "部分自动": ("#3A6EA5", "#FFFFFF"), "还没有": ("#B4483C", "#FFFFFF")}

# Steps in order: name, how it runs today, today's practice, what would automate it
STEPS = [
    ("提需求", "手动", "想法写进本岗位的 next_update.md，定了再写进 requirements.yaml", "不变，由人决定"),
    ("定范围和接口", "手动", "说清改哪些模块，模块之间的接口和字段变不变", "不变，由人决定"),
    ("写代码和测试", "手动", "在功能 branch 上写下面的模块，测试写进 tests/，在本机跑", "不变，由人写"),
    ("自动检查", "还没有", "CI 已写好，还没合并和启用；现在靠本机跑测试", "启用后：每个 PR 自动跑测试；GitHub 用户名齐了，再检查有没有改到别人负责的文件"),
    ("按模块验收", "手动", "验收岗位已登记，PR 不会自动通知他们", "建议：按登记表自动请人 review"),
    ("合并和构建", "手动", "合并到 main，在本机构建并推送 image", "建议：合并后自动构建，仍用 git sha 做 tag"),
    ("部署", "手动", "在本机看 cdk diff，收盘后或周末 cdk deploy", "建议：有人批准后自动部署，时间限制不变"),
    ("上线后确认", "部分自动", "失败发告警邮件；各岗位看下面的 report，做完移进 history/", "不变，业务结果由人确认"),
]

# Reports a role can be sent to: name on the chart -> file in REPORT_DIR (* for the dates in its name)
REPORTS = {
    "AWS dashboard OXS-Infra": "infra/OXS-Infra.pdf",
    "AWS dashboard OXS-Strategy": "fund/fund_example/S01_futures_momentum/aws_dashboard/OXS-Strategy.pdf",
    "实盘报告 live-trading.pdf": "fund/fund_example/S01_futures_momentum/live_report/*-live-trading.pdf",
    "归因 performance-attribution.csv": "fund/fund_example/S01_futures_momentum/live_report/performance-attribution.csv",
}

# Step 8: lane key -> reports to read and what to look at; the numbers are the dashboard's sections
READS = {
    "Account": [("实盘报告 live-trading.pdf", "实盘收益、回撤")],
    "Researcher": [("AWS dashboard OXS-Strategy", "第 04 节 数据按时更新"), ("实盘报告 live-trading.pdf", "实盘和回测的差异")],
    "PM": [("AWS dashboard OXS-Strategy", "第 03 节 目标权重、总敞口"), ("实盘报告 live-trading.pdf", "收益、Sharpe")],
    "Risk": [("AWS dashboard OXS-Strategy", "第 07 节 风控、第 10 节 对账"),
             ("归因 performance-attribution.csv", "实盘减仿真的归因")],
    "Trader": [("AWS dashboard OXS-Strategy", "第 08 节 订单、滑点"), ("实盘报告 live-trading.pdf", "每笔成交")],
    "Ops": [("AWS dashboard OXS-Infra", "第 01 节 任务结果、第 13 节 告警和错误")],
}

# What a lane does in a step: step index -> lane key -> text; added to what lane_actions reads
ACTIONS = {
    0: {"Ops": "汇总各岗位需求"},
    1: {"Ops": "定改哪些模块；接口或字段变了，先告诉用到它的岗位"},
    3: {"Ops": "建立并维护 CI：测试没通过就拦下；改到别人负责的文件也拦下，负责的岗位批准后才能合并"},
    5: {"Ops": "llx 批准每个 PR；合并后构建和推送 image"},
    6: {"PM": "策略上线或换版本时，决定是否上线", "Ops": "核对 cdk diff，部署有变化的 stack",
        "Account": "动用真实资金前批准"},
}

# What happens when a step fails
FAILURES = [
    ("检查或验收没通过", "回到第 3 步，在同一个 branch 上改完再重新检查，不合并"),
    ("上线后不正常", "用上一个 git sha 重新部署 oxs-compute，定时任务回到旧 image（AD-39），再从第 3 步修"),
    ("只改策略配置", "同样走这 8 步：策略包和代码装在同一个 image 里，也要重新构建和部署"),
]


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


def merge_lanes(groups, to_key, modules):
    """
    Merge the roles that share a folder into one lane named after the folder, e.g. 5_Ops -> Ops.

    Parameters
    ----------
    groups : list of dict
        Output of role_groups of role-map.py.
    to_key : dict
        Role id of requirements.yaml -> role key.
    modules : dict
        Output of module_owners of role-map.py.

    Returns
    -------
    lanes : list of dict
        key, name, short, colour and requirements, in the order of roles.csv.
    to_lane : dict
        Role id of requirements.yaml -> lane key.
    lane_modules : dict
        Module name -> Counter of lane key -> number of files, modules with fewer lanes first.
    """
    folders = {}
    for g in groups:
        folders.setdefault(g["folder"], []).append(g)
    lanes, lane_of = [], {}
    for folder, members in folders.items():
        lane = members[-1]
        if len(members) > 1:
            short = folder.split("_", 1)[1]
            lane = {**lane, "key": short, "short": short, "name": "、".join(g["name"] for g in members),
                    "requirements": [r for g in members for r in g["requirements"]]}
        lanes.append(lane)
        lane_of.update({g["key"]: lane["key"] for g in members})
    lane_modules = {}
    for name, roles in modules.items():
        lane_modules[name] = Counter()
        for key, count in roles.items():
            lane_modules[name][lane_of[key]] += count
    return (lanes, {role: lane_of[key] for role, key in to_key.items()},
            dict(sorted(lane_modules.items(), key=lambda item: len(item[1]))))


# One numbered line per module
def module_list(names):
    return "\n".join(f"模块 {n}：{name}" for n, name in enumerate(names, 1))


def check_reports(root):
    """
    Stop if a report of REPORTS is not in REPORT_DIR.

    Parameters
    ----------
    root : Path
        Repository root.

    Raises
    ------
    FileNotFoundError
        If a report has no file.
    """
    missing = [file for file in REPORTS.values() if not any((root / REPORT_DIR).glob(file))]
    if missing:
        raise FileNotFoundError(f"{REPORT_DIR} 里没有 {'、'.join(missing)}，改 ci-cd.py 的 REPORTS 和 READS")


def lane_actions(lanes, requirements, to_lane, modules, code):
    """
    ACTIONS with the steps that are read: the modules each lane works on and signs off, and the reports it reads.

    Parameters
    ----------
    lanes : list of dict
        Lanes of merge_lanes.
    requirements : list of dict
        `requirements` of requirements.yaml.
    to_lane : dict
        Role id of requirements.yaml -> lane key.
    modules : dict
        Module name -> Counter of lane key -> number of files.
    code : dict
        Requirement id -> names of the src/, strategy/ and infra/ modules its code is in.

    Returns
    -------
    actions : dict
        Step index -> lane key -> text.
    """
    actions = {i: {} for i in range(len(STEPS))}
    works = {lane["key"]: [r for r in requirements if lane["key"] in [to_lane[x] for x in r["R"]]] for lane in lanes}
    writes = {key: {name for r in found for name in code[r["id"]]} for key, found in works.items()}
    shared = set().union(*(found for key, found in writes.items() if key != DEVELOPERS)) - {PLATFORM}
    for lane in lanes:
        key = lane["key"]
        actions[0][key] = "提需求"
        mine = writes[key] - shared if key == DEVELOPERS else writes[key] - {PLATFORM}
        if mine:
            actions[2][key] = module_list(name for name in [*modules, PLATFORM] if name in mine)
        elif works[key]:
            actions[2][key] = "没有模块，只写规则和流程文档"
        actions[7][key] = "\n".join(f"{report}：\n{look}" for report, look in READS[key])
        signs = [name for name, found in modules.items() if key in found]
        if signs:
            actions[4][key] = module_list(signs)
        elif any(to_lane[r["acceptor"]] == key for r in requirements):
            actions[4][key] = "没有模块，只看结果"
    return {i: {**found, **ACTIONS.get(i, {})} for i, found in actions.items()}


# %%
# Drawing

def draw(d, groups, actions, modules):
    """
    One lane per role, one column per step, then what happens on failure and who signs off each module.

    Parameters
    ----------
    d : module
        build.py of the functional requirements.
    groups : list of dict
        Lanes of merge_lanes.
    actions : dict
        Output of lane_actions.
    modules : dict
        Module name -> Counter of lane key -> number of files.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    top, x0 = 3.0, SIDE + LANE_W
    heights = [max([LANE_H, *(d.text_height(found[g["key"]], STEP_W - 0.32, 10) + 0.4 for found in actions.values()
                              if g["key"] in found)]) for g in groups]
    lanes = top + sum(heights)
    module_rows = -(-len(modules) // 4) * 0.7  # four cards per row
    page = d.Page(w=x0 + STEP_W * len(STEPS) + SIDE, h=lanes + 4.25 + module_rows)
    width = page.w - 2 * SIDE
    page.text("一次功能更新，各岗位怎么合作完成 CI/CD", SIDE, 0.3, width, size=22, bold=True, color=d.DARK)
    page.text("从左到右 8 步。第 1、3、5、8 步各岗位各自完成自己的部分；第 4 步还没有，第 6、7 步靠 Ops 手动做，"
              "是 CI/CD 要自动化的部分", SIDE, 0.87, width, size=12.5, color=d.GRAY)

    # Step heads: number and name on an arrow, how it runs today, today's practice
    for i, (name, mode, today, _) in enumerate(STEPS):
        x = x0 + i * STEP_W
        page.box(x + 0.05, 1.4, STEP_W - 0.3, 0.44, d.DARK)
        page.text(f"{i + 1} {name}", x + 0.05, 1.4, STEP_W - 0.3, 0.44, size=12.5, bold=True, color=d.WHITE,
                  align="center", valign="middle")
        if i < len(STEPS) - 1:
            page.arrow(x + STEP_W - 0.24, 1.62, x + STEP_W + 0.04, 1.62, color=d.DARK, lw=1.8)
        fill, colour = MODES[mode]
        page.tag(x + 0.05, 1.95, mode, fill, size=9.5, color=colour, h=0.24)
        page.text(today, x + 0.05, 2.25, STEP_W - 0.25, size=10, max_lines=3)
    page.text("步骤", SIDE, 1.4, LANE_W, 0.44, size=12.5, bold=True, color=d.DARK, valign="middle")
    page.text("现在怎么做", SIDE, 1.93, LANE_W, size=12.5, bold=True, color=d.DARK)

    # Lanes: one filled box per action
    y = top
    for g, h in zip(groups, heights, strict=True):
        page.rect(SIDE, y, width, h - 0.06, d.ROW)
        page.rect(SIDE, y, 0.09, h - 0.06, g["colour"], zorder=3)
        page.text(g["short"], SIDE + 0.22, y + 0.2, LANE_W - 0.3, size=14, bold=True, color=g["colour"])
        if g["name"] != g["short"]:
            page.text(g["name"], SIDE + 0.22, y + 0.5, LANE_W - 0.3, size=9.5, color=d.GRAY)
        for i in range(len(STEPS)):
            text = actions[i].get(g["key"])
            if text:
                x = x0 + i * STEP_W + 0.05
                page.box(x, y + 0.08, STEP_W - 0.12, h - 0.22, d.WHITE, edge=g["colour"], lw=1.2)
                page.text(text, x + 0.1, y + 0.08, STEP_W - 0.32, h - 0.22, size=10, valign="middle")
        y += h

    # What each step becomes
    y = lanes + 0.1
    page.rect(SIDE, y, width, 0.85, d.TINT)
    page.text("以后怎么做", SIDE + 0.22, y, LANE_W - 0.3, 0.85, size=12.5, bold=True, color=d.TEAL, valign="middle")
    for i, (*_, later) in enumerate(STEPS):
        kept = later.startswith("不变")
        page.text(later, x0 + i * STEP_W + 0.1, y, STEP_W - 0.25, 0.85, size=10, valign="middle", bold=not kept,
                  color=d.GRAY if kept else d.TEAL)

    # Failures
    y += 1.15
    page.text("特殊情况", SIDE, y, width, size=14, bold=True, color=d.DARK)
    w = width / len(FAILURES)
    for i, (head, text) in enumerate(FAILURES):
        body = page.card(SIDE + i * w, y + 0.36, w - 0.15, 1.0, head, fill=d.ROW, head_size=11.5)
        page.text(text, SIDE + i * w + 0.18, body, w - 0.5, size=10.5)

    # Sign-off per module
    y += 1.7
    single = sum(len(roles) == 1 for roles in modules.values())
    page.text(f"改一个模块要找几个岗位验收：{len(modules)} 个模块里 {single} 个只有一个岗位，{len(modules) - single} 个有两个以上",
              SIDE, y, width, size=14, bold=True, color=d.DARK)
    page.text("只有一个岗位的模块可以由这个岗位独立验收；有两个以上的，要看改到哪个文件，是拆分时先看的地方。数字是验收的文件数",
              SIDE, y + 0.31, width, size=11, color=d.GRAY)
    of_role = {g["key"]: g for g in groups}
    w, h = width / 4, 0.62
    for i, (name, roles) in enumerate(modules.items()):
        x, cy = SIDE + i % 4 * w, y + 0.72 + i // 4 * (h + 0.08)
        page.box(x, cy, w - 0.12, h, d.ROW)
        page.text(name, x + 0.15, cy + 0.05, w - 0.4, size=11, bold=True, color=d.DARK)
        cx = x + 0.15
        for key, count in roles.most_common():
            cx += page.tag(cx, cy + 0.32, f"{of_role[key]['short']} {count}", of_role[key]["colour"], size=9, h=0.23) + 0.08
    notes = ["Ops 包括 Product Manager、Architect 和 Developer（Data Engineer、DevOps、AI / ML Engineer 都算 Developer）；"
             "一个人可以兼几个岗位。infra/ 和 tests/ 没有登记逐个文件的验收岗位。",
             "第 3 步的模块取自 requirements.yaml，和 Developer 合作写的只列在业务岗位；第 8 步的 AWS dashboard 在 CloudWatch 上看，"
             "样例在 docs/6_fund_record/。由 make role-diagram 生成。"]
    for i, note in enumerate(notes):
        page.text(note, SIDE, y + 0.82 + module_rows + i * 0.2, width, size=9.5, color=d.GRAY)
    return page


# %%
# Command Line

def main(argv=None):
    """
    Write the SVG.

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
    parser.add_argument("--preview", type=Path, help="also write the chart as a PNG into this folder")
    args = parser.parse_args(argv)
    check_reports(args.root)
    role_map = load_module(args.root / ROLE_MAP)
    d, owners = load_module(args.root / role_map.DRAWING), load_module(args.root / role_map.OWNERS)
    data = d.load(args.root)
    groups, to_key = role_map.role_groups(data, args.root)
    lanes, to_lane, modules = merge_lanes(groups, to_key, role_map.module_owners(args.root, owners))
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    names = {folder: name for folder, name, part in d.MODULES if part != "tests"}
    code = {r["id"]: [names[f] for f in d.code_modules(r) if f in names] for r in data["requirements"]}
    actions = lane_actions(lanes, data["requirements"], to_lane, modules, code)
    draw(d, lanes, actions, modules).save_svg(args.root / OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
