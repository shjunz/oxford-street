"""
ci-cd.py - Write docs/5_CICD/ci-cd-overview.svg: how the roles work together on one feature
update, from the requirement to the check after deployment.

The steps, what each role does in them and what is automated today are written here (STEPS, ACTIONS); they follow
section 4 (release process) of docs/3_architecture/Infra_architecture/I2_Compute/README.md, so change them together.
Everything else is read:

    requirements.yaml         number of requirements each role is accountable for, works on and accepts
    workspace.dsl             the role that signs off each code file, counted per module (module_owners of role-map.py)

Run by `make role-diagram`:

    uv run --no-project python docs/5_CICD/render/ci-cd.py <repo root> [--preview <folder>]
"""

# %%
# Imports
import argparse
import importlib.util
import sys
from pathlib import Path

# %%
# Constants

# Inputs and output, relative to the repository root
ROLE_MAP = Path("docs/5_CICD/render/role-map.py")
OUT = Path("docs/5_CICD/ci-cd-overview.svg")

# Side margin, width of the role column, of a step and height of a role's lane, in inches
SIDE, LANE_W, STEP_W, LANE_H = 0.5, 2.5, 2.35, 1.0

# How a step runs today: label -> fill and text colour
MODES = {"手动": ("#E0B12E", "#1B2430"), "部分自动": ("#3A6EA5", "#FFFFFF"), "还没有": ("#B4483C", "#FFFFFF")}

# Steps in order: name, how it runs today, today's practice, what would automate it
STEPS = [
    ("提需求", "手动", "想法写进本岗位的 next_update.md，定了再写进 requirements.yaml", "不变，由人决定"),
    ("定范围和接口", "手动", "说清改哪些模块，模块之间的接口和字段变不变", "不变，由人决定"),
    ("写代码和测试", "手动", "在功能 branch 上写，测试在本机跑", "不变，由人写"),
    ("自动检查", "还没有", "没有 CI；要通过哪些检查没定（PD-20）", "已列入需求：每个 PR 自动跑 pytest 和 cdk synth"),
    ("按模块验收", "手动", "验收岗位已登记，PR 不会自动通知他们", "next_update 已有 CODEOWNERS；建议：代码也按登记表自动请人 review"),
    ("合并和构建", "手动", "合并到 main，在本机构建并推送 image", "建议：合并后自动构建，仍用 git sha 做 tag"),
    ("部署", "手动", "在本机看 cdk diff，收盘后或周末 cdk deploy", "建议：有人批准后自动部署，时间限制不变"),
    ("上线后确认", "部分自动", "失败发告警邮件，业务结果由各岗位看；做完移进 history/ 记贡献", "不变，业务结果由人确认"),
]

# What a role does in a step: step index -> role key -> text; replaces or adds to what lane_actions reads
ACTIONS = {
    0: {"Product": "汇总各岗位的需求，定优先级和时段"},
    1: {"Architect": "定改哪些模块；接口或字段变了，先告诉用到它的岗位"},
    3: {"Developer": "建立并维护 CI；检查没通过就回到第 3 步"},
    5: {"Developer": "合并 PR，构建和推送 image"},
    6: {"PM": "策略上线或换版本时，决定是否上线", "Developer": "核对 cdk diff，部署有变化的 stack",
        "Account": "动用真实资金前批准"},
    7: {"Researcher": "数据按时更新，数值正确", "PM": "目标权重和报告符合预期", "Risk": "风控、对账正常，实盘和仿真的差异能解释",
        "Trader": "订单、成交和换月正常", "Product": "更新需求的实现状态", "Developer": "任务退出码和告警正常；出错就回滚"},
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


def lane_actions(groups, requirements, to_key, modules):
    """
    ACTIONS with the steps that come from the registries: requirements per role, and the modules it signs off.

    Parameters
    ----------
    groups : list of dict
        Output of role_groups of role-map.py.
    requirements : list of dict
        `requirements` of requirements.yaml.
    to_key : dict
        Role id of requirements.yaml -> role key.
    modules : dict
        Output of module_owners of role-map.py.

    Returns
    -------
    actions : dict
        Step index -> role key -> text.
    """
    actions = {i: {} for i in range(len(STEPS))}
    for g in groups:
        key = g["key"]
        if g["requirements"]:
            actions[0][key] = f"写目标和验收标准（负责 {len(g['requirements'])} 条需求）"
        work = sum(key in [to_key[x] for x in r["R"]] for r in requirements)
        if work:
            actions[2][key] = f"写代码或做研究（动手做 {work} 条需求）"
        signs = [name for name, roles in modules.items() if key in roles]
        accepts = sum(to_key[r["acceptor"]] == key for r in requirements)
        if signs or accepts:
            actions[4][key] = "验收 " + "、".join(signs) if signs else f"验收 {accepts} 条需求的结果"
    return {i: {**found, **ACTIONS.get(i, {})} for i, found in actions.items()}


# %%
# Drawing

def draw(d, groups, actions, modules, total):
    """
    One lane per role, one column per step, then what happens on failure and who signs off each module.

    Parameters
    ----------
    d : module
        build.py of the functional requirements.
    groups : list of dict
        Output of role_groups of role-map.py.
    actions : dict
        Output of lane_actions.
    modules : dict
        Output of module_owners of role-map.py.
    total : int
        Number of requirements.

    Returns
    -------
    page : build.Page
        The drawn page.
    """
    top, x0 = 3.0, SIDE + LANE_W
    lanes = top + LANE_H * len(groups)
    page = d.Page(w=x0 + STEP_W * len(STEPS) + SIDE, h=lanes + 6.35)
    width = page.w - 2 * SIDE
    page.text("一次功能更新，各岗位怎么合作完成 CI/CD", SIDE, 0.3, width, size=22, bold=True, color=d.DARK)
    page.text("从左到右 8 步。第 1、5、8 步各岗位各自完成自己的部分；第 4 步还没有，第 6、7 步靠 Developer 手动做，"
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
    for n, g in enumerate(groups):
        y = top + n * LANE_H
        page.rect(SIDE, y, width, LANE_H - 0.06, d.ROW)
        page.rect(SIDE, y, 0.09, LANE_H - 0.06, g["colour"], zorder=3)
        page.text(g["short"], SIDE + 0.22, y + 0.2, LANE_W - 0.3, size=14, bold=True, color=g["colour"])
        if g["name"] != g["short"]:
            page.text(g["name"], SIDE + 0.22, y + 0.5, LANE_W - 0.3, size=9.5, color=d.GRAY)
        for i in range(len(STEPS)):
            text = actions.get(i, {}).get(g["key"])
            if text:
                x = x0 + i * STEP_W + 0.05
                page.box(x, y + 0.08, STEP_W - 0.12, LANE_H - 0.22, d.WHITE, edge=g["colour"], lw=1.2)
                page.text(text, x + 0.1, y + 0.08, STEP_W - 0.32, LANE_H - 0.22, size=10, valign="middle", max_lines=4)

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
    page.text(f"需求一共 {total} 条，一条需求可以有几个岗位动手做。Data Engineer、DevOps、AI / ML Engineer 都算 Developer；"
              "一个人可以兼几个岗位。infra/ 和 tests/ 没有登记逐个文件的验收岗位。由 make role-diagram 生成。",
              SIDE, y + 2.95, width, size=9.5, color=d.GRAY)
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
    role_map = load_module(args.root / ROLE_MAP)
    d, owners = load_module(args.root / role_map.DRAWING), load_module(args.root / role_map.OWNERS)
    data = d.load(args.root)
    groups, to_key = role_map.role_groups(data, args.root)
    # Modules with fewer roles first
    modules = dict(sorted(role_map.module_owners(args.root, owners).items(), key=lambda item: len(item[1])))
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        d.Page.preview_dir = args.preview
    actions = lane_actions(groups, data["requirements"], to_key, modules)
    draw(d, groups, actions, modules, len(data["requirements"])).save_svg(args.root / OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
