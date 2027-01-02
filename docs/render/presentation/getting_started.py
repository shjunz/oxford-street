"""
getting_started.py - Write docs/7_presentation/getting-started_<date>.pdf: docs/ explained folder by folder for zsj and gzh, then what each of them does.

One page per folder of docs/, in the order of their numbers, so that a reader of the deck also knows where everything is.
The text is written here; the counts of requirements and tests are read from the repository. The repository is public,
so people are named as in roles.csv and the example hypothesis is made up. Run only when a person asks for it, with
`make audience-decks`.
"""

# %%
# Imports
from build import AMBER, BLUE, DARK, GRAY, M, RED, TEAL, TINT, W, Slide, test_counts
from layout import INNER, cards, progress_chart, requirements, run, table

# %%
# Constants

# Folders of docs/ in order: (number, folder, question it answers, page that explains it)
FOLDERS = [("1", "Functional_requirements", "系统要做什么，做到哪了", 2), ("2", "Core_Entity", "每样东西叫什么、编号怎么读", 3),
           ("3", "architecture", "系统怎么搭起来的", 4), ("4", "Deployed_Schedule", "每天几点做什么", 5),
           ("5", "CICD", "谁管什么，改了找谁", 6), ("6", "fund_record", "赚了多少，报告在哪里", 7),
           ("7", "presentation", "讲给人听的演示，就是这一份", 8), ("8", "Project_Management", "想改东西怎么提", 8)]

# Line between blocks
RULE = "#D5DCE2"


# %%
# Drawing

# Page about one folder: its path above the title, and at the bottom what to open first and what each person looks at
def folder_page(pdf, path, title, first, zsj, gzh):
    s = Slide(pdf, title)
    s.text(f"docs/{path}/", M, 0.22, INNER, size=13, bold=True, color=TEAL)
    w = INNER / 3
    s.ax.plot([M, W - M], [5.85, 5.85], color=RULE, linewidth=1)
    for i, (label, body, color) in enumerate([("先打开", first, DARK), ("zsj 看", zsj, TEAL), ("gzh 看", gzh, BLUE)]):
        s.text(label, M + i * w, 5.98, w - 0.3, size=13, bold=True, color=color)
        s.text(body, M + i * w, 6.27, w - 0.3, size=13)
    return s


# %%
# Deck for zsj and gzh: the folders of docs/

# First page: the map of docs/ on the left, the first thing to do on the right
def team_cover(pdf, n):
    s = Slide(pdf)
    s.text("从这里开始用 Oxford Street", M, 0.55, INNER, size=36, bold=True, color=DARK)
    s.text("按 docs/ 的编号走一遍。看完这份，就知道 8 个文件夹各放什么。", M, 1.35, INNER, size=17, color=GRAY)
    right = 8.1
    for i, (number, folder, question, page) in enumerate(FOLDERS):
        y = 2.1 + i * 0.57
        s.text(number, M, y, 0.5, 0.5, size=22, bold=True, color=TEAL, valign="middle")
        s.text(question, M + 0.55, y, 3.6, 0.5, size=16, bold=True, color=DARK, valign="middle")
        s.text(folder, M + 4.15, y, 2.4, 0.5, size=13, color=GRAY, valign="middle")
        s.text(f"第 {page} 页", right - 1.2, y, 0.8, 0.5, size=13, color=GRAY, align="right", valign="middle")
        s.ax.plot([M, right - 0.4], [y + 0.535, y + 0.535], color=RULE, linewidth=0.8)
    for y, who, color, first, pages in [(2.1, "zsj", TEAL, "决定 4 条经济假设用不用", "你的事在第 9、10 页"),
                                       (4.4, "gzh", BLUE, "把 GitHub 用户名告诉 llx", "你的事在第 11 页")]:
        s.box(right, y, W - M - right, 2.1)
        s.text(who, right + 0.25, y + 0.12, 2, size=28, bold=True, color=color)
        s.text("今天先做", right + 0.25, y + 0.8, 2, size=13, color=GRAY)
        s.text(first, right + 0.25, y + 1.08, W - M - right - 0.5, size=17, bold=True, color=DARK)
        s.text(pages, right + 0.25, y + 1.6, W - M - right - 0.5, size=13, color=GRAY)
    s.save()


def team_requirements(pdf, n):
    data = requirements(Slide.root)
    rows = []
    for number, cap in enumerate(data["capabilities"], start=1):
        states = [r["status"] for r in data["requirements"] if r["cap"] == cap["id"]]
        done, part = states.count("implemented"), states.count("partial")
        rows.append((f"{number} {cap['name']}", [done, part, len(states) - done - part]))
    done, total = sum(c[0] for _, c in rows), sum(sum(c) for _, c in rows)
    s = folder_page(pdf, "1_Functional_requirements", f"1 需求：{total} 条要做的事，做完了 {done} 条",
                    "F1-Requirements/F1-overview.svg", "F2-Pillars/ 的 2-RES、4-STR：研究和策略还缺什么", "F2-Pillars/ 的 7-RISK、9-OPS：风控和运营还缺什么")
    progress_chart(s, rows, M + 2.3, 1.95, 6.0, step=0.335)
    x = M + 8.75
    s.text("编号怎么读", x, 1.9, W - M - x, size=16, bold=True, color=DARK)
    s.text("FR-RISK-001\n= 风险管理的第 1 条需求", x, 2.3, W - M - x, size=14)
    s.text("为什么先看它", x, 3.3, W - M - x, size=16, bold=True, color=DARK)
    s.text("每条写了做到哪一步、缺什么、谁负责。后面的文件夹都是为了做到这些需求。", x, 3.7, W - M - x, size=14)
    s.save(n)


def team_core(pdf, n):
    s = folder_page(pdf, "2_Core_Entity", "2 核心登记：看到编号，知道它是什么", "Data_Entity/data-location.csv，用 Excel 打开：每种数据存在哪",
                    "R1-R2-domains-entities.svg：有哪些数据", "同一张图里的 EXE：订单、成交、持仓、对账")
    w = (INNER - 0.6) / 3
    for i, (head, rule, lines) in enumerate([
            ("数据", "三个字母是哪一类，数字是第几种", ["STR-3  一次运行", "EXE-4  持仓", "EXE-8  对账", "RES-3  经济假设"]),
            ("步骤", "两个字母是哪个流程，数字是第几步", ["RB  调仓，例如 RB13 下单", "PF  表现评估　DS  每日仿真", "MD  更新行情　FN  下载新闻", "HY  提出经济假设　BT  回测"]),
            ("岗位", "一共四个，改代码、看数据都按它分", ["Account Owner　zsj", "Researcher & PM　zsj", "Risk & Trader　gzh", "Ops　llx"])]):
        x = M + i * (w + 0.3)
        s.box(x, 1.5, w, 3.95)
        s.text(head, x + 0.25, 1.65, w - 0.5, size=20, bold=True, color=TEAL)
        s.text(rule, x + 0.25, 2.15, w - 0.5, size=14, color=GRAY)
        for j, text in enumerate(lines):
            s.text(text, x + 0.25, 2.95 + j * 0.58, w - 0.5, size=16)
    s.save(n)


def team_architecture(pdf, n):
    tests, _ = test_counts(Slide.root)
    s = folder_page(pdf, "3_architecture", "3 架构：行情进来，订单出去，每一步都留记录", "System_architecture/C1-context.svg",
                    "Data_architecture/：数据从哪来、怎么变", "C3_Component/risk-pre-trade/：C3 图看风控怎么拦")
    steps = [("行情和新闻", "来自 IBKR、美联储"), ("策略", "算每个品种该拿多少"), ("风控", "超过上限就不下单"), ("下单", "发到 IBKR 模拟账户"), ("记录和报告", "存 S3，显示在 dashboard")]
    w, gap = 2.1, (INNER - 5 * 2.1) / 4
    for i, (head, body) in enumerate(steps):
        x = M + i * (w + gap)
        s.box(x, 1.45, w, 1.25)
        s.text(head, x + 0.15, 1.58, w - 0.3, size=16, bold=True, color=DARK)
        s.text(body, x + 0.15, 1.98, w - 0.3, size=13)
        if i:
            s.arrow(x - gap + 0.04, 2.07, x - 0.04, 2.07)
    table(s, 3.0, [2.6, 1.1, 4.2, 4.2], ["子文件夹", "图的编号", "回答什么", "什么时候看"], [
        ["System_architecture", "C1–C4、API", "系统分成哪几块，谁给谁传什么、调用谁", "想知道一件事由哪块代码做"],
        ["Data_architecture", "D1–D4", "有哪些数据，存在哪，怎么算出来", "想用一个数据，或怀疑它不对"],
        ["Infra_architecture", "I0–I7", "在 AWS 上怎么运行，谁有什么权限", "想知道费用、权限和故障怎么处理"],
        ["Test_architecture", "T0–T3", f"{tests} 个测试各检查什么", "想确认一件事有没有测过"]], size=14, pad=0.12)
    s.save(n)


def team_schedule(pdf, n):
    s = folder_page(pdf, "4_Deployed_Schedule", "4 运行时间：每个交易日自动跑，不用人点", "Strategy/strategy_example/Paper/ 里的 1-daily-schedule.svg",
                    "23:15 以后看新的经济假设", "22:15 以后看当天的对账和回撤")
    x0, x1, start, end, y = M + 0.2, W - M - 0.2, 14.0, 24.0, 2.55

    def tx(hour):
        return x0 + (hour - start) / (end - start) * (x1 - x0)
    s.text("英国时间，周一到周五。长条是 IBKR 连接开着的时段 14:15–23:35。", M, 1.4, INNER, size=14, color=GRAY)
    s.box(tx(14.25), y - 0.3, tx(23.583) - tx(14.25), 0.6)
    for k in range(14):
        s.ax.plot([tx(14.5 + k / 2)] * 2, [y - 0.22, y + 0.22], color=TEAL, linewidth=4)
    for hour, color in [(22.25, BLUE), (22.75, AMBER), (23.25, RED)]:
        s.ax.plot([tx(hour)] * 2, [y - 0.22, y + 0.22], color=color, linewidth=4)
    for hour in range(14, 25, 2):
        s.text(f"{hour}:00", tx(hour) - 0.5, y + 0.38, 1.0, size=12, color=GRAY, align="center")
    w = (INNER - 0.9) / 4
    for i, (when, head, body, color) in enumerate([
            ("14:30–21:00", "RB 调仓", "每 30 分钟一次，共 14 次：取行情、算权重、查风控、下单", TEAL),
            ("22:15", "PF 表现评估", "核对成交，算当天盈亏，和 IBKR 对账，写报告", BLUE),
            ("22:45", "MD 行情、FN 新闻", "下载当天的行情和美联储新闻", AMBER),
            ("23:15", "DS 仿真、HY 假设", "DS 算按策略当天该赚多少；HY 用 AI 读新闻、提经济假设，等 zsj 决定", RED)]):
        x = M + i * (w + 0.3)
        s.text(when, x, 3.5, w, size=20, bold=True, color=color)
        s.text(head, x, 3.95, w, size=16, bold=True, color=DARK)
        s.text(body, x, 4.35, w, size=14)
    s.save(n)


def team_cicd(pdf, n):
    s = folder_page(pdf, "5_CICD", "5 分工：自己的文件自己改，别人的先找人", "自己文件夹里的 data.svg，再看 code.svg",
                    "0_Account_Owner/ 和 1_Researcher_PM/", "2_Risk_Trader/")
    table(s, 1.45, [0.8, 2.4, 5.2, 3.8], ["谁", "岗位", "管什么", "AWS 账号（前两个等本人登录）"], [
        ["zsj", "Account Owner\nResearcher & PM", "账户、出入金、真钱的最终决定；研究、策略、资金配比", "oxs-zsj：什么都能看，另能决定假设用不用"],
        ["gzh", "Risk & Trader", "下单前检查、回撤、对账、收益归因；订单、换月、人工干预", "oxs-gzh：什么都能看"],
        ["llx", "Ops", "平台代码、部署、监控；需求排序", "oxs-deployer：只有它能修改"]], size=14, pad=0.13)
    half = (INNER - 0.4) / 2
    s.card(M, 4.4, half, 1.25, "每个文件夹里两张图", "data.svg：你该看哪些数据、什么时候看。\ncode.svg：你能改哪些文件、改了要告诉谁。", body_size=15)
    s.card(M + half + 0.4, 4.4, half, 1.25, "合并代码", "每次改动开一个 PR，测试通过、llx 批准后才合并。规则写好了，还没在 GitHub 上打开。", body_size=15)
    s.save(n)


def team_records(pdf, n):
    s = folder_page(pdf, "6_fund_record", "6 基金和报告：这里是样例，真实的在 S3", "fund/fund_example/README.md：示例基金的概要",
                    "raise_report/、Investor_report/：给投资人看的", "S01 的 live_report/、aws_dashboard/")
    table(s, 1.45, [2.3, 4.6, 3.2, 2.4], ["报告", "回答什么", "fund_example/ 里的样例", "真实的什么时候有"], [
        ["回测", "上线前，这个策略过去表现好不好", "S01…/backtest_report/", "手动运行后"],
        ["每日仿真", "按策略应该赚多少", "S01…/daily_sim_report/", "1 月 4 日起，每个交易日"],
        ["实盘", "实际赚了多少，和仿真差在哪", "S01…/live_report/", "每个交易日收盘后"],
        ["基金", "投资人的钱现在值多少，费用多少", "raise_report/、Investor_report/", "手动运行后"],
        ["dashboard", "OXS-Strategy 看策略，OXS-Infra 看系统", "S01…/aws_dashboard/", "随时，登录 AWS 看"]], size=14, pad=0.12)
    s.text("S01 是期货动量，代码里叫 strategy_example。样例里的客户和金额都是虚构的，不代表真实业绩。", M, 5.35, INNER, size=14, color=GRAY)
    s.save(n)


def team_flow(pdf, n):
    s = folder_page(pdf, "8_Project_Management", "8 项目管理：想改东西，先写一行想法", "code_next_update/ 里自己的 next_update.md：轮到你做什么",
                    "idea/zsj/idea.md：在这里写想法", "idea/gzh/idea.md：在这里写想法")
    steps = [("想法", "在自己的 idea.md 写一行：改什么、为什么", "你", "idea/"), ("草案", "写清楚怎么改、怎么算改对，三个人讨论", "你，Claude 帮写", "Draft/"),
             ("代码", "在新分支上写代码和测试", "谁写都可以", "code_next_update/"), ("PR", "别人看过、测试通过，才合并", "llx 批准", "GitHub"),
             ("上线", "部署、检查，记进贡献表", "llx", "archive/")]
    w, gap = 2.1, (INNER - 5 * 2.1) / 4
    for i, (head, body, who, where) in enumerate(steps):
        x = M + i * (w + gap)
        s.box(x, 1.45, w, 2.75)
        s.badge(x + 0.2, 1.6, str(i + 1), d=0.5, fill=TEAL)
        s.text(head, x + 0.85, 1.6, w - 1.0, 0.5, size=18, bold=True, color=DARK, valign="middle")
        s.text(body, x + 0.2, 2.25, w - 0.4, size=14)
        s.text(who, x + 0.2, 3.4, w - 0.4, size=13, bold=True, color=TEAL)
        s.text(where, x + 0.2, 3.75, w - 0.4, size=12, color=GRAY)
        if i:
            s.arrow(x - gap + 0.04, 2.8, x - 0.04, 2.8)
    s.text("每一步都算贡献：想法 10%、草案 25%、代码 40%、部署 25%。这是建议值，等三个人一起定。", M, 4.45, INNER, size=15)
    s.text("7_presentation/ 放演示，就是你在看的这一份；旧的在 archive/。内容以 1–6 为准，演示不会自动更新。", M, 4.95, INNER, size=15, color=GRAY)
    s.save(n)


# %%
# Deck for zsj and gzh: what each of them does

# One page per person: what to do when, and in which folder; the number in front is the folder of docs/
def person_page(pdf, n, title, rows, note):
    s = Slide(pdf, title)
    table(s, 1.5, [1.5, 4.4, 5.4], ["什么时候", "做什么", "在哪里"], rows, size=15, pad=0.16)
    s.text(note, M, 6.15, INNER, size=15, bold=True, color=DARK)
    s.text("账号已经建好。第一次登录以前，dashboard 和 S3 里的东西先找 llx 要。", M, 6.55, INNER, size=13, color=GRAY)
    s.save(n)


def team_zsj(pdf, n):
    person_page(pdf, n, "zsj：做研究、定策略、管账户", [
        ["每天", "看策略赚了多少、和每日仿真差多少", "dashboard OXS-Strategy 第 01、05 节；样例在 6_fund_record/"],
        ["有新假设时", "决定每条经济假设用不用，写上理由", "S3，运行 list 和 review 两个命令，见下一页"],
        ["有新策略时", "复制模板，填品种、调仓时间和参数，写算权重的规则", "strategy/strategy_template/，按 strategy/README.md 的 8 步"],
        ["上线前", "看回测报告，决定上不上线", "让 llx 跑回测；样例在 6_fund_record/ 的 backtest_report/"],
        ["每月", "看基金净值、费用和投资人对账单", "S3 的 fund_record/；样例在 6_fund_record/"]],
                "策略的参数由你定；上线、部署由 llx 来做。")


# Where zsj reads the hypotheses and how to answer; the example is made up
def team_hypotheses(pdf, n):
    s = Slide(pdf, "zsj：经济假设在哪里看，怎么决定")
    left, gap = 6.3, 0.4
    steps = [("登录 AWS，告诉程序去哪里读", "aws login --region eu-west-2\nexport OXS_S3_BUCKET=oxs-s3-bucket-1213"),
             ("看还没决定的假设", "uv run --no-sync python -m oxs.agent_hypothesis \\\n    list --status pending"),
             ("写回决定：用是 adopted，不用是 rejected", "uv run --no-sync python -m oxs.agent_hypothesis \\\n    review 2027-01-04-01 --status rejected \\\n    --reason \"已经反映在价格里\" --reviewer zsj")]
    y = 1.45
    for i, (head, command) in enumerate(steps):
        h = 0.2 + 0.24 * (command.count("\n") + 1)
        s.badge(M, y, str(i + 1), d=0.42, size=13)
        s.text(head, M + 0.6, y, left - 0.6, 0.42, size=16, bold=True, color=DARK, valign="middle")
        s.box(M + 0.6, y + 0.5, left - 0.6, h)
        s.text(command, M + 0.8, y + 0.5, left - 0.9, h, size=12, valign="middle")
        y += h + 0.62
    x, w = M + left + gap, INNER - left - gap
    s.text("第 2 步会看到什么（虚构的例子，原文是英文）", x, 1.45, w, 0.42, size=16, bold=True, color=DARK, valign="middle")
    y = 1.98
    for label, body in [("编号", "2027-01-04-01，写回决定时要用"), ("品种和方向", "MGC（黄金），看涨，10 天"), ("经济逻辑", "美联储暗示降息，实际利率下降"),
                        ("传导机制", "持有黄金的机会成本变低，买的人变多"), ("引用的新闻", "美联储网站的链接，可以点开核对"),
                        ("critic 的意见", "另一个 AI 的检查：同意、要改或反对")]:
        s.text(label, x, y, 1.45, size=13, bold=True, color=TEAL)
        y += max(s.text(body, x + 1.5, y, w - 1.5, size=13), 0.25) + 0.16
        s.ax.plot([x, x + w], [y - 0.08, y - 0.08], color="#D5DCE2", linewidth=0.8)
    s.text("判断三件事：逻辑通不通、是不是已经反映在价格里、能不能用数据检验。\n不用必须写原因，AI 以后会避开同样的假设。", x, y + 0.1, w, size=13)
    s.text("先用 oxs-zsj 登录 AWS 网页、改掉初始密码，再做第 1 步。登录不了时，由 llx 把第 2 步的结果私下发给你。", M, 6.0, INNER, size=15, bold=True, color=RED)
    s.text("第一次先运行 uv sync --locked --all-extras。假设存在 S3，GitHub 和 dashboard 里没有原文。gzh 也能看，只有 zsj 能写回决定。12-28 三条没有 critic。",
           M, 6.45, INNER, size=12, color=GRAY)
    s.save(n)


def team_gzh(pdf, n):
    person_page(pdf, n, "gzh：看风险、看成交、管人工干预", [
        ["每天", "看有没有调仓被拦下、回撤多少、保证金够不够", "dashboard OXS-Strategy 第 07 节"],
        ["每天", "看我们算的盈亏和 IBKR 对不对得上", "dashboard OXS-Strategy 第 10 节"],
        ["换月前", "看哪天之前必须换到哪个合约，和 TWS 核对", "换月日历（2_Core_Entity/ 里的 REF-4）"],
        ["要改上限时", "提出新的仓位、换手、保证金上限", "先写 8_Project_Management/ 的 idea.md；上限在各策略的 config.yaml"],
        ["出事时", "在 TWS 撤单、平仓，或让 llx 运行停止命令", "halt 撤掉全部挂单；flatten 全部平仓"]],
                "被拦下的常见原因和先查什么，写在 src/oxs/risk/pre_trade/README.md 第 04 节。")


def team_setup(pdf, n):
    s = Slide(pdf, "第一次用：三步就能开始")
    cards(s, [("1  下载仓库", "git clone https://github.com/\nshjunz/oxford-street.git\n\ngit checkout OXQ-67\n\nOXQ-67 合并到 main 以后，第二行就不用了", TEAL),
              ("2  用 Claude Code 打开", "在仓库文件夹里打开 Claude Code。\n\n规则会自动加载，它知道文件该放哪里、改完要更新什么。\n\n只看文档和提想法，到这里就够了", TEAL),
              ("3  要跑代码时再装", "先装 uv，再运行：\n\nmake install\nmake env\n\n行情数据不在仓库里，要跑回测先找 llx 拿", BLUE)], 1.6, 3.9, 3, size=16)
    s.text("密码和账户号只填在 make env 创建的本机设置文件里，不要写进其他文件：仓库是公开的。", M, 5.8, INNER, size=17, bold=True, color=RED)
    s.text("AWS 账号已经建好：zsj 用 oxs-zsj，gzh 用 oxs-gzh，登录网址和初始密码找 llx 要。第一次登录要改密码。除了 IBKR 密码什么都能看；只有 llx 能改。",
           M, 6.3, INNER, size=14, color=GRAY)
    s.save(n)


def team_claude(pdf, n):
    s = Slide(pdf, "可以直接这样对 Claude Code 说")
    cards(s, [("看懂系统", "“我是 Risk & Trader，告诉我每天该看什么，用例子解释。”", TEAL),
              ("提想法", "“我是 gzh，想把单个品种的上限调低，帮我写进我的 idea.md。”", TEAL),
              ("写草案", "“决定做这个想法，帮我写草案，先列出要我决定的问题。”", TEAL),
              ("新建策略", "“用 strategy_template 建一个策略，交易黄金和原油，每周调仓一次。”", TEAL),
              ("看报告", "“解释这份回测报告：最大回撤是多少，和标普比怎么样？”", TEAL),
              ("交给别人看", "“检查我改了哪些文件，有没有不归我管的，再写一个 commit message。”", TEAL)], 1.6, 2.0, 3, size=16)
    s.text("它说要部署、删除或改风控上限时，先停下来问 llx 或负责的人，不要直接同意。", M, 6.15, INNER, size=16, bold=True, color=RED)
    s.save(n)


def team_todo(pdf, n):
    s = Slide(pdf, "现在等你们做的事")
    half = (INNER - 0.4) / 2
    s.card(M, 1.4, half, 4.2, "zsj", head_size=20, head_color=TEAL)
    s.bullets(["用 oxs-zsj 登录 AWS，改掉初始密码", "和 llx 一起把 OXQ-67 合并到 main", "在 GitHub 打开 main 的保护，只有你有权限", "决定 4 条经济假设用不用（12-28 三条、12-30 一条），见第 10 页",
               "看募资报告和投资人报告的样例，说哪里看不懂"], M + 0.2, 2.25, half - 0.4, size=16, space=0.2)
    x = M + half + 0.4
    s.card(x, 1.4, half, 4.2, "gzh", head_size=20, head_color=BLUE)
    s.bullets(["用 oxs-gzh 登录 AWS，改掉初始密码", "把 GitHub 用户名告诉 llx", "手算核对一笔入金的管理费、业绩报酬和高水位", "把换月日历和 TWS 上的日期核对一遍",
               "确认每日仿真的对比晚一个交易日能不能接受", "说说 OXS-Strategy 里哪张表看不懂、还缺什么"], x + 0.2, 2.25, half - 0.4, size=16, space=0.2)
    s.text("做完以后：打开 docs/5_CICD/ 里自己的 data.svg，再到 docs/8_Project_Management/ 的 idea.md 写一行想法。", M, 5.9, INNER, size=17, bold=True, color=DARK)
    s.save(n)


TEAM_PAGES = [team_cover, team_requirements, team_core, team_architecture, team_schedule, team_cicd, team_records, team_flow,
              team_zsj, team_hypotheses, team_gzh, team_setup, team_claude, team_todo]


# %%
# Main
if __name__ == "__main__":
    run(__doc__.strip().splitlines()[0], "getting-started", "从这里开始用 Oxford Street", "Oxford Street · 从这里开始 · 2027-01", TEAM_PAGES)
