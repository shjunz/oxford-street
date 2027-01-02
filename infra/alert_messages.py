"""
alert_messages.py - The text of every alert e-mail, and a preview of it with a sample or saved event.
"""

# All alert texts live here, so they can be read and changed in one place (AD-48):
#     make alert-preview                       # the e-mails with the sample event below
#     make alert-preview EVENT=event.json      # the e-mails with a saved ECS event
#     npx aws-cdk deploy oxs-ops -c env=prod   # put the changed texts live (from infra/)
# monitoring.py makes one EventBridge rule per task in TASKS, whose SNS target gets
# events.RuleTargetInput.from_multiline_text(task_stopped(task, events.EventField.from_path)),
# gives each CloudWatch alarm its text from ALARM_DESCRIPTIONS, and hands COST_STOPPED to the
# Lambda oxs-cost-stop and RESEARCH_STOPPED to the Lambda oxs-research-stop.

# %%
# Imports
import json
import re
import sys
from pathlib import Path

# %%
# Texts

# Region of every resource (AD-41)
REGION = "eu-west-2"

# The two CloudWatch dashboards made by monitoring.py (AD-60, infra/dashboards.py), and their console pages
DASHBOARD = "OXS-Infra"
STRATEGY_DASHBOARD = "OXS-Strategy"
DASHBOARD_URL = f"https://{REGION}.console.aws.amazon.com/cloudwatch/home?region={REGION}#dashboards/dashboard/{DASHBOARD}"
STRATEGY_DASHBOARD_URL = (f"https://{REGION}.console.aws.amazon.com/cloudwatch/home?region={REGION}"
                          f"#dashboards/dashboard/{STRATEGY_DASHBOARD}")

# JSON paths of the ECS task state change event
TASK_ARN = "$.detail.taskArn"
EXIT_CODE = "$.detail.containers[0].exitCode"
STOP_CODE = "$.detail.stopCode"
STOPPED_REASON = "$.detail.stoppedReason"
TIME = "$.time"

# Exit codes of oxs-live and oxs-data-update (oxs.runtime.task)
OXS_EXIT_CODES = "退出码：0 = 成功，1 = 没完成或被挡住（例如另一个 task 占着锁），2 = 出错或文件没保存，143 = 被 ECS 停止或超时"

# Tasks with an alert when they stop: task name -> (what it runs, lines on what to check first)
TASKS = {
    "oxs-live": ("实盘交易和每日仿真（rebalance、performance、daily-sim）", [
        OXS_EXIT_CODES,
        "调仓时间点后 10 分钟内可以手动重跑，过了就跳过这一轮（AD-24）",
    ]),
    "oxs-data-update": ("数据ETL（休市后增量更新）", [
        OXS_EXIT_CODES,
        "第二天会整体重跑；调仓前 oxs-live 自己合并当天下载的数据（NFR-3）",
    ]),
    "oxs-research": ("经济假设（读当天新闻，调用 Amazon Nova Micro）", [
        OXS_EXIT_CODES,
        "交易不受影响；当天可以手动重跑 python -m oxs.agent_hypothesis run，只补没有摘要的新闻（AD-63）",
        "刚收到 Amazon Bedrock 到 $3 停用的邮件时，当月不再运行，是预期的（AD-65）",
    ]),
    "ib-gateway": ("IB Gateway（连接 IBKR）", [
        "ECS service 会自动启动新的 task；几分钟后还没恢复，看日志，常见原因是 2FA 没批准",
        "paper 阶段 Gateway 只在时间窗口内运行，按计划的启停不发这封邮件（AD-55）",
        "刚收到 $10 自动停用的邮件时，这次停止是预期的",
    ]),
}

# CloudWatch alarms: alarm name -> description, which the alarm e-mail shows. Saturdays and
# Sundays (UTC) count as successful hours, so a weekend without runs raises no alarm
ALARM_DESCRIPTIONS = {
    "oxs-data-update-missing": (
        "data_update_ibkr 24 小时内没有成功日志（周六、周日按 UTC 不算；Fed 新闻的 data_update_fed 不算在内）。"
        "先看 aws logs tail /ecs/oxs-data-update --since 24h；没有日志说明 task 没启动，查 schedule group oxs-live-sg。"
        "处理见 docs/3_architecture/Infra_architecture/README.md 第 4 节「data_update 失败」。"),
    "oxs-rebalance-audit-missing": (
        "工作日 24 小时内没有 oxs-live rebalance 的成功日志（周六、周日按 UTC 不算）；"
        "rebalance 每个工作日都启动，不是调仓日也会成功退出。"
        "先看 aws logs tail /ecs/oxs-live --since 24h；没有日志说明 schedule 没触发或已停用，查 schedule group oxs-live-sg。"
        "处理见 docs/3_architecture/Infra_architecture/README.md 第 4 节「EventBridge 没有触发」。"),
}

# Description of a strategy's drawdown alarm (AD-54), which the alarm e-mail shows
def drawdown_alarm(deployment, threshold):
    """
    Alarm description when a deployment's live drawdown reaches the threshold.

    Parameters
    ----------
    deployment : str
        Deployment id; the historical deployment's id is the strategy name.
    threshold : float
        Drawdown that raises the alarm, as a fraction.

    Returns
    -------
    text : str
        The description; CloudWatch takes at most 1024 characters.

    Examples
    --------
    >>> drawdown_alarm("strategy_example", 0.1).split("。")[0]
    'deployment strategy_example 的实盘回撤到了 10%（performance 收盘后算，按 deployment 的 capital）'
    """

    return (f"deployment {deployment} 的实盘回撤到了 {threshold:.0%}（performance 收盘后算，按 deployment 的 capital）。"
            f"config.yaml 有 drawdown 规则时，下一轮 rebalance 会按它降仓。"
            f"先看这个 deployment 最新的 records/*-live-trading.pdf 和 {STRATEGY_DASHBOARD_URL}；"
            f"要停下这个 deployment，按 docs/3_architecture/Infra_architecture/I6_Monitoring/README.md 第 2 节「切换 deployment」做。")

# E-mail of Lambda oxs-cost-stop after it stopped everything (AD-47); it fills in {schedules}
COST_STOPPED = "\n".join([
    "[oxs] 当月用量（不算 Amazon Bedrock，不扣 credit）到 $10，已自动停用 oxs-live-sg 和 oxs-research-sg（AD-47）",
    "停用的 schedule：{schedules}",
    "ib-gateway 的 desired count 已改成 0；IBKR 上的挂单和持仓不变，要撤单、平仓时 Trader 在 TWS 里做",
    "先在 Cost Explorer 找出花钱的 service 并处理",
    f"恢复：aws ecs update-service --cluster oxs --service ib-gateway --desired-count 1 --region {REGION}，"
    "再在 infra/ 下运行 npx aws-cdk deploy oxs-compute -c env=prod，schedule 按 cdk.json 重新启用",
    "处理见 docs/3_architecture/Infra_architecture/I6_Monitoring/README.md 第 1 节",
])

# E-mail of Lambda oxs-research-stop after it stopped the research schedules (AD-65); it fills in {schedules}
RESEARCH_STOPPED = "\n".join([
    "[oxs] 当月 Amazon Bedrock 的用量（不扣 credit）到 $3，已自动停用 oxs-research-sg（AD-65）",
    "停用的 schedule：{schedules}",
    "交易不受影响：oxs-live-sg 的 schedule 和 ib-gateway 照常运行；经济假设当月停止",
    "先在 Cost Explorer 看 Amazon Bedrock 的用量，再看 /ecs/oxs-research 日志里每次调用的 token 数",
    "当月不要恢复：budget 的每条线一个月只通知一次，当月恢复后到线不会再停；"
    "下个月 1 日后在 infra/ 下运行 npx aws-cdk deploy oxs-compute -c env=prod，schedule 按 cdk.json 重新启用",
    "处理见 docs/3_architecture/Infra_architecture/I6_Monitoring/README.md 第 1 节",
])

# Console page of a task's log group, newest log stream first
def log_group_url(task):
    """
    CloudWatch console link to the log group /ecs/<task>.

    Parameters
    ----------
    task : str
        Task name.

    Returns
    -------
    url : str
        Console URL; the console wants each / of the name written as $252F.
    """

    return (f"https://{REGION}.console.aws.amazon.com/cloudwatch/home?region={REGION}"
            f"#logsV2:log-groups/log-group/$252Fecs$252F{task}")

# E-mail of a stopped task
def task_stopped(task, field):
    """
    E-mail text when a task stops, one line per item; the first line is the summary.

    Parameters
    ----------
    task : str
        Task name, a key of TASKS.
    field : callable
        Takes a JSON path of the ECS event and returns the text that stands for its value:
        events.EventField.from_path in the stack, the value in a saved event in the preview.

    Returns
    -------
    text : str
        The e-mail text.

    Examples
    --------
    >>> print(task_stopped("oxs-live", lambda path: "?").splitlines()[0])
    [oxs] oxs-live 停止，退出码 ?：实盘交易（rebalance、performance）
    """

    what, hints = TASKS[task]
    lines = [
        f"[oxs] {task} 停止，退出码 {field(EXIT_CODE)}：{what}",
        f"停止原因：{field(STOPPED_REASON)}（{field(STOP_CODE)}）",
        f"时间（UTC）：{field(TIME)}",
        *hints,
        f"看日志：aws logs tail /ecs/{task} --since 1h",
        f"控制台：{log_group_url(task)}",
        f"面板：{DASHBOARD_URL}",
        f"task：{field(TASK_ARN)}",
    ]

    return "\n".join(lines)

# %%
# Preview

# ECS task state change event of a failed oxs-live run, with only the fields the texts use
SAMPLE_EVENT = {
    "source": "aws.ecs",
    "detail-type": "ECS Task State Change",
    "time": "2026-12-22T15:05:12Z",
    "region": REGION,
    "detail": {
        "taskArn": "arn:aws:ecs:eu-west-2:123456789012:task/oxs/0123456789abcdef0123456789abcdef",
        "group": "family:oxs-live",
        "lastStatus": "STOPPED",
        "stopCode": "EssentialContainerExited",
        "stoppedReason": "Essential container in task exited",
        "containers": [{"name": "oxs-live", "exitCode": 2}],
    },
}

# Value at a JSON path such as $.detail.containers[0].exitCode
def lookup(event, path):
    """
    Value at a JSON path of the event, as EventBridge reads it.

    Parameters
    ----------
    event : dict
        Event.
    path : str
        JSON path: $ followed by .key and [index] parts.

    Returns
    -------
    value : object
        The value, or None if the path is not in the event.

    Examples
    --------
    >>> lookup(SAMPLE_EVENT, EXIT_CODE)
    2
    >>> lookup(SAMPLE_EVENT, "$.detail.containers[1].exitCode") is None
    True
    """

    value = event
    for key, index in re.findall(r"\.([^.\[]+)|\[(\d+)\]", path[1:]):
        try:
            value = value[key] if key else value[int(index)]
        except (KeyError, IndexError, TypeError):
            return None

    return value

# Text of every alert e-mail with one event
def preview(event):
    """
    Every alert e-mail as the given event would fill it.

    Parameters
    ----------
    event : dict
        ECS task state change event; the same event fills every task's text.

    Returns
    -------
    text : str
        The e-mails, one block each, then the alarm descriptions; a path missing from the
        event shows as (事件里没有).
    """

    # Event field as text, or a note if the event does not have it
    def field(path):
        value = lookup(event, path)
        return "(事件里没有)" if value is None else str(value)

    blocks = [f"===== EventBridge rule: {task} 停止 =====\n{task_stopped(task, field)}" for task in TASKS]
    blocks += [f"===== CloudWatch alarm: {name} =====\n{text}" for name, text in ALARM_DESCRIPTIONS.items()]
    blocks += [f"===== CloudWatch alarm: oxs-drawdown-strategy_example =====\n{drawdown_alarm('strategy_example', 0.1)}"]
    blocks += ["===== Lambda oxs-cost-stop =====\n" + COST_STOPPED.replace("{schedules}", "oxs-rebalance-...")]
    blocks += ["===== Lambda oxs-research-stop =====\n" + RESEARCH_STOPPED.replace("{schedules}", "oxs-research")]

    return "\n\n".join(blocks)

# %%
# Command line
if __name__ == "__main__":
    print(preview(json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else SAMPLE_EVENT))
