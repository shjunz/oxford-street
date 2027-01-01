"""
dashboards.py - Sections and widgets of the two CloudWatch dashboards OXS-Infra and OXS-Strategy.
"""

# Both dashboards share the component mapping of oxs.runtime.timing.COMPONENTS (step numbers of workflow_registry.md,
# AD-60): every step line {"oxs_step": ..., "component": ...} of a run is grouped by it. The widgets
# read the JSON log lines of oxs.runtime.task (oxs_step, oxs_run, oxs_event) with Logs Insights;
# only the four strategy metrics and the two success counts are CloudWatch metrics, so run, deployment
# and account ids never become metric dimensions. What is not measured is a text widget saying N/A,
# never a zero. A stats alias never repeats a field the query reads (latest(status) as status): Logs Insights
# then refuses the query ("Cycle found in operation dependency graph") or drops the aggregates that use the field.

# %%
# Imports
import aws_cdk as cdk
from aws_cdk import aws_cloudwatch as cloudwatch

from compute_stack import DATA_SIZE, GATEWAY_SIZE, LIVE_SIZE, RESEARCH_SIZE
from deploy_config import CLUSTER, DATA_TASK, GATEWAY, LIVE_TASK, RESEARCH_TASK, log_group

# %%
# Constants

# Fargate prices of eu-west-2 in USD per vCPU-hour and GB-hour (docs/3_architecture/Infra_architecture/I7_Cost/README.md
# section 1), and the public IPv4 address every task has
ARM_RATES = (0.03725, 0.00409)
X86_RATES = (0.04656, 0.00511)
IPV4_HOURLY = 0.005

# Estimated USD per hour of a running task: vCPU and GB of its size times the prices
def _hourly(size, rates):
    """
    Estimated price of a running task.

    Parameters
    ----------
    size : tuple
        vCPU units (1024 = 1 vCPU) and memory in MiB.
    rates : tuple
        USD per vCPU-hour and per GB-hour.

    Returns
    -------
    hourly : float
        USD per hour, the public IPv4 address included.
    """
    return round(size[0] / 1024 * rates[0] + size[1] / 1024 * rates[1] + IPV4_HOURLY, 6)

LIVE_HOURLY = _hourly(LIVE_SIZE, ARM_RATES)
DATA_HOURLY = _hourly(DATA_SIZE, ARM_RATES)
RESEARCH_HOURLY = _hourly(RESEARCH_SIZE, ARM_RATES)
GATEWAY_HOURLY = _hourly(GATEWAY_SIZE, X86_RATES)

# Log groups, and the price per second of the task that writes each
LIVE_LOG = log_group(LIVE_TASK)
DATA_LOG = log_group(DATA_TASK)
RESEARCH_LOG = log_group(RESEARCH_TASK)
GATEWAY_LOG = log_group(GATEWAY)
TASK_LOGS = {LIVE_LOG: LIVE_HOURLY / 3600, DATA_LOG: DATA_HOURLY / 3600, RESEARCH_LOG: RESEARCH_HOURLY / 3600}

# Filters (dashboard pattern variables): the dashboard replaces each token by the text typed in, .* by default
VARIABLES = {"account": "Account", "strategy": "Strategy", "deployment": "Deployment", "task": "Task"}
TOKEN = "__oxs_{}__"
FILTER = " and ".join(f'coalesce({field}, "-") like /{TOKEN.format(field)}/'
                      for field in ("account", "strategy", "deployment"))
TASK_FILTER = f"@log like /{TOKEN.format('task')}/"

# Time ranges the dashboards open with
INFRA_RANGE = "-P7D"
STRATEGY_RANGE = "-P90D"

# Logs Insights rows per table
LIMIT = 50

# Text of a section or widget whose numbers are not measured
NOT_MEASURED = "**N/A**：{}"

# Where each engineering metric of section 14 is, and the sections with more detail
ENGINEERING_TEXT = (
    "**Latency**：P95 耗时表（每一步的 P95 在 04–11 节）。**Reliability**：成功率表（alarm 在 01 节，失败在 13 节）。"
    "**Cost**：LLM 调用表（AWS 费用在 02 节）。**AI Evaluation**：校验失败率、采纳率表（采纳率用最近一次运行读到的"
    "最近 30 天的评审）。**Throughput**：新闻下载量图（S3 数据量在 12 节）。**Scalability**、**Productivity**：N/A，见最下面。")

# %%
# Widgets

# Section title across the whole width
def _title(text):
    """
    Section title across the whole width.

    Parameters
    ----------
    text : str
        Title without the "## ".

    Returns
    -------
    widget : cloudwatch.TextWidget
        One row high.
    """
    return cloudwatch.TextWidget(markdown=f"## {text}", width=24, height=1)

# Text that says what is not measured, and why
def _missing(text, width=24, height=2):
    """
    Text that says what is not measured, and why.

    Parameters
    ----------
    text : str
        Reason shown after N/A.
    width, height : int
        Size on the 24-column grid.

    Returns
    -------
    widget : cloudwatch.TextWidget
        The note.
    """
    return cloudwatch.TextWidget(markdown=NOT_MEASURED.format(text), width=width, height=height)

# Logs Insights table; the account, strategy and deployment filters (or the task filter) follow the first line
def _logs(title, groups, lines, width=12, height=6, task=False):
    """
    Logs Insights table with the dashboard filters.

    Parameters
    ----------
    title : str
        Widget title.
    groups : iterable of str
        Log groups to query.
    lines : list of str
        Query lines; the filter goes after the first one.
    width, height : int
        Size on the 24-column grid.
    task : bool
        True to filter by task instead of account, strategy and deployment.

    Returns
    -------
    widget : cloudwatch.LogQueryWidget
        The table.
    """
    lines = [lines[0], f"filter {TASK_FILTER if task else FILTER}", *lines[1:]]
    return cloudwatch.LogQueryWidget(title=title, log_group_names=list(groups), query_lines=lines,
                                     width=width, height=height, view=cloudwatch.LogQueryVisualizationType.TABLE)

# Last lines of a stats query whose @timestamp aggregates are named {name}_ms: Logs Insights gives them as epoch
# milliseconds, fromMillis turns each into a time named {name}, and display shows only the columns
def _times(names, columns):
    """
    Last lines of a stats query that shows times.

    Parameters
    ----------
    names : iterable of str
        Times to show; the query has each as {name}_ms in epoch milliseconds.
    columns : iterable of str
        Columns of the table, in order.

    Returns
    -------
    lines : list of str
        The fields and the display line.
    """
    return [f"fields {', '.join(f'fromMillis({n}_ms) as {n}' for n in names)}", f"display {', '.join(columns)}"]

# Newest lines of a query, LIMIT of them
def _newest(fields):
    """
    Query lines that show the newest log lines.

    Parameters
    ----------
    fields : iterable of str
        Fields shown after @timestamp.

    Returns
    -------
    lines : list of str
        The fields, sort and limit lines, for at most LIMIT rows.
    """
    return [f"fields @timestamp, {', '.join(fields)}", "sort @timestamp desc", f"limit {LIMIT}"]

# Duration of the steps of one component, in every task that runs it
def _steps(component, width=12):
    """
    Table of how long each step of one component takes.

    Parameters
    ----------
    component : str
        Component as the step lines name it.
    width : int
        Columns of the 24-column grid.

    Returns
    -------
    widget : cloudwatch.LogQueryWidget
        Runs and average, P95 and longest seconds per step and command.
    """
    return _logs(f"{component}：每一步的耗时（秒）", TASK_LOGS, [
        f'filter ispresent(oxs_step) and component = "{component}"',
        "stats count(*) as runs, avg(seconds) as avg_s, pct(seconds, 95) as p95_s, max(seconds) as max_s"
        " by oxs_step, command",
        "sort max_s desc",
    ], width=width)

# Lines of one oxs_event kind
def _events(title, kind, fields, width=12):
    """
    Table of the newest lines of one event.

    Parameters
    ----------
    title : str
        Widget title.
    kind : str
        Value of oxs_event.
    fields : iterable of str
        Fields shown after @timestamp.
    width : int
        Columns of the 24-column grid.

    Returns
    -------
    widget : cloudwatch.LogQueryWidget
        The table.
    """
    return _logs(title, [LIVE_LOG], [f'filter oxs_event = "{kind}"', *_newest(fields)], width=width)

# Estimated cost of the runs of one task: run seconds times the price per second of its size, and
# the run time outside every step
def _run_cost(group, by, width=12):
    """
    Table of the estimated cost of one task's runs.

    Parameters
    ----------
    group : str
        Log group of the task, a key of TASK_LOGS.
    by : str
        Fields the runs are grouped by, as in the query.
    width : int
        Columns of the 24-column grid.

    Returns
    -------
    widget : cloudwatch.LogQueryWidget
        Runs, seconds, seconds outside every step and estimated USD per group.
    """
    return _logs(f"{group}：估算成本（USD，运行秒数 × Fargate 单价）", [group], [
        "filter ispresent(oxs_run)",
        f"fields seconds * {TASK_LOGS[group]:.10f} as usd, seconds - steps_seconds as outside_s",
        "stats count(*) as runs, sum(seconds) as total_s, sum(outside_s) as outside_steps_s,"
        f" sum(usd) as estimated_usd by {by}",
        "sort estimated_usd desc",
    ], width=width)

# Estimated cost per component: only top-level steps (depth 0) count, so nested steps are never counted twice
def _component_cost(group, width=12):
    """
    Table of the estimated cost of each component.

    Parameters
    ----------
    group : str
        Log group of the task, a key of TASK_LOGS.
    width : int
        Columns of the 24-column grid.

    Returns
    -------
    widget : cloudwatch.LogQueryWidget
        Seconds and estimated USD per component and command.
    """
    return _logs(f"{group}：每个 component 的估算成本（USD，只算最外层的步骤）", [group], [
        "filter ispresent(oxs_step) and depth = 0",
        f"fields seconds * {TASK_LOGS[group]:.10f} as usd",
        "stats sum(seconds) as total_s, sum(usd) as estimated_usd by component, command",
        "sort estimated_usd desc",
    ], width=width)

# %%
# Variables

# Account, strategy, deployment and task filters of a dashboard
def variables():
    """
    Pattern variables of the filters: each replaces its token in every query
    of the dashboard by the text typed in; .* (everything) by default.

    Returns
    -------
    variables : list of cloudwatch.DashboardVariable
        One per VARIABLES entry.
    """

    return [cloudwatch.DashboardVariable(
        id=key, type=cloudwatch.VariableType.PATTERN, input_type=cloudwatch.VariableInputType.INPUT,
        value=TOKEN.format(key), label=label, default_value=cloudwatch.DefaultValue.value(".*"), visible=True)
        for key, label in VARIABLES.items()]

# %%
# OXS-Infra

# The 14 sections of OXS-Infra
def infra_sections(alarms, counts, stop_events, cost_stop_log, stop_query, errors_query, bucket):
    """
    Widgets of OXS-Infra, section by section.

    Parameters
    ----------
    alarms : list of cloudwatch.Alarm
        Every alarm of oxs-ops; empty while nothing is scheduled.
    counts : list of cloudwatch.Metric
        Hourly success counts behind the missing-run alarms.
    stop_events : str
        Log group of the ECS task stop events.
    cost_stop_log : str
        Log group of Lambda oxs-cost-stop.
    stop_query : list of str
        Logs Insights lines of the failed task stops.
    errors_query : list of str
        Logs Insights lines of the error lines.
    bucket : str
        S3 bucket name.

    Returns
    -------
    sections : list of (str, list of cloudwatch.IWidget)
        Title and widgets per section, in order.
    """

    every_log = [*TASK_LOGS, GATEWAY_LOG, cost_stop_log]
    service = {"ClusterName": CLUSTER, "ServiceName": GATEWAY}

    # ECS metric of the ib-gateway service
    def ecs(name, statistic="Average", period=cdk.Duration.minutes(5)):
        return cloudwatch.Metric(namespace="AWS/ECS", metric_name=name, dimensions_map=service,
                                 statistic=statistic, period=period)

    # Daily S3 metric of one storage class of the bucket
    def s3(name, storage, statistic="Average"):
        return cloudwatch.Metric(namespace="AWS/S3", metric_name=name, statistic=statistic,
                                 dimensions_map={"BucketName": bucket, "StorageType": storage},
                                 period=cdk.Duration.days(1))

    # Every metric of a namespace with this name, whatever its dimensions
    def search(namespace, name, statistic, seconds, region=None):
        return cloudwatch.MathExpression(
            expression=f"SEARCH('{{{namespace}}} MetricName=\"{name}\"', '{statistic}', {seconds})",
            label="", period=cdk.Duration.seconds(seconds), search_region=region)

    alarm_widget = (cloudwatch.AlarmStatusWidget(title="alarm 状态", alarms=alarms, width=8, height=6) if alarms
                    else _missing("没有 alarm：schedules_enabled 是 false 或没有上线的 deployment", width=8, height=6))
    # ECS sends the service metrics once a minute while ib-gateway runs: minutes running × the hourly price
    gateway_cost = cloudwatch.MathExpression(
        expression=f"SUM(m) / 60 * {GATEWAY_HOURLY}", label=f"{GATEWAY}（USD）",
        using_metrics={"m": ecs("CPUUtilization", "SampleCount", cdk.Duration.minutes(1))},
        period=cdk.Duration.minutes(1))

    return [
        ("01. Overview", [
            alarm_widget,
            _logs("在运行的 deployment（最近一次运行时的状态）", [LIVE_LOG], [
                'filter oxs_event = "deployment"',
                "stats latest(status) as last_status, latest(account) as last_account, latest(strategy) as last_strategy,"
                " latest(@timestamp) as last_run_ms by deployment",
                *_times(["last_run"], ["deployment", "last_status", "last_account", "last_strategy", "last_run"]),
            ], width=8),
            _logs("task 运行结果（次数）", TASK_LOGS, [
                "filter ispresent(oxs_run)",
                "stats count(*) as runs by oxs_run, exit_code, coalesce(deployment, provider) as owner",
                "sort runs desc",
            ], width=8),
        ]),
        ("02. Cost Control", [
            cloudwatch.TextWidget(width=24, height=3, markdown=(
                "**Actual**：AWS/Billing `EstimatedCharges`（us-east-1，要先在 Billing preferences 打开 "
                "billing alerts，没打开时没有数据 = N/A）。**Estimated**：运行秒数 × Fargate 单价（"
                f"oxs-live ${LIVE_HOURLY}/h，oxs-data-update ${DATA_HOURLY}/h，oxs-research ${RESEARCH_HOURLY}/h，"
                f"{GATEWAY} ${GATEWAY_HOURLY}/h，"
                "含 public IPv4）。**Allocated**：oxs-live 的估算成本按发起运行的 deployment、account 和 component "
                "归属，component 只算最外层步骤，嵌套步骤不重复计算。**Shared**：ib-gateway、oxs-data-update、oxs-research、S3、"
                "CloudWatch 由所有 deployment 共用，不分摊，单独显示。")),
            cloudwatch.GraphWidget(title="Actual：每个 AWS service 本月累计（USD）", width=12, height=6,
                                   left=[search("AWS/Billing,Currency,ServiceName", "EstimatedCharges", "Maximum",
                                                21600, "us-east-1")]),
            cloudwatch.SingleValueWidget(title=f"Shared：{GATEWAY} 运行分钟数的估算成本（所选时间范围）",
                                         metrics=[gateway_cost], set_period_to_time_range=True, width=12, height=6),
            _run_cost(LIVE_LOG, "deployment, account, strategy, oxs_run"),
            _run_cost(DATA_LOG, "provider, oxs_run"),
            _component_cost(LIVE_LOG),
            _component_cost(DATA_LOG),
        ]),
        ("03. Runtime & Scheduling", [
            _logs("基础设施等待和 task 运行时间（秒，ECS 停止事件；created→started 是拉 image、注入密钥）",
                  [stop_events], [
                      'filter detail.lastStatus = "STOPPED"',
                      "fields detail.group as task,"
                      " (toMillis(detail.startedAt) - toMillis(detail.createdAt)) / 1000 as wait_s,"
                      " (toMillis(detail.stoppedAt) - toMillis(detail.startedAt)) / 1000 as run_s",
                      "stats count(*) as tasks, avg(wait_s) as avg_wait_s, max(wait_s) as max_wait_s,"
                      " avg(run_s) as avg_run_s by task",
                  ], task=True),
            _logs("程序耗时（秒，oxs_run；steps_s 是最外层步骤之和）", TASK_LOGS, [
                "filter ispresent(oxs_run)",
                "stats count(*) as runs, avg(seconds) as avg_s, pct(seconds, 95) as p95_s, max(seconds) as max_s,"
                " avg(steps_seconds) as steps_s by oxs_run",
            ]),
            _logs("锁：被另一个 task 占着（次数）", TASK_LOGS, [
                "filter @message like /another task is running, lock|lock was taken over|lock not removed/",
                "stats count(*) as times by bin(1d)",
            ], width=8, task=True),
            cloudwatch.GraphWidget(title="EventBridge Scheduler：调用、目标出错（次）", width=8, height=6, left=[
                search("AWS/Scheduler", name, "Sum", 3600) for name in ("InvocationAttemptCount", "TargetErrorCount")]),
            _missing("oxs-live、oxs-data-update、oxs-research 的 CPU、内存：没有 Container Insights（AD-40），"
                     f"只有 {GATEWAY} service 的（08 节）", width=8, height=6),
        ]),
        ("04. Research", [
            _steps("Research"),
            _logs("oxs-research 每次运行（秒、退出码）", [RESEARCH_LOG], [
                "filter ispresent(oxs_run)", *_newest(["exit_code", "seconds", "steps_seconds"])]),
            cloudwatch.GraphWidget(title="Amazon Bedrock：当天的 LLM 费用（USD）、是否到每天的上限", width=12, height=6,
                                   left=[cloudwatch.Metric(namespace="oxs", metric_name="LlmCost",
                                                           dimensions_map={"Research": "hypothesis"},
                                                           statistic="Maximum", period=cdk.Duration.days(1))],
                                   right=[cloudwatch.Metric(namespace="oxs", metric_name="LlmCapped",
                                                            dimensions_map={"Research": "hypothesis"},
                                                            statistic="Maximum", period=cdk.Duration.days(1))]),
            _missing("AWS 上只有经济假设：oxs-research 的 HY1–HY3（AD-63）；新闻下载 FN1–FN2 算 ETL（06 节）；"
                     "Research 的其他步骤在 Quant Researcher、Quant Developer 本机运行，没有 AWS 耗时和成本日志",
                     width=12, height=6),
        ]),
        ("05. Strategy", [_steps("Strategy", width=24)]),
        ("06. ETL", [
            _steps("ETL"),
            _logs("oxs-data-update 每次运行（秒、退出码）", [DATA_LOG], [
                "filter ispresent(oxs_run)", *_newest(["provider", "exit_code", "seconds", "steps_seconds"])]),
            _logs("ETL 错误日志", [DATA_LOG], [
                "filter @message like /(?i)(error|exception|traceback)/", *_newest(["@message"])],
                  width=24, task=True),
        ]),
        ("07. Simulation", [
            _steps("Simulation"),
            _missing("Backtest 在本机运行，没有 AWS 耗时；Daily Sim 的成本含在 oxs-live 的 Allocated 里（02 节）",
                     width=12, height=6),
        ]),
        ("08. Live & IBKR Gateway", [
            cloudwatch.GraphWidget(title=f"{GATEWAY} CPU、内存（%，没有数据 = 没在运行；paper 阶段只在时间窗口内运行）",
                                   width=12, height=6, left=[ecs("CPUUtilization"), ecs("MemoryUtilization")]),
            _steps("Live"),
            _logs("账户路由：每个 deployment 用的账户", [LIVE_LOG], [
                'filter oxs_event = "deployment"',
                "stats count(*) as runs, latest(@timestamp) as last_run_ms by account, deployment, strategy",
                *_times(["last_run"], ["account", "deployment", "strategy", "runs", "last_run"]),
            ]),
            _logs(f"{GATEWAY} 登录、断线", [GATEWAY_LOG], [
                "filter @message like /(?i)(login|2fa|disconnect|connection lost|restart)/", *_newest(["@message"])],
                  task=True),
            _missing("IBKR API 延迟：没有记录每个请求的耗时，只有 RB1–RB2 连接步骤的耗时（上面）"),
        ]),
        ("09. Pre-trade Risk", [
            _steps("Pre-trade Risk"),
            _events("调仓结果和被挡住的原因", "rebalance", ["deployment", "status", "failures.0", "failures.1"]),
        ]),
        ("10. Execution", [
            _steps("Execution"),
            _events("发出、被拒的订单（笔）", "rebalance", ["deployment", "mode", "orders", "submitted", "rejected"]),
            _missing("下单重试次数：execution 不重试单笔订单，没成交的在下一轮重新计算（AD-24）"),
        ]),
        ("11. Post-trade Risk", [
            _steps("Post-trade Risk"),
            _events("切换结算", "settlement", ["deployment", "account", "ok", "failures.0"]),
        ]),
        ("12. Storage, Network & Security", [
            cloudwatch.GraphWidget(title="S3：数据量（bytes）、文件数（每天）", width=12, height=6,
                                   left=[s3("BucketSizeBytes", "StandardStorage")],
                                   right=[s3("NumberOfObjects", "AllStorageTypes")]),
            _logs("权限、认证、文件没保存", every_log, [
                "filter @message like /(?i)(accessdenied|unauthorized|expiredtoken|forbidden|not saved)/",
                *_newest(["@log", "@message"])], task=True),
            _missing("网络流量：没有 VPC flow logs，也没有 NAT（AD-8），task 只走 S3 gateway endpoint 和 public IP"),
        ]),
        ("13. Alerts & Incidents", [
            *([cloudwatch.GraphWidget(title="每小时的成功次数", left=counts, width=24, height=6)] if counts else []),
            cloudwatch.LogQueryWidget(title="task 停止事件（task 失败、Gateway 掉线）", log_group_names=[stop_events],
                                      query_lines=stop_query, width=24, height=6),
            cloudwatch.LogQueryWidget(title="最近的错误日志", log_group_names=every_log,
                                      query_lines=errors_query, width=24, height=8),
        ]),
        ("14. Engineering Metrics", engineering_widgets()),
    ]

# %%
# Engineering metrics summary of OXS-Infra
def engineering_widgets():
    """
    Widgets of the engineering metrics: latency (P95), reliability (task success rate), AI evaluation
    (answers that failed their checks, hypotheses adopted), LLM calls and throughput, and what is not
    measured. The success flag of a run is 1 - least(abs(exit_code), 1): 1 for exit code 0, 0 otherwise.

    Returns
    -------
    widgets : list of cloudwatch.IWidget
        In the order they are laid out.
    """

    news = cloudwatch.MathExpression(
        expression="SEARCH('{oxs,Provider} MetricName=\"NewsBytes\"', 'Maximum', 86400)", label="",
        period=cdk.Duration.days(1))

    return [
        cloudwatch.TextWidget(width=24, height=2, markdown=ENGINEERING_TEXT),
        _logs("Latency：每种运行的耗时（秒，P95）", TASK_LOGS, [
            "filter ispresent(oxs_run)",
            "stats count(*) as runs, avg(seconds) as avg_s, pct(seconds, 95) as p95_s, max(seconds) as max_s by oxs_run",
            "sort p95_s desc",
        ]),
        _logs("Reliability：task 成功率（%，退出码 0 的次数 ÷ 运行次数）", TASK_LOGS, [
            "filter ispresent(oxs_run)",
            "fields 1 - least(abs(exit_code), 1) as succeeded_run",
            "stats count(*) as runs, sum(succeeded_run) as succeeded by oxs_run",
            "fields succeeded / runs * 100 as success_pct",
            "sort success_pct asc",
            "display oxs_run, runs, succeeded, success_pct",
        ]),
        _logs("AI Evaluation：LLM 回答的校验失败率、假设采纳率（%）", [RESEARCH_LOG], [
            'filter oxs_event = "hypothesis"',
            "stats count(*) as runs, sum(summaries_checked) as summary_checks, sum(summaries_invalid) as summary_drops,"
            " sum(hypotheses_checked) as hypothesis_checks, sum(hypotheses_invalid) as hypothesis_drops,"
            " latest(adopted) as adopted_now, latest(rejected) as rejected_now, latest(pending) as pending_now",
            "fields summary_drops / summary_checks * 100 as summary_invalid_pct,"
            " hypothesis_drops / hypothesis_checks * 100 as hypothesis_invalid_pct,"
            " adopted_now / (adopted_now + rejected_now) * 100 as adoption_pct",
            "display runs, summary_checks, summary_invalid_pct, hypothesis_checks, hypothesis_invalid_pct,"
            " adopted_now, rejected_now, pending_now, adoption_pct",
        ], width=24),
        _logs("AI Evaluation：多 agent（修改、supervisor 被纠正的次数，critic 的结论、和评审的一致率 %，没有摘要的新闻）",
              [RESEARCH_LOG], [
            'filter oxs_event = "hypothesis"',
            "stats count(*) as runs, sum(revisions) as revised, sum(overruled) as corrected,"
            " sum(critic_accept) as accepts, sum(critic_revise) as revises, sum(critic_reject) as rejects,"
            " latest(critic_reviewed) as reviewed_now, latest(critic_agreed) as agreed_now,"
            " sum(summaries_missing) as missing by engine",
            "fields agreed_now / reviewed_now * 100 as agreement_pct",
            "display engine, runs, revised, corrected, accepts, revises, rejects, reviewed_now, agreement_pct, missing",
        ], width=24),
        _logs("Cost：每个 agent 的 LLM 调用（次数、耗时秒、token、USD）", [RESEARCH_LOG], [
            'filter oxs_event = "llm_call"',
            "stats count(*) as calls, pct(seconds, 95) as p95_s, sum(input_tokens) as input_total,"
            " sum(output_tokens) as output_total, sum(cost_usd) as usd by agent, model",
        ]),
        cloudwatch.GraphWidget(title="Throughput：每天下载的新闻（bytes，每个数据源）", width=12, height=6, left=[news]),
        _missing("Scalability：没有压测，只有设计上限（NFR-18 最多 5 个策略、NFR-19 最多 3 个数据供应商）；"
                 "Productivity：没有记录人工处理的时间，省下的时间没法算"),
    ]

# %%
# OXS-Strategy

# The 11 sections of OXS-Strategy
def strategy_sections(drawdowns, metric):
    """
    Widgets of OXS-Strategy, section by section.

    Parameters
    ----------
    drawdowns : list of (cloudwatch.Alarm, str, float)
        Drawdown alarm, deployment id and threshold per scheduled deployment.
    metric : callable
        metric(name, deployment, statistic="Maximum") of the strategy metrics.

    Returns
    -------
    sections : list of (str, list of cloudwatch.IWidget)
        Title and widgets per section, in order.
    """

    deployments = [d for _, d, _ in drawdowns]
    if not deployments:
        overview = [_missing("没有上线的 deployment：schedules_enabled 或 paper.enabled 是 false，"
                             "或 strategy/deployments.yaml 里没有 active、paused、stopped 的 deployment")]
    else:
        overview = [
            cloudwatch.AlarmStatusWidget(title="回撤 alarm", alarms=[a for a, _, _ in drawdowns], width=24, height=3),
            cloudwatch.GraphWidget(title="累计收益、回撤（占 capital）", width=12, height=6,
                                   left=[metric(n, d) for d in deployments for n in ("CumulativeReturn", "Drawdown")],
                                   left_annotations=[cloudwatch.HorizontalAnnotation(
                                       value=t, label=f"{d} 回撤 alarm", color=cloudwatch.Color.RED)
                                       for _, d, t in drawdowns]),
            cloudwatch.GraphWidget(title="每日 PnL（USD）", width=12, height=6,
                                   left=[metric("DailyPnl", d) for d in deployments]),
        ]

    return [
        ("01. Overview", [
            *overview,
            _logs("每个 deployment 最近一次 performance（空 = N/A）", [LIVE_LOG], [
                'filter oxs_event = "performance"',
                "stats latest(nav) as last_nav, latest(pnl) as last_pnl, latest(cumulative_return) as last_cumulative_return,"
                " latest(sharpe) as last_sharpe, latest(drawdown) as last_drawdown, latest(last) as last_session"
                " by deployment, account, strategy",
            ]),
            _logs("deployment 时间线（第一次、最后一次运行）", [LIVE_LOG], [
                'filter oxs_event = "deployment"',
                "stats min(@timestamp) as first_run_ms, max(@timestamp) as last_run_ms, latest(status) as last_status,"
                " latest(`start`) as start_at, latest(`end`) as end_at by deployment, account, strategy",
                "sort first_run_ms asc",
                *_times(["first_run", "last_run"], ["deployment", "account", "strategy", "first_run", "last_run",
                                                    "last_status", "start_at", "end_at"]),
            ]),
        ]),
        ("02. Research", [
            _missing("IC、IC Decay、因子表现、IS/OOS：Research 在本机运行，结果在策略的研究报告里，不进 CloudWatch"),
        ]),
        ("03. Strategy", [
            _events("目标权重个数、总敞口和配置版本", "rebalance",
                    ["deployment", "exec_session", "slot", "targets", "gross", "config_version"], width=24),
        ]),
        ("04. ETL & Data Quality", [
            _logs("数据新鲜度：最近一次成功的 data update", [DATA_LOG], [
                "filter ispresent(oxs_run) and exit_code = 0",
                "stats latest(@timestamp) as last_success_ms, count(*) as runs by provider",
                *_times(["last_success"], ["provider", "last_success", "runs"]),
            ], task=True),
            _missing("数据完整性、覆盖率：ETL 出错就停下（退出码 2），没有逐项的质量指标", width=12, height=6),
        ]),
        ("05. Simulation", [
            _events("Live vs Simulation（tracking error、归因差异）", "performance",
                    ["deployment", "last", "tracking_error", "attribution_diff", "attribution_residual"], width=24),
            _missing("Backtest 的结果在本机的回测报告里，不进 CloudWatch"),
        ]),
        ("06. Live Portfolio", [
            _events("总敞口、保证金变化", "rebalance", ["deployment", "exec_session", "gross", "margin_change"]),
            _events("净值（USD）", "performance", ["deployment", "last", "nav", "capital"]),
            _missing("持仓明细和现金：在 deployment 的 records/ 里（positions、strategy-pnl），不进 CloudWatch"),
        ]),
        ("07. Pre-trade Risk", [
            _events("风控实际值和结果", "rebalance", ["deployment", "status", "drawdown", "drawdown_scale",
                                                   "margin_change", "previous_unfilled", "failures.0"], width=24),
            _missing("风控阈值在 config.yaml（drawdown、margin）；回撤阈值画在 01 节的图上"),
        ]),
        ("08. Execution", [
            _events("订单、换手率、估算交易成本", "rebalance",
                    ["deployment", "exec_session", "orders", "submitted", "rejected", "turnover", "cost_estimate"]),
            _events("滑点、没成交", "performance", ["deployment", "last", "orders", "not_filled", "slippage_bps"]),
        ]),
        ("09. Post-trade Risk & Attribution", [
            _events("收益、回撤、波动", "performance", ["deployment", "last", "pnl", "drawdown", "volatility", "sharpe"]),
            _events("归因", "performance", ["deployment", "last", "attribution_diff", "attribution_residual"]),
        ]),
        ("10. IBKR Reconciliation", [
            _events("OXS vs IBKR（空 = 没有 IBKR 数据）", "reconciliation",
                    ["deployment", "account", "session", "oxs_pnl", "ibkr_change", "difference",
                     "sessions_without_equity"], width=24),
        ]),
        ("11. Rebalance & Deployment History", [
            _events("调仓历史", "rebalance", ["deployment", "exec_session", "slot", "mode", "status"]),
            _events("deployment 切换结算", "settlement", ["deployment", "account", "ok", "failures.0"]),
            _logs("每个 deployment 的运行结果（次数）", [LIVE_LOG], [
                "filter ispresent(oxs_run)",
                "stats count(*) as runs by deployment, oxs_run, exit_code",
            ], width=24),
        ]),
    ]

# %%
# Dashboard
def build(stack, construct_id, name, start, sections):
    """
    Dashboard with the filter variables, a title line per section and its widgets.

    Parameters
    ----------
    stack : cdk.Stack
        Stack the dashboard is made in.
    construct_id : str
        Construct id.
    name : str
        Dashboard name.
    start : str
        Time range it opens with, e.g. -P7D.
    sections : list of (str, list of cloudwatch.IWidget)
        infra_sections or strategy_sections.

    Returns
    -------
    board : cloudwatch.Dashboard
        The dashboard.
    """

    board = cloudwatch.Dashboard(stack, construct_id, dashboard_name=name, start=start, variables=variables())
    for title, widgets in sections:
        board.add_widgets(_title(title))
        board.add_widgets(*widgets)

    return board
