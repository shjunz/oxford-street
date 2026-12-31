"""
build.py - Write docs/7_presentation/oxs-architecture_<date>.pdf, the founders' walk-through of the current OXS architecture.

The deck is generated: change the slides here and rerun, do not edit the PDF. It must follow the code and the architecture
docs, but is updated only when a person asks for it: check the slides here first; decks.py puts the date of the last change in the file name. Each page is one 16:9 slide drawn
with matplotlib; positions are in inches from the top-left corner of the slide. Run from the repository root with
`make presentation`, which keeps the matplotlib cache inside the repository:

    MPLCONFIGDIR=docs/render/presentation/.mplconfig uv run --no-project python docs/render/presentation/build.py <repo root>
"""

# %%
# Imports
import argparse
import ast
import csv
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch
from matplotlib.textpath import TextToPath

from decks import save_deck

# %%
# Constants

# File name of the deck, without the date
DECK_NAME = "oxs-architecture"

# Test coverage map and the script that groups the tests, relative to the repository root
TEST_MAP = Path("docs/3_architecture/Test_architecture/T1_coverage/T1-test-coverage-map.puml")
TEST_GROUPS = Path("docs/3_architecture/Test_architecture/render/test-diagrams.py")

# Folder of the classification tables, relative to the repository root, and the files in it
CORE_DIR = Path("docs/2_Core_Entity")
DATA_REGISTRY = CORE_DIR / "Data_Entity/data_registry.md"
WORKFLOW_REGISTRY = CORE_DIR / "Workflow_Entity/workflow_registry.md"
DATA_DICTIONARY = CORE_DIR / "Data_Entity/data-dictionary.csv"

# Slide size in inches (16:9) and the side margin
W, H, M = 13.333, 7.5, 0.6

# Colours by role
TEXT = "#1B2430"
DARK = "#0B3C49"
WHITE = "#FFFFFF"
TINT = "#EAF2F3"
TEAL = "#0F766E"
AMBER = "#D98E2B"
RED = "#A23B3B"
BLUE = "#3A6EA5"
GRAY = "#6B7B8C"
LIGHT_TEAL = "#9CC9CD"

# Fonts: one family that covers Chinese and Latin text; Hiragino Sans GB has the weights 300 (W3) and 600 (W6)
FONT_FAMILY = ["Hiragino Sans GB", "Hiragino Sans"]  # Hiragino Sans for characters Hiragino Sans GB lacks
FOOTER = "Oxford Street · 系统架构 · 2026-12"

# Line height as a multiple of the font size
LINE_SPACING = 1.4

# Punctuation that must not start a line
NO_LINE_START = set("，。、；：！？）》」』”’,.;:!?)%")

# A Latin word, number or path is kept on one line
WORD = re.compile(r"[A-Za-z0-9_./$:·+\-–]+|\s|.")

_TEXT_TO_PATH = TextToPath()


# %%
# Text Layout

# Font properties for one size and weight
def _font(size, bold=False, italic=False):
    return FontProperties(family=FONT_FAMILY, size=size, weight=600 if bold else 300,
                          style="italic" if italic else "normal")


# Width of a text in inches
def _width(text, font):
    width, _, _ = _TEXT_TO_PATH.get_text_width_height_descent(text, font, ismath=False)
    return width / 72


# Split a text into lines no wider than `width` inches
def wrap(text, width, font):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for token in WORD.findall(paragraph):
            if not line and token == " ":
                continue
            candidate = line + token
            if _width(candidate, font) <= width or not line or token[0] in NO_LINE_START:
                line = candidate
            else:
                lines.append(line.rstrip())
                line = token.lstrip()
        lines.append(line.rstrip())
    return lines


# %%
# Drawing


class Slide:
    """
    One slide: an axes covering the page, measured in inches from the top-left corner.
    """

    # Folder for PNG previews of every slide; None writes only the PDF
    preview_dir = None
    # Repository root, for slides that read their numbers from the repository
    root = Path(".")

    def __init__(self, pdf, title=None, dark=False):
        self.pdf = pdf
        self.fig = plt.figure(figsize=(W, H))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")
        self.dark = dark
        self.fig.patch.set_facecolor(DARK if dark else WHITE)
        if title and not dark:
            self.text(title, M, 0.35, W - 2 * M, 0.9, size=32, bold=True, color=DARK, valign="middle")

    def text(self, text, x, y, w, h=None, size=14, color=TEXT, bold=False, italic=False, align="left",
             valign="top"):
        """
        Draw wrapped text in a box and return the height it used in inches.
        """
        font = _font(size, bold, italic)
        lines = wrap(text, w, font)
        step = size * LINE_SPACING / 72
        used = step * len(lines)
        top = y
        if h is not None and valign == "middle":
            top = y + (h - used) / 2
        elif h is not None and valign == "bottom":
            top = y + h - used
        tx = {"left": x, "center": x + w / 2, "right": x + w}[align]
        for i, line in enumerate(lines):
            self.ax.text(tx, top + step * (i + 0.5), line, fontproperties=font, color=color, ha=align,
                         va="center", parse_math=False)
        return used

    def bullets(self, items, x, y, w, size=14, color=TEXT, space=0.12):
        """
        Draw a bulleted list and return the height it used in inches.
        """
        indent = 0.3
        top = y
        for item in items:
            self.text("•", x, top, indent, size=size, color=color)
            top += self.text(item, x + indent, top, w - indent, size=size, color=color) + space
        return top - y

    def box(self, x, y, w, h, fill=TINT, radius=0.08):
        """
        Draw a rounded rectangle.
        """
        self.ax.add_patch(FancyBboxPatch((x + radius, y + radius), w - 2 * radius, h - 2 * radius,
                                         boxstyle=f"round,pad={radius}", facecolor=fill, edgecolor="none"))

    def card(self, x, y, w, h, head, body=None, fill=TINT, head_color=DARK, body_color=TEXT, head_size=16,
             body_size=14):
        """
        Draw a card with a bold heading and an optional body under it.
        """
        self.box(x, y, w, h, fill)
        used = self.text(head, x + 0.2, y + 0.15, w - 0.4, size=head_size, bold=True, color=head_color)
        if body:
            self.text(body, x + 0.2, y + 0.15 + used + 0.05, w - 0.4, size=body_size, color=body_color)

    def badge(self, x, y, label, d=0.55, fill=TEAL, size=14):
        """
        Draw a filled circle with a centred label; (x, y) is its top-left corner.
        """
        self.ax.add_patch(Circle((x + d / 2, y + d / 2), d / 2, facecolor=fill, edgecolor="none"))
        self.ax.text(x + d / 2, y + d / 2, label, fontproperties=_font(size, bold=True), color=WHITE,
                     ha="center", va="center", parse_math=False)

    def step_tag(self, x, y, label, fill=TEAL, size=13):
        """
        Draw a rounded label with a step number such as RB10–RB11; (x, y) is its top-left corner.

        Returns
        -------
        w : float
            Width of the label, which grows with the text.
        """
        w = 0.35 + 0.115 * len(label) * size / 13
        self.box(x, y, w, 0.5, fill, radius=0.1)
        self.text(label, x, y, w, 0.5, size=size, bold=True, color=WHITE, align="center", valign="middle")
        return w

    def tag(self, x, y, w, label, fill):
        """
        Draw a small rounded label.
        """
        self.box(x, y, w, 0.32, fill, radius=0.06)
        self.text(label, x, y, w, 0.32, size=11, bold=True, color=WHITE, align="center", valign="middle")

    def arrow(self, x1, y1, x2, y2):
        """
        Draw an arrow from (x1, y1) to (x2, y2).
        """
        self.ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14,
                                          color=GRAY, linewidth=1.75))

    def stat(self, x, y, w, big, label, color=TEAL):
        """
        Draw a large number with a caption under it.
        """
        self.text(big, x, y, w, size=48, bold=True, color=color)
        self.text(label, x, y + 1.05, w, size=14, color=GRAY)

    def save(self, number=None):
        """
        Add the footer and page number, then write the slide as one PDF page.
        """
        if not self.dark:
            self.text(FOOTER, M, 7.0, 6, size=10, color=GRAY)
            if number:
                self.text(str(number), W - M - 0.6, 7.0, 0.6, size=10, color=GRAY, align="right")
        self.pdf.savefig(self.fig, facecolor=self.fig.get_facecolor())
        if Slide.preview_dir:
            page = self.pdf.get_pagecount()
            self.fig.savefig(Slide.preview_dir / f"slide-{page:02d}.png", dpi=80, facecolor=self.fig.get_facecolor())
        plt.close(self.fig)


# %%
# Core Entity Counts

def core_counts(root):
    """
    Size of each level of the two classification hierarchies in docs/2_Core_Entity/.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    counts : dict
        Domain IDs, entity, dataset and dataset layer counts from data_registry.md; field count from data-dictionary.csv;
        scene prefixes, step and sub-step counts from workflow_registry.md.
    """
    registry = "\n".join((root / f).read_text(encoding="utf-8") for f in (DATA_REGISTRY, WORKFLOW_REGISTRY))
    section = {m.group(1): m.group(2) for m in re.finditer(r"^## (R\d) [^\n]*\n(.*?)(?=^## |\Z)", registry, re.M | re.S)}
    # R1: the domain table comes before the table of external systems
    domains = re.findall(r"^\| [^|]+ \| `([A-Z]+)` \|", section["R1"].split("外部系统的 ID")[0], re.M)
    entities = re.findall(r"^\| [A-Z]+-\d+ \|", section["R2"], re.M)
    datasets = re.findall(r"^\| `[^`]+` \| ([^|]+) \|", section["R3"], re.M)
    steps = re.findall(r"^\| ([A-Z]{2}\d[\d.]*) \|", section["R4"], re.M)
    with open(root / DATA_DICTIONARY, encoding="utf-8-sig") as f:
        fields = sum(1 for _ in csv.DictReader(f))
    return {"domains": domains, "entities": len(entities), "fields": fields, "datasets": len(datasets),
            "layers": len({layer.strip() for layer in datasets}),
            "scenes": list(dict.fromkeys(step[:2] for step in steps)),
            "steps": sum("." not in step for step in steps), "substeps": sum("." in step for step in steps)}


# %%
# Test Counts

def test_counts(root):
    """
    Number of tests and of test groups in the test architecture.

    Parameters
    ----------
    root : Path
        Repository root.

    Returns
    -------
    tests : int
        Test functions, from the T1 coverage map.
    groups : int
        Entries of GROUPS in test-diagrams.py.
    """
    tests = int(re.search(r"共 (\d+) 个：", (root / TEST_MAP).read_text(encoding="utf-8")).group(1))
    script = ast.parse((root / TEST_GROUPS).read_text(encoding="utf-8"))
    groups = next(len(node.value.elts) for node in script.body
                  if isinstance(node, ast.Assign) and node.targets[0].id == "GROUPS")
    return tests, groups


# %%
# Slides

def slide_title(pdf):
    s = Slide(pdf, dark=True)
    s.text("Oxford Street 系统架构", M, 2.1, W - 2 * M, 1.4, size=44, bold=True, color=WHITE, valign="bottom")
    s.text("现在系统每天替我们做什么、怎么做、接下来做什么\n给创始人团队 · 2026-12", M, 3.8, W - 2 * M, size=20,
           color=LIGHT_TEAL)
    s.save()


def slide_one_page(pdf, n):
    s = Slide(pdf, "OXS 是一套自动交易 CME 微型期货的系统")
    cols = [("6", "个 CME 集团微型期货\n股指 4 个、黄金、原油"), ("2", "个数据来源\nIBKR 行情、Fed 新闻"),
            ("$0", "真实资金\n只在 paper 账户上运行"), (str(test_counts(Slide.root)[0]), "个自动化测试\n每次改代码都要通过")]
    cw = (W - 2 * M - 3 * 0.4) / 4
    for i, (big, label) in enumerate(cols):
        s.stat(M + i * (cw + 0.4), 1.9, cw, big, label, AMBER if i == 2 else TEAL)
    s.card(M, 4.5, W - 2 * M, 1.4, "现在的状态",
           "策略 strategy_example 已经部署到 AWS（London 区域），每个交易日定时调仓、收盘后出报告、休市后更新数据；"
           "三个 AI agent 每天读美联储新闻，提出经济假设。"
           "研究和回测在本机做；表现好的策略先回测、再上 paper 账户试运行，之后才考虑真实资金。")
    s.save(n)


def slide_day(pdf, n):
    s = Slide(pdf, "每个交易日，系统自动跑四类任务")
    s.text("芝加哥时间；调仓频率是 strategy_example 的设置", M, 1.4, 8, size=14, color=GRAY)
    y, x0, x1 = 2.9, M + 0.2, W - M - 0.2
    s.ax.plot([x0, x1], [y, y], color=GRAY, linewidth=2, zorder=0)

    def tx(hour):
        return x0 + (hour - 8) / (17.75 - 8) * (x1 - x0)

    s.box(tx(8.5), y - 0.25, tx(15) - tx(8.5), 0.5, TEAL)
    s.text("rebalance 调仓 × 14", tx(8.5), y - 0.25, tx(15) - tx(8.5), 0.5, size=16, bold=True, color=WHITE,
           align="center", valign="middle")
    for hour, label in [(8.5, "08:30"), (15, "15:00"), (16.25, "16:15"), (16.75, "16:45"), (17.25, "17:15")]:
        s.text(label, tx(hour) - 0.5, y + 0.4, 1.0, size=12, color=GRAY, align="center")
    for hour, label, fill in [(16.25, "P", AMBER), (16.75, "D", BLUE), (17.25, "H", RED)]:
        s.badge(tx(hour) - 0.25, y - 0.25, label, d=0.5, fill=fill)
    cw, cy, ch = (W - 2 * M - 3 * 0.3) / 4, 4.0, 2.0
    cards = [("rebalance 调仓", "每个调仓时间点：取数 → 算目标权重 → 风控 → 下单"),
             ("P · performance", "收盘后：核对成交 → 算盈亏 → 收益归因 → 报告"),
             ("D · data_update", "休市后：下载当天行情，写进所有策略共用的数据；同时下载美联储新闻"),
             ("H · oxs-research", "读当天新闻，写摘要，提出经济假设；只给研究员看，不下单")]
    for i, (head, body) in enumerate(cards):
        s.card(M + i * (cw + 0.3), cy, cw, ch, head, body)
    s.text("daily_sim 每日仿真（用同一个策略算理论表现，和实盘对比）代码已有，还没部署，现在手动运行。", M, 6.3, W - 2 * M,
           size=14, italic=True, color=GRAY)
    s.save(n)


def slide_research(pdf, n):
    s = Slide(pdf, "一个策略从想法到上线要走 6 步")
    steps = [("LC1–LC2", "研究", "Researcher 在 QuantConnect 上研究、回测"),
             ("LC3", "移植函数", "通用的因子函数移进 research"),
             ("LC4", "买数据", "确定策略需要的数据（现在只有 IBKR）"),
             ("LC5", "移植策略", "策略写进 strategy/，一个策略一个文件夹"),
             ("LC6", "回测报告", "上线前必须看过"),
             ("LC7", "上线", "登记 deployment，先 paper 再真钱")]
    cw, y = (W - 2 * M - 5 * 0.25) / 6, 2.0
    for i, (num, head, body) in enumerate(steps):
        x = M + i * (cw + 0.25)
        tw = 0.35 + 0.115 * len(num)
        s.step_tag(x + (cw - tw) / 2, y + 0.1, num, fill=AMBER if i == 4 else TEAL)
        if i < len(steps) - 1:
            s.arrow(x + cw / 2 + 0.6, y + 0.35, x + cw + 0.25 + cw / 2 - 0.6, y + 0.35)
        s.card(x, y + 1.0, cw, 2.0, head, body)
    s.text("LC1–LC7 是全系统统一的步骤编号（workflow_registry.md），所有图和文档里的含义相同。", M, 5.3, W - 2 * M, size=14,
           italic=True, color=GRAY)
    s.save(n)


def slide_rebalance(pdf, n):
    s = Slide(pdf, "一次调仓：取数、算权重、两道风控、再下单")
    steps = [("RB3", "取数", "只补本策略缺的数据"),
             ("RB4–RB5", "算权重", "策略按品种池读共享数据"),
             ("RB7", "核对上一轮", "撤掉没成交的订单，记账"),
             ("RB6、RB9", "风控 1", "回撤大时先降仓；再检查数据、权重和账户"),
             ("RB10–RB11", "生成订单", "整数手订单；风控 2 再查金额和换手"),
             ("RB13–RB14", "提交", "已发过的订单号跳过"),
             ("RB15、TK6", "记录", "运行记录和审计存回 S3")]
    gap, ch = 0.3, 1.75
    cw = (W - 2 * M - 3 * gap) / 4
    for i, (num, head, body) in enumerate(steps):
        row, col = (0, i) if i < 4 else (1, i - 4)
        x, y = M + col * (cw + gap), 1.7 + row * (ch + gap)
        s.box(x, y, cw, ch)
        tw = s.step_tag(x + 0.2, y + 0.3, num, size=12, fill=RED if i in (3, 4) else TEAL)
        s.text(head, x + tw + 0.35, y + 0.2, cw - tw - 0.5, 0.7, size=16, bold=True, color=DARK, valign="middle")
        s.text(body, x + 0.2, y + 0.95, cw - 0.4, size=14)
    s.card(M + 3 * (cw + gap), 1.7 + ch + gap, cw, ch, "过时的信号不下单",
           "调仓时间点后 10 分钟内没跑成，就跳过这一轮并发 alarm", fill=DARK, head_color=WHITE, body_color=WHITE)
    s.text("dry run 只算不下单，用来检查一次调仓会下哪些单。", M, 5.8, W - 2 * M, size=14, italic=True, color=GRAY)
    s.save(n)


def slide_after_close(pdf, n):
    s = Slide(pdf, "收盘后：核对每一笔成交，算出真实盈亏")
    flow = [("PF1–PF4", "核对", "订单状态、成交、净值、持仓写进账本"),
            ("PF5–PF8", "算盈亏", "按持仓和成交算，不用账户净值；再算实盘减仿真的收益归因"),
            ("PF9", "出报告", "成交质量、表现评估报告 PDF")]
    cw, gap, y = 2.75, 0.45, 1.6
    for i, (num, head, body) in enumerate(flow):
        x = M + i * (cw + gap)
        s.step_tag(x, y + 0.05, num)
        if i < len(flow) - 1:
            s.arrow(x + cw + 0.05, y + 1.75, x + cw + gap - 0.05, y + 1.75)
        s.card(x, y + 0.8, cw, 1.9, head, body)
    rx = M + 3 * (cw + gap)
    rw = W - M - rx
    s.card(rx, y + 0.8, rw, 1.9, "三种报告", fill=DARK, head_color=WHITE)
    s.bullets(["回测：上线前必看", "每日仿真：理论表现", "实盘：每天收盘后"], rx + 0.2, y + 1.4, rw - 0.4,
              color=WHITE, space=0.05)
    s.card(M, 4.75, W - 2 * M, 1.1, "回测和仿真不碰账户",
           "回测在本机运行，只读历史数据；实盘交易和仿真交易互不调用，算理论表现不会意外下单。")
    s.save(n)


def slide_modules(pdf, n):
    s = Slide(pdf, "系统分成 12 个模块，各管一段")
    mods = [("策略包", "配置、取数、算权重", "被调用", GRAY),
            ("数据ETL", "下载、清洗行情和新闻", "prod", TEAL),
            ("实盘交易", "调仓和收盘后两个命令", "prod·paper", TEAL),
            ("经济假设", "用 LLM 读新闻、提出假设", "prod", TEAL),
            ("Pre-trade 风控", "下单前检查", "被调用", GRAY),
            ("订单生成与提交", "整数手订单，去重后提交", "被调用", GRAY),
            ("Post-trade 风控", "成交质量、盈亏、归因", "被调用", GRAY),
            ("券商接口定义", "订单和账户的数据结构", "被调用", GRAY),
            ("仿真交易", "回测、每日仿真", "未部署", AMBER),
            ("策略研究", "因子函数和评价指标", "只在本机", AMBER),
            ("策略加载", "读取并校验策略配置", "被调用", GRAY),
            ("任务运行与存储", "任务锁、运行审计、读写 S3", "被调用", GRAY)]
    cols, gap, ch = 4, 0.25, 1.45
    cw = (W - 2 * M - (cols - 1) * gap) / cols
    for i, (head, body, status, color) in enumerate(mods):
        x, y = M + (i % cols) * (cw + gap), 1.4 + (i // cols) * (ch + 0.2)
        s.card(x, y, cw, ch, head, body, body_size=13)
        s.tag(x + 0.2, y + ch - 0.43, 1.4, status, color)
    s.text("只有实盘交易和数据ETL 连接 IBKR · 实盘交易和仿真交易互不调用 · 经济假设不下单", M, 6.4, W - 2 * M, size=14,
           italic=True, color=GRAY)
    s.save(n)


def slide_data(pdf, n):
    s = Slide(pdf, "数据只存一份，所有策略共用，账本不能丢")
    flow = [("IBKR", "行情、合约", GRAY), ("bronze", "原样保存", BLUE), ("silver", "标准化，不落盘", BLUE),
            ("公有 gold", "所有策略共用", TEAL), ("策略包", "按品种池读取", AMBER)]
    bw, y = 2.05, 1.6
    gap = (W - 2 * M - 5 * bw) / 4
    for i, (head, body, color) in enumerate(flow):
        x = M + i * (bw + gap)
        s.card(x, y, bw, 1.3, head, body, fill=color, head_color=WHITE, body_color=WHITE)
        if i < len(flow) - 1:
            s.arrow(x + bw + 0.05, y + 0.65, x + bw + gap - 0.05, y + 0.65)
    lw = 5.9
    s.card(M, 3.5, lw, 2.2, "四本账：一条都不能丢", head_color=RED)
    s.bullets(["订单、成交、净值、持仓快照", "S3 开了版本控制，误删、误写按版本恢复",
               "账本永久保留；gold 和特征的旧版本 30 天后删"], M + 0.2, 4.1, lw - 0.4)
    rx = M + lw + 0.4
    rw = W - M - rx
    s.card(rx, 3.5, rw, 2.2, "每份数据都能追溯")
    s.bullets(["6 个数据域：参考、行情、策略、交易执行、研究、数据目录", "每个实体有固定编号，搜编号就找到定义、文件和读写它的步骤",
               "每次运行写运行审计：谁在什么时候写了什么"], rx + 0.2, 4.1, rw - 0.4)
    s.save(n)


def slide_core_entity(pdf, n):
    s = Slide(pdf, "所有名字和编号来自 Core_Entity 的归类表")
    c = core_counts(Slide.root)
    cw, gap = (W - 2 * M - 0.5) / 2, 0.5
    rh, rg, y0 = 0.82, 0.2, 2.0
    columns = [
        ("数据怎么归类 · data_registry.md", BLUE, [
            (f"{len(c['domains'])} 个", "域（R1）", "、".join(c["domains"])),
            (f"{c['entities']} 个", "实体（R2）", f"编号 = 域-序号，例如 STR-3；字段 {c['fields']} 个，见 data-dictionary"),
            (f"{c['datasets']} 个", "数据集（R3）", f"ID = 层.名字，共 {c['layers']} 层，例如 gold.daily_bar"),
            ("S3 key", "存放对象（R6）", "每个数据集存在哪，见 D3.1")]),
        ("步骤怎么归类 · workflow_registry.md", TEAL, [
            (f"{len(c['scenes'])} 个", "场景", "、".join(c["scenes"])),
            (f"{c['steps']} 个", "步骤", "场景前缀 + 序号，例如 RB7"),
            (f"{c['substeps']} 个", "子步骤", "再加小数点，例如 RB7.1、RB7.1.1")])]
    for i, (head, color, rows) in enumerate(columns):
        x = M + i * (cw + gap)
        s.text(head, x, 1.45, cw, size=16, bold=True, color=color)
        for j, (count, name, body) in enumerate(rows):
            y = y0 + j * (rh + rg)
            s.box(x, y, cw, rh)
            s.box(x + 0.15, y + 0.16, 1.25, rh - 0.32, color, radius=0.08)
            s.text(count, x + 0.15, y + 0.16, 1.25, rh - 0.32, size=15, bold=True, color=WHITE, align="center",
                   valign="middle")
            s.text(name, x + 1.6, y, 1.65, rh, size=15, bold=True, color=DARK, valign="middle")
            s.text(body, x + 3.25, y, cw - 3.4, rh, size=13, valign="middle")
            if j < len(rows) - 1:
                s.arrow(x + 0.775, y + rh + 0.01, x + 0.775, y + rh + rg - 0.01)
    # The empty fourth row of the step column says how the tables are kept right
    x, y = M + cw + gap, y0 + 3 * (rh + rg)
    s.card(x, y, cw, rh, "生成图之前自动核对",
           "编号不在表里、R4 的 D4 列和图不一致就报错", fill=DARK, head_color=WHITE, body_color=WHITE, head_size=14,
           body_size=12)
    s.card(M, 6.0, W - 2 * M, 0.85, "两条层级怎么连起来",
           "任务（R5）按顺序跑步骤，例如 rebalance 跑 TK1–TK5、RB1–RB15、TK6；追溯矩阵（R6）写明每个实体存进哪个数据集、由哪一步写。",
           head_size=14, body_size=13)
    s.save(n)


def slide_aws(pdf, n):
    s = Slide(pdf, "AWS 上：定时启动临时任务，跑完就停")

    def block(x, y, w, h, head, body, color):
        s.card(x, y, w, h, head, body, fill=color, head_color=WHITE, body_color=WHITE)

    r1, h1, r2, h2 = 1.7, 1.5, 4.0, 1.4
    block(M, r1, 2.6, h1, "EventBridge", "按时间表启动任务", BLUE)
    block(M + 3.3, r1, 3.0, h1, "ECS Fargate task", "oxs-live、oxs-data-update、oxs-research", TEAL)
    block(M + 7.0, r1, 2.6, h1, "ib-gateway", "只在交易前后开着，登录 IBKR", TEAL)
    block(W - M - 2.0, r1, 2.0, h1, "IBKR", "paper 账户", GRAY)
    mid = r1 + h1 / 2
    s.arrow(M + 2.65, mid, M + 3.25, mid)
    s.arrow(M + 6.35, mid, M + 6.95, mid)
    s.arrow(M + 9.65, mid, W - M - 2.05, mid)
    block(M, r2, 2.6, h2, "CloudWatch", "alarm、2 个 dashboard、邮件、agent trace", BLUE)
    block(M + 3.3, r2, 3.0, h2, "S3 bucket", "数据、账本、运行记录", AMBER)
    s.arrow(M + 4.8, r1 + h1 + 0.05, M + 4.8, r2 - 0.05)
    block(M + 7.0, r2, 2.6, h2, "SSM 参数", "加密保存；IBKR 密码只给 Gateway", RED)
    s.arrow(M + 8.3, r2 - 0.05, M + 8.3, r1 + h1 + 0.05)
    s.text("区域 eu-west-2（London） · 5 个 CDK stack：storage、network、identity、compute、ops · "
           "只有 Developer 进 AWS，所有人开 MFA", M, 5.9, W - 2 * M, size=14, color=GRAY)
    s.save(n)


def slide_guardrails(pdf, n):
    s = Slide(pdf, "六道护栏，防止系统出错时乱下单")
    items = [("过时不下单", "调仓时间点后 10 分钟内没跑成，就跳过这一轮"),
             ("不重复下单", "每笔订单有唯一编号，发过的不再发"),
             ("一个账户一个策略", "账户登记的不是这个策略时，不撤单也不下单"),
             ("下单前两道风控", "权重、换手、保证金都有上限，超了整次不下单"),
             ("回撤降仓和紧急命令", "回撤大时自动降仓；halt 撤掉全部挂单，flatten 全部平仓"),
             ("费用自动停用", "AWS 当月用到 $10 停掉所有定时任务；LLM 用到 $3 只停经济假设")]
    cols, gap, ch = 3, 0.3, 1.8
    cw = (W - 2 * M - (cols - 1) * gap) / cols
    for i, (head, body) in enumerate(items):
        x, y = M + (i % cols) * (cw + gap), 1.7 + (i // cols) * (ch + gap)
        s.box(x, y, cw, ch)
        s.badge(x + 0.2, y + 0.2, str(i + 1), d=0.5, fill=AMBER if i == 5 else RED)
        s.text(head, x + 0.85, y + 0.2, cw - 1.05, 0.5, size=16, bold=True, color=DARK, valign="middle")
        s.text(body, x + 0.2, y + 0.9, cw - 0.4, size=14)
    s.save(n)


def slide_cost(pdf, n):
    s = Slide(pdf, "每月约 $10，八成花在 IB Gateway 上")
    labels = ["Gateway 计算", "Gateway IPv4", "Cloud Map", "调仓任务", "数据更新", "ECR", "S3", "经济假设"]
    values = [6.88, 1.03, 0.60, 0.55, 0.34, 0.19, 0.12, 0.06]
    s.text("每月费用（paper 阶段，美元）", M, 1.45, 7.6, size=14, bold=True, color=DARK)
    ax = s.fig.add_axes([(M + 1.7) / W, (H - 6.7) / H, 5.6 / W, 4.7 / H])
    rows = range(len(values))
    ax.barh(rows, values, color=TEAL, height=0.6)
    ax.set_yticks(rows, labels)
    for label in ax.get_yticklabels():
        label.set_fontproperties(_font(13))
        label.set_color(TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.18)
    ax.xaxis.set_visible(False)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRAY)
    ax.tick_params(axis="y", length=0)
    for row, value in zip(rows, values):
        ax.text(value + 0.08, row, f"${value:.2f}", fontproperties=_font(12), color=TEXT, va="center", parse_math=False)
    rx = M + 8.0
    rw = W - M - rx
    s.stat(rx, 1.5, rw, "$9.8", "每月合计估算；上真钱、Gateway 全天运行约 $30", TEAL)
    s.stat(rx, 3.5, rw, "$10", "测试阶段的自动停用线，只比估算高一点，调仓多的月份会在月底前停", RED)
    s.text("LLM（Amazon Nova Micro）每月另加约 $0.42，有单独的 $3 停用线", rx, 5.7, rw, size=14, color=GRAY)
    s.save(n)


def slide_tests(pdf, n):
    s = Slide(pdf, "测试和文档跟着代码一起变")
    sw = (W - 2 * M - 2 * 0.4) / 3
    tests, groups = test_counts(Slide.root)
    s.stat(M, 1.5, sw, str(tests), "个测试：单元、集成、端到端")
    s.stat(M + sw + 0.4, 1.5, sw, str(groups), "个测试组，对应到每个业务步骤")
    s.stat(M + 2 * (sw + 0.4), 1.5, sw, "4 组", "架构图：系统、数据、基础设施、测试")
    hw = (W - 2 * M - 0.4) / 2
    s.card(M, 4.0, hw, 1.6, "改代码时的规矩",
           "先读对应的架构文档，再用代码图谱查谁会受影响；改完同步文档、重新生成图，提交前再核对改到的地方是否都在预期内。")
    s.card(M + hw + 0.4, 4.0, hw, 1.6, "新同事怎么上手",
           "根目录 README 按岗位给出阅读顺序；每个模块 README 分 5 节：业务概述、业务流程、可用资源、日常操作、现状和路线图。")
    s.save(n)


def slide_status(pdf, n):
    s = Slide(pdf, "现在做到哪一步")
    half = (W - 2 * M - 0.4) / 2
    s.card(M, 1.6, half, 3.9, "已经在跑", head_color=TEAL)
    s.bullets(["strategy_example 在 paper 账户上定时调仓、收盘后出报告", "休市后自动更新行情，保存交易日历和换月日历", "三个 AI agent 每天读美联储新闻、提出经济假设",
               "两个 dashboard：OXS-Infra 看系统、OXS-Strategy 看策略", "任务失败、Gateway 掉线、回撤超限发邮件；费用超线自动停用"], M + 0.2, 2.25, half - 0.4, size=15)
    rx = M + half + 0.4
    s.card(rx, 1.6, half, 3.9, "还没做完", head_color=AMBER)
    s.bullets(["每日仿真：代码已有，还没部署", "研究级数据和策略：现在的数据历史短，策略只是演示",
               "账户保证金字段、和 IBKR 官方结单（Flex）对账", "更多订单类型：止损、追踪止损等", "上真钱之前：备份、费用线、2FA 流程重新定"],
              rx + 0.2, 2.25, half - 0.4, size=15)
    s.save(n)


def slide_roadmap(pdf, n):
    s = Slide(pdf, "接下来五件事")
    items = [("1", "核对部署结果", "看 12-30 部署后的运行：新闻下载、交易日历和换月日历、agent 读行情", TEAL),
             ("2", "期货扩展", "账户保证金字段 → Flex 对账 → 持仓量和结算价 → 更多订单类型 → 保护性订单的设计", BLUE),
             ("3", "基金 Scorecard", "投资人报告：基金页、每个策略一页、说明页；只算真钱账户", AMBER),
             ("4", "按调仓时间点运行", "策略、表现评估、回测都从每天一次改成每个调仓时间点一次（还没排进顺序）", GRAY),
             ("5", "多 agent 的下一步", "盲评新旧两种做法，选模型，再决定要不要搬到 AgentCore Runtime（什么时候开始待定）", GRAY)]
    row_h = 0.9
    for i, (num, head, body, color) in enumerate(items):
        y = 1.45 + i * (row_h + 0.14)
        s.box(M, y, W - 2 * M, row_h)
        s.badge(M + 0.2, y + (row_h - 0.6) / 2, num, d=0.6, size=18, fill=color)
        s.text(head, M + 1.0, y, 3.2, row_h, size=18, bold=True, color=DARK, valign="middle")
        s.text(body, M + 4.3, y, W - 2 * M - 4.5, row_h, size=15, valign="middle")
    s.text("顺序取自 docs/5_CICD/README.md 第 4 节；按需求排的路线图见同一文件夹的 roadmap。", M, 6.65, W - 2 * M,
           size=13, italic=True, color=GRAY)
    s.save(n)


def slide_decisions(pdf):
    s = Slide(pdf, dark=True)
    s.text("需要我们一起决定的三件事", M, 2.1, W - 2 * M, 1.4, size=44, bold=True, color=WHITE, valign="bottom")
    s.bullets(["数据：研究哪些资产、付费数据的预算上限是多少",
               "合规：向外部投资人展示业绩之前，先找专业人士确认 FCA 的要求",
               "真实资金：什么条件下从 paper 账户转到真钱"], M, 3.8, W - 2 * M, size=20, color=LIGHT_TEAL, space=0.2)
    s.save()


# Content slides in order; each takes (pdf, page number)
CONTENT_SLIDES = [slide_one_page, slide_day, slide_research, slide_rebalance, slide_after_close, slide_modules,
                  slide_data, slide_core_entity, slide_aws, slide_guardrails, slide_cost, slide_tests, slide_status, slide_roadmap]


# %%
# Main

def build(root, preview_dir=None):
    """
    Write the deck to docs/7_presentation/ under `root`.

    Parameters
    ----------
    root : str
        Repository root.
    preview_dir : Path or None
        Folder to also write one PNG per slide into, for checking the layout; None to skip.

    Returns
    -------
    path : Path
        The deck.
    changed : bool
        True if its content changed.
    pages : int
        Number of slides.
    """
    if preview_dir:
        preview_dir.mkdir(parents=True, exist_ok=True)
        Slide.preview_dir = preview_dir
    Slide.root = Path(root)

    def draw(pdf):
        slide_title(pdf)
        for number, draw_slide in enumerate(CONTENT_SLIDES, start=2):
            draw_slide(pdf, number)
        slide_decisions(pdf)

    return save_deck(root, DECK_NAME, "Oxford Street 系统架构", draw)


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="repository root")
    parser.add_argument("--preview", type=Path, help="also write one PNG per slide into this folder")
    args = parser.parse_args()
    path, changed, pages = build(args.root, args.preview)
    print(f"{'wrote' if changed else 'unchanged'} {path} ({pages} slides)")


if __name__ == "__main__":
    main()
