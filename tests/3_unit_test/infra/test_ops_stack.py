"""
test_ops_stack.py - Unit tests of infra/ops_stack.py and infra/dashboards.py: the two dashboards of I6.
"""

# %%
# Imports
import csv
import json
import re
from types import SimpleNamespace

import pytest

import dashboards
from alert_messages import DASHBOARD, STRATEGY_DASHBOARD, TASKS
from oxs.live.deployments import MODES, REGISTRY, load_registry
from oxs.runtime.task import PROVIDER_METRICS, RESEARCH_METRICS
from oxs.runtime.timing import COMPONENTS
from tests.schema_check import ROOT

# %%
# Ops

# Section titles of each dashboard (AD-60)
SECTIONS = {
    "OXS-Infra": ["Overview", "Cost Control", "Runtime & Scheduling", "Research", "Strategy", "ETL", "Simulation",
                  "Live & IBKR Gateway", "Pre-trade Risk", "Execution", "Post-trade Risk",
                  "Storage, Network & Security", "Alerts & Incidents", "Engineering Metrics"],
    "OXS-Strategy": ["Overview", "Research", "Strategy", "ETL & Data Quality", "Simulation", "Live Portfolio",
                     "Pre-trade Risk", "Execution", "Post-trade Risk & Attribution", "IBKR Reconciliation",
                     "Rebalance & Deployment History"],
}

# Filters at the top of both dashboards, in order
FILTERS = ["fund", "strategy", "mode", "workflow", "container", "role"]

# Dashboard bodies by name, parsed; references to other resources become "REF"
def _bodies(ops, resources):
    """
    Bodies of both dashboards, parsed.
    """

    bodies = {}
    for b in resources(ops, "AWS::CloudWatch::Dashboard").values():
        body = b["Properties"]["DashboardBody"]
        parts = body["Fn::Join"][1] if isinstance(body, dict) else [body]
        bodies[b["Properties"]["DashboardName"]] = json.loads("".join(x if isinstance(x, str) else "REF" for x in parts))
    return bodies

# Dashboard bodies by name, as JSON text
def _boards(ops, resources):
    """
    Bodies of both dashboards, as JSON text.
    """

    return {name: json.dumps(body, ensure_ascii=False) for name, body in _bodies(ops, resources).items()}

def test_only_two_dashboards(ops, resources):
    """
    oxs-ops makes OXS-Infra and OXS-Strategy and no other dashboard (AD-60).
    """

    assert set(_boards(ops, resources)) == {DASHBOARD, STRATEGY_DASHBOARD} == {"OXS-Infra", "OXS-Strategy"}

@pytest.mark.parametrize("name, count", [("OXS-Infra", 14), ("OXS-Strategy", 11)])
def test_dashboard_sections_and_filters(ops, resources, name, count):
    """
    Each dashboard has its numbered sections in order, and its filters as pattern variables, everything by
    default, whose tokens are in its queries.
    """

    body = _bodies(ops, resources)[name]
    titles = [w["properties"]["markdown"] for w in body["widgets"]
              if w["type"] == "text" and w["properties"]["markdown"].startswith("## ")]
    assert titles == [f"## {i:02d}. {s}" for i, s in enumerate(SECTIONS[name], 1)] and len(titles) == count
    assert [(v["type"], v["pattern"], v["defaultValue"]) for v in body["variables"]] == [
        ("pattern", f"__oxs_{key}__", ".*") for key in FILTERS]
    text = json.dumps(body, ensure_ascii=False)
    assert all(f"__oxs_{key}__" in text for key in FILTERS) and "N/A" in text

# Options of one dropdown of a dashboard, label: value
def _options(ops, resources, name, key):
    """
    Options of the dropdown with this key, by label.
    """

    variable, = [v for v in _bodies(ops, resources)[name]["variables"] if v["id"] == key]
    assert variable["inputType"] == "select"
    return {v["label"]: v["value"] for v in variable["values"]}

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_container_options_are_the_components(ops, resources, name):
    """
    The Container dropdown offers everything and each component the step lines can have, and no name is part
    of another one, so an option never matches a second container.
    """

    options = _options(ops, resources, name, "container")
    assert options.pop("全部") == ".*"
    assert options == {component: component for component in COMPONENTS}
    assert [(a, b) for a in options for b in options if a != b and a in b] == []

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_role_options_are_the_roles(ops, resources, name):
    """
    The Role dropdown offers everything and each confirmed role of roles.csv, by its tag.
    """

    with (ROOT / "docs/2_Core_Entity/Role_Entity/roles.csv").open(encoding="utf-8") as f:
        roles = {row["岗位"]: row["tag 代码"] for row in csv.DictReader(f) if row["tag 代码"] != "TBD"}
    options = _options(ops, resources, name, "role")
    assert options.pop("全部") == ".*"
    assert options == roles
    assert [(a, b) for a in roles.values() for b in roles.values() if a != b and a in b] == []

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_fund_and_strategy_options_cover_the_registry(ops, resources, name):
    """
    Every deployment of deployments.yaml matches exactly one option of Fund and one of Strategy,
    strategy_example is S01 of the example fund, and the lines all strategies share ("-") match every option.
    """

    for key, label in (("fund", "Oxford Street 示例基金"), ("strategy", "S01 期货动量")):
        options = _options(ops, resources, name, key)
        assert options.pop("全部") == ".*"
        assert all(re.search(pattern, "-") for pattern in options.values())
        for d in load_registry(ROOT / "strategy" / REGISTRY):
            found = [x for x, pattern in options.items() if re.search(pattern, d.id)]
            assert len(found) == 1 and (d.strategy != "strategy_example" or found == [label])

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_mode_keeps_paper_and_live_apart(ops, resources, name):
    """
    Each option of Mode shows one kind of account and the lines without one, never the other kind.
    """

    options = _options(ops, resources, name, "mode")
    assert options.pop("全部") == ".*"
    shown = {label: [x for x in (*MODES, "-") if re.search(pattern, x)] for label, pattern in options.items()}
    assert shown == {"Paper 和每日仿真": ["paper", "-"], "Live 和每日仿真": ["live", "-"]}
    assert 'coalesce(trading_mode, \\"-\\") like /__oxs_mode__/' in _boards(ops, resources)[name]

def test_simulation_is_beside_the_account(ops, resources):
    """
    OXS-Infra compares the runs and OXS-Strategy the results of a deployment and its daily simulation; the lines
    drawn over time are by day.
    """

    bodies = _bodies(ops, resources)
    runs, results = (json.dumps(bodies[n], ensure_ascii=False) for n in ("OXS-Infra", "OXS-Strategy"))
    assert "peak_memory_mb" in runs and "RB 和 DS 都有的步骤" in runs
    assert all(f'oxs_event = \\"{kind}\\"' in results for kind in ("comparison", "position_gap", "daily_sim"))
    graphs = [w["properties"] for b in bodies.values() for w in b["widgets"]
              if w["type"] == "log" and w["properties"].get("view") == "timeSeries"]
    assert len(graphs) == 4 and all(g["query"].endswith("by bin(1d)") for g in graphs)

def test_fund_options(tmp_path):
    """
    A strategy keeps its deployments under one option, one without a fund is still listed, ids match as a
    whole, and a strategy in two funds is refused.
    """

    # A fund.yaml with these strategies
    def fund(folder, name, **profiles):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "fund.yaml").write_text(
            json.dumps({"name": name, "profiles": {k: {"id": v, "name": "x"} for k, v in profiles.items()}}))

    runs = [SimpleNamespace(id=i, strategy=s) for i, s in (("a", "a"), ("a_v2", "a"), ("b1", "b"), ("c1", "c"))]
    fund("one", "Fund 1", a="S01")
    fund("two", "Fund 2", b="S02")
    funds, strategies = dashboards.fund_options(runs, tmp_path)
    assert funds == {"Fund 1": "^(a|a_v2|-)$", "Fund 2": "^(b1|-)$", dashboards.NO_FUND: "^(c1|-)$"}
    assert strategies == {"S01 x": "^(a|a_v2|-)$", "S02 x": "^(b1|-)$", "c": "^(c1|-)$"}
    fund("three", "Fund 3", a="S01")
    with pytest.raises(ValueError, match="more than one fund"):
        dashboards.fund_options(runs, tmp_path)

@pytest.mark.parametrize("field", ["123456789012:/ecs/{}", "family:{}", "service:{}"])
@pytest.mark.parametrize("task, workflows", [
    ("oxs-live", ["RB", "PF", "DS"]), ("oxs-data-update", ["MD", "FN"]), ("oxs-research", ["HY"]),
    ("ib-gateway", ["RB", "PF", "MD"])])
def test_text_logs_show_for_the_workflows_of_their_task(ops, resources, field, task, workflows):
    """
    A log group or stop event, which only names its task, matches every workflow that uses the task.
    """

    options = _options(ops, resources, "OXS-Infra", "workflow")
    del options["全部"]
    assert [label[:2] for label, pattern in options.items() if re.search(pattern, field.format(task))] == workflows

@pytest.mark.parametrize("line, workflow", [
    ("rebalance:-", "RB 调仓"), ("deployment:-", "RB 调仓"), ("performance:-", "PF 表现评估"),
    ("reconciliation:-", "PF 表现评估"), ("settlement:-", "PF 表现评估"), ("comparison:-", "PF 表现评估"),
    ("position_gap:-", "PF 表现评估"), ("daily-sim:-", "DS 每日仿真"), ("daily_sim:-", "DS 每日仿真"),
    ("data_update:ibkr", "MD 行情数据更新"),
    ("data_update:fed", "FN Fed 新闻下载"), ("news:fed", "FN Fed 新闻下载"),
    ("research_hypothesis:-", "HY 经济假设"), ("hypothesis:-", "HY 经济假设"), ("llm_call:-", "HY 经济假设")])
def test_a_line_belongs_to_one_workflow(ops, resources, line, workflow):
    """
    The command or event and the provider of a log line match exactly one option of the Workflow dropdown.
    """

    options = _options(ops, resources, "OXS-Infra", "workflow")
    assert options.pop("全部") == ".*" and len(options) == 6
    assert [label for label, pattern in options.items() if re.search(pattern, line)] == [workflow]

@pytest.mark.parametrize("key", FILTERS)
@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_tables_follow_the_dropdowns_or_say_so(ops, resources, name, key):
    """
    The title of a table says it does not follow a dropdown exactly when its query has no such filter.
    """

    tables = [w["properties"] for w in _bodies(ops, resources)[name]["widgets"] if w["type"] == "log"]
    unfiltered = [t["title"] for t in tables if f"__oxs_{key}__" not in t["query"]]
    said = [t["title"] for t in tables
            if t["title"].endswith("（不跟着 filter 变）") or re.search(rf"（不按 [^）]*{key}[^）]*筛）$", t["title"])]
    assert tables and unfiltered == said

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_graphs_and_alarms_say_no_filter_changes_them(ops, resources, name):
    """
    Every graph, number and alarm widget reads metrics, which no filter changes, and its title says so.
    """

    titles = [w["properties"]["title"] for w in _bodies(ops, resources)[name]["widgets"] if w["type"] in ("metric", "alarm")]
    assert titles and [t for t in titles if not t.endswith("（不跟着 filter 变）")] == []

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_tables_name_known_containers_and_roles(ops, resources, name):
    """
    The container and roles written for a table are components of timing.py and tags of the Role dropdown.
    """

    text = "\n".join(w["properties"]["query"] for w in _bodies(ops, resources)[name]["widgets"] if w["type"] == "log")
    used = {key: {x for names in re.findall(rf'coalesce\(oxs_table, "([^"]*)"\) like /__oxs_{key}__/', text)
                  for x in names.split(", ")} for key in ("container", "role")}
    assert used["container"] and used["container"] <= set(COMPONENTS)
    assert used["role"] and used["role"] <= set(_options(ops, resources, name, "role").values())

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_stats_aliases_are_not_fields_the_query_reads(ops, resources, name):
    """
    No stats alias repeats a field its query reads before or inside the stats (latest(status) as status):
    Logs Insights refuses such a query, or drops the aggregates that use the field.
    """

    clashes = []
    tables = [w for w in _bodies(ops, resources)[name]["widgets"] if w["type"] == "log"]
    for widget in tables:
        before, _, stats = widget["properties"]["query"].rpartition("stats ")
        aggregates = stats.split(" by ")[0].split("\n")[0]
        aliases = set(re.findall(r"\bas (\w+)", aggregates))
        read = set(re.findall(r"[@\w.]+", before)) | set(re.findall(r"\(([^()]*)\)", aggregates))
        clashes += [(widget["properties"]["title"], a) for a in sorted(aliases & read)]
    assert tables and clashes == []

def test_infra_dashboard_reads_the_logs_and_metrics(ops, resources):
    """
    OXS-Infra: the alarms, ib-gateway CPU and memory, Billing in us-east-1, the stop events, the step
    and run lines of both oxs tasks and the error lines of every log group.
    """

    body = _boards(ops, resources)["OXS-Infra"]
    assert '"type": "alarm"' in body and "DataUpdateSucceeded" in body and "RebalanceSucceeded" in body
    assert "MemoryUtilization" in body and "ib-gateway" in body and "EstimatedCharges" in body and "us-east-1" in body
    assert "/aws/events/oxs-task-stopped" in body and "toMillis(detail.startedAt)" in body
    assert all(f"/ecs/{task}" in body for task in TASKS) and "/aws/lambda/oxs-cost-stop" in body
    assert "ispresent(oxs_step) and depth = 0" in body and "ispresent(oxs_run)" in body

def test_engineering_metrics_section(ops, resources):
    """
    Section 14 of OXS-Infra sums up the engineering metrics: P95 run time, task success rate from the exit
    codes, the AI evaluation of oxs-research, the LLM calls, the news downloaded, and N/A for what is not measured.
    """

    body = _boards(ops, resources)["OXS-Infra"]
    assert "pct(seconds, 95) as p95_s" in body and "1 - least(abs(exit_code), 1)" in body
    assert "success_pct" in body and 'oxs_event = \\"hypothesis\\"' in body and "adoption_pct" in body
    assert "summary_invalid_pct" in body and "hypothesis_invalid_pct" in body and 'oxs_event = \\"llm_call\\"' in body
    assert "NewsBytes" in body and "Scalability" in body and "Productivity" in body

def test_dashboard_without_alarms(synth, make_env, resources):
    """
    With nothing scheduled OXS-Infra still shows the gateway and the logs, and says there is no alarm.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    body = _boards(ops, resources)["OXS-Infra"]
    assert "Succeeded" not in body and "MemoryUtilization" in body and "没有 alarm" in body

def test_component_cost_is_counted_once(ops, resources):
    """
    The component cost only sums top-level steps (depth 0) at the task's Fargate price: a nested step
    is never counted twice, and a run's time outside every step is a column of its own.
    """

    import dashboards

    body = _boards(ops, resources)["OXS-Infra"]
    assert body.count("ispresent(oxs_step) and depth = 0") == 2 and "seconds - steps_seconds" in body
    assert dashboards.LIVE_HOURLY == pytest.approx(0.5 * 0.03725 + 2 * 0.00409 + 0.005)
    assert dashboards.DATA_HOURLY == pytest.approx(1 * 0.03725 + 4 * 0.00409 + 0.005)
    assert f"{dashboards.LIVE_HOURLY / 3600:.10f}" in body and f"{dashboards.DATA_HOURLY / 3600:.10f}" in body

def test_infra_dashboard_shows_the_research_runs(ops, resources):
    """
    OXS-Infra plots the LLM metrics and reads the oxs-research runs (AD-61).
    """

    body = _boards(ops, resources)["OXS-Infra"]
    assert "LlmCost" in body and "LlmCapped" in body and "oxs-research 每次运行" in body

def test_drawdown_alarm_per_live_deployment(ops, resources):
    """
    Only enabled deployments get an alarm, at config.yaml drawdown.threshold, and lines on OXS-Strategy.
    """

    alarms = {a["Properties"]["AlarmName"]: a["Properties"] for a in resources(ops, "AWS::CloudWatch::Alarm").values()}
    demo = alarms["oxs-drawdown-demo"]
    assert "oxs-drawdown-other" not in alarms
    assert demo["Threshold"] == 0.08 and demo["ComparisonOperator"] == "GreaterThanOrEqualToThreshold"
    assert demo["Dimensions"] == [{"Name": "Deployment", "Value": "demo"}] and demo["Period"] == 86400
    assert demo["TreatMissingData"] == "notBreaching" and "demo" in demo["AlarmDescription"]
    boards = _boards(ops, resources)
    assert "CumulativeReturn" in boards["OXS-Strategy"] and "other" not in boards["OXS-Strategy"]
    alarm_widget, = [w for w in _bodies(ops, resources)["OXS-Infra"]["widgets"] if w["type"] == "alarm"]
    assert len(alarm_widget["properties"]["alarms"]) == 3

def test_strategy_dashboard_without_live_strategies(synth, make_env, resources):
    """
    Nothing scheduled: OXS-Strategy says so (N/A), with no strategy metric filter or drawdown alarm; only
    the provider and research metric filters stay.
    """

    ops = synth(make_env(schedules_enabled=False), live_strategies=[])["ops"]
    assert "没有上线的 deployment" in _boards(ops, resources)["OXS-Strategy"]
    names = {f["Properties"]["MetricTransformations"][0]["MetricName"]
             for f in resources(ops, "AWS::Logs::MetricFilter").values()}
    assert names == set(PROVIDER_METRICS) | set(RESEARCH_METRICS) and not resources(ops, "AWS::CloudWatch::Alarm")

@pytest.mark.parametrize("name", ["OXS-Infra", "OXS-Strategy"])
def test_widgets_fit_the_grid(ops, resources, name):
    """
    Every widget of both dashboards lies inside the 24 columns of the grid.
    """

    widgets = _bodies(ops, resources)[name]["widgets"]
    assert widgets and all(w["x"] + w["width"] <= 24 for w in widgets)
