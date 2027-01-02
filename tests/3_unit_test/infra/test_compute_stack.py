"""
test_compute_stack.py - Unit tests of infra/compute_stack.py: task definitions, ib-gateway and the schedules of I2.
"""

# %%
# Imports
import json

import pytest

# %%
# Helpers

# Template of the compute stack
@pytest.fixture
def compute(synth, make_env):
    """
    The synthesized oxs-compute template.
    """

    return synth(make_env())["compute"]

# Task definitions by family
@pytest.fixture
def tasks(compute, resources):
    """
    Task definition properties per family.
    """

    return {t["Properties"]["Family"]: t["Properties"] for t in resources(compute, "AWS::ECS::TaskDefinition").values()}

# %%
# Tasks

def test_sizes_and_architectures(tasks):
    """
    oxs tasks on ARM64, the gateway on x86_64, with the sizes of AD-33, AD-49, AD-63 and R5.
    """

    sizes = {f: (t["Cpu"], t["Memory"], t["RuntimePlatform"]["CpuArchitecture"]) for f, t in tasks.items()}
    assert sizes == {"oxs-live": ("512", "2048", "ARM64"), "oxs-data-update": ("1024", "4096", "ARM64"),
                     "oxs-research": ("512", "2048", "ARM64"), "ib-gateway": ("512", "2048", "X86_64")}

def test_oxs_tasks_get_the_bucket_and_connection_settings(tasks):
    """
    OXS_S3_BUCKET plus the four IBKR_* settings of each account they use, from SSM.
    """

    live, = tasks["oxs-live"]["ContainerDefinitions"]
    assert live["Environment"] == [{"Name": "OXS_S3_BUCKET", "Value": "oxs-test-bucket"}]
    names = sorted(s["Name"] for s in live["Secrets"])
    assert names == sorted(f"IBKR_{a}_{k}" for a in ("DEMO", "OTHER") for k in ("ACCOUNT_ID", "HOST", "PORT", "CLIENT_ID"))
    assert "parameter/oxs/ibkr/IBKR_DEMO_ACCOUNT_ID" in json.dumps(live["Secrets"])
    data, = tasks["oxs-data-update"]["ContainerDefinitions"]
    assert {s["Name"] for s in data["Secrets"]} == {f"IBKR_DEMO_{k}" for k in ("ACCOUNT_ID", "HOST", "PORT", "CLIENT_ID")}
    assert live["StopTimeout"] == 120 and "abc123" in json.dumps(live["Image"])

def test_research_task_has_its_own_role_and_no_ibkr_settings(tasks):
    """
    oxs-research: the oxs-agent image (AD-67), no IBKR setting, task role oxs-research (AD-63).
    """

    research, = tasks["oxs-research"]["ContainerDefinitions"]
    env = {e["Name"]: e["Value"] for e in research["Environment"]}
    assert env["OXS_S3_BUCKET"] == "oxs-test-bucket" and env["AGENT_OBSERVABILITY_ENABLED"] == "true"
    assert not any("IBKR" in n for n in env)
    assert "Secrets" not in research and "abc123" in json.dumps(research["Image"])
    assert "AgentRepository" in json.dumps(research["Image"])
    role = json.dumps(tasks["oxs-research"]["TaskRoleArn"])
    assert "ResearchRole" in role and "ResearchRole" not in json.dumps(tasks["oxs-live"]["TaskRoleArn"])

@pytest.mark.parametrize("name", ["oxs-live", "oxs-data-update"])
def test_trading_tasks_keep_the_oxs_image(tasks, name):
    """
    The trading tasks do not run on the oxs-agent image (AD-67).
    """

    assert "AgentRepository" not in json.dumps(tasks[name]["ContainerDefinitions"][0]["Image"])

def test_spans_go_to_their_own_log_group(compute, resources, tasks):
    """
    The spans of oxs-research go to a log group the stack creates, kept 30 days; OpenTelemetry logs and
    metrics are off (AD-67).
    """

    research, = tasks["oxs-research"]["ContainerDefinitions"]
    env = {e["Name"]: e["Value"] for e in research["Environment"]}
    headers = dict(h.split("=") for h in env["OTEL_EXPORTER_OTLP_TRACES_HEADERS"].split(","))
    group, = [g["Properties"] for g in resources(compute, "AWS::Logs::LogGroup").values()
              if g["Properties"]["LogGroupName"] == headers["x-aws-log-group"]]
    assert group["RetentionInDays"] == 30 and headers["x-aws-log-stream"]
    assert env["OTEL_LOGS_EXPORTER"] == env["OTEL_METRICS_EXPORTER"] == "none"

def test_live_and_data_update_have_their_own_roles(tasks):
    """
    oxs-live runs with task role oxs, oxs-data-update with task role oxs-data-update (AD-10).
    """

    live, data = json.dumps(tasks["oxs-live"]["TaskRoleArn"]), json.dumps(tasks["oxs-data-update"]["TaskRoleArn"])
    assert "TaskRole" in live and "DataRole" not in live
    assert "DataRole" in data and "TaskRole" not in data

def test_gateway_logs_in_and_restarts_after_the_close(tasks):
    """
    The gateway gets the IBKR login of its trading mode from SSM (AD-56) and restarts at
    16:05 Chicago (AD-45).
    """

    gateway, = tasks["ib-gateway"]["ContainerDefinitions"]
    env = {e["Name"]: e["Value"] for e in gateway["Environment"]}
    assert env["AUTO_RESTART_TIME"] == "04:05 PM" and env["TIME_ZONE"] == "America/Chicago"
    assert env["TRADING_MODE"] == "paper" and env["READ_ONLY_API"] == "no"
    secrets = {s["Name"]: json.dumps(s["ValueFrom"]) for s in gateway["Secrets"]}
    assert set(secrets) == {"TWS_USERID", "TWS_PASSWORD"}
    assert "parameter/oxs/ibkr/PAPER_TWS_USERID" in secrets["TWS_USERID"]
    assert "parameter/oxs/ibkr/PAPER_TWS_PASSWORD" in secrets["TWS_PASSWORD"]
    assert sorted(p["ContainerPort"] for p in gateway["PortMappings"]) == [4003, 4004]
    assert "10.50.1l" in json.dumps(gateway["Image"])

def test_one_gateway_at_a_time(compute, resources):
    """
    desired count from cdk.json (0 in the paper phase, AD-55), the old task stops first (AD-38),
    public IP (AD-8), DNS TTL 10 s (AD-6).
    """

    service, = resources(compute, "AWS::ECS::Service").values()
    p = service["Properties"]
    assert p["DesiredCount"] == 0 and p["DeploymentConfiguration"]["MinimumHealthyPercent"] == 0
    assert p["DeploymentConfiguration"]["MaximumPercent"] == 100
    assert p["NetworkConfiguration"]["AwsvpcConfiguration"]["AssignPublicIp"] == "ENABLED"
    discovery, = resources(compute, "AWS::ServiceDiscovery::Service").values()
    assert discovery["Properties"]["Name"] == "ib-gateway"
    assert discovery["Properties"]["DnsConfig"]["DnsRecords"] == [{"TTL": 10, "Type": "A"}]

def test_images_are_kept_and_never_retagged(compute, resources):
    """
    The ECR repositories outlive the stack and have immutable tags (AD-31).
    """

    repos = {r["Properties"]["RepositoryName"]: r for r in resources(compute, "AWS::ECR::Repository").values()}
    assert set(repos) == {"oxs", "oxs-agent", "ib-gateway"}
    assert all(r["DeletionPolicy"] == "Retain" and r["Properties"]["ImageTagMutability"] == "IMMUTABLE"
               for r in repos.values())

def test_oxs_keeps_three_tagged_images(compute, resources):
    """
    The oxs repository expires tagged images beyond the last three and has
    no rule for untagged manifests (AD-58).
    """

    repo, = [r for r in resources(compute, "AWS::ECR::Repository").values()
             if r["Properties"]["RepositoryName"] == "oxs"]
    rules = json.loads(repo["Properties"]["LifecyclePolicy"]["LifecyclePolicyText"])["rules"]
    assert [r["selection"] for r in rules] == [{"tagStatus": "tagged", "tagPatternList": ["*"],
                                                "countType": "imageCountMoreThan", "countNumber": 3}]

def test_missing_client_id_base_is_refused(synth, make_env):
    """
    A strategy whose account has no client id base cannot be deployed.
    """

    with pytest.raises(ValueError, match="client_id_base has no entry for \\['OTHER'\\]"):
        synth(make_env(client_id_base={"DEMO": 10}))

# %%
# Schedules

# Schedules by name
@pytest.fixture
def schedules(compute, resources):
    """
    Schedule properties per name.
    """

    return {s["Properties"]["Name"]: s["Properties"] for s in resources(compute, "AWS::Scheduler::Schedule").values()}

def test_one_schedule_per_time_strategy_and_provider(schedules):
    """
    A rebalance per time, a performance and a daily simulation per strategy, a data update per provider.
    """

    assert {n: s["ScheduleExpression"] for n, s in schedules.items() if not n.startswith("oxs-gateway-")} == {
        "oxs-rebalance-demo-0900": "cron(0 9 ? * MON-FRI *)",
        "oxs-rebalance-demo-1445": "cron(45 14 ? * MON-FRI *)",
        "oxs-performance-demo": "cron(15 16 ? * MON-FRI *)",
        "oxs-daily-sim-demo": "cron(15 17 ? * MON-FRI *)",
        "oxs-rebalance-other-1445": "cron(45 14 ? * MON-FRI *)",
        "oxs-performance-other": "cron(15 16 ? * MON-FRI *)",
        "oxs-daily-sim-other": "cron(15 17 ? * MON-FRI *)",
        "oxs-data-update-ibkr": "cron(45 16 ? * MON-FRI *)",
        "oxs-data-update-fed": "cron(45 16 ? * MON-FRI *)",
        "oxs-research": "cron(15 17 ? * MON-FRI *)",
    }
    assert {s["ScheduleExpressionTimezone"] for s in schedules.values()} == {"America/Chicago"}

def test_schedules_are_in_the_live_group(compute, schedules, resources):
    """
    Schedule groups oxs-live-sg and oxs-research-sg; oxs-research is the only schedule in
    oxs-research-sg, so oxs-research-stop stops nothing else (AD-63, AD-65).
    """

    groups = {g["Properties"]["Name"]: k for k, g in resources(compute, "AWS::Scheduler::ScheduleGroup").items()}
    assert set(groups) == {"oxs-live-sg", "oxs-research-sg"}
    research = {n for n, s in schedules.items() if s["GroupName"] == {"Ref": groups["oxs-research-sg"]}}
    assert research == {"oxs-research"}
    assert all(s["GroupName"] == {"Ref": groups["oxs-live-sg"]} for n, s in schedules.items() if n not in research)

def test_only_enabled_strategies_run(schedules, synth, make_env, resources):
    """
    A strategy with paper.enabled false, or every schedule with schedules_enabled false, is DISABLED.
    """

    assert {n: s["State"] for n, s in schedules.items() if "other" in n} == {
        "oxs-rebalance-other-1445": "DISABLED", "oxs-performance-other": "DISABLED",
        "oxs-daily-sim-other": "DISABLED"}
    assert schedules["oxs-rebalance-demo-0900"]["State"] == "ENABLED"
    off = synth(make_env(schedules_enabled=False))["compute"]
    assert {s["Properties"]["State"] for s in resources(off, "AWS::Scheduler::Schedule").values()} == {"DISABLED"}

def test_paused_deployment_keeps_only_its_performance(synth, make_env, strategies, resources):
    """
    A paused or stopped deployment sends no orders: its rebalance is DISABLED, its performance still
    runs (AD-59), and the gateway windows leave out its rebalance times.
    """

    strategies[0].deployment.status = "paused"
    compute = synth(make_env(), strategies=strategies)["compute"]
    states = {s["Properties"]["Name"]: s["Properties"]["State"]
              for s in resources(compute, "AWS::Scheduler::Schedule").values()}
    assert states["oxs-rebalance-demo-0900"] == states["oxs-rebalance-demo-1445"] == "DISABLED"
    assert states["oxs-performance-demo"] == "ENABLED"
    assert "oxs-gateway-start-0845" not in states and "oxs-gateway-start-1600" in states

def test_deployment_of_the_other_mode_is_refused(synth, make_env, strategies):
    """
    The gateway logs in to one kind of account: a live deployment in a paper environment
    fails the synth instead of being scheduled (AD-56, AD-59).
    """

    strategies[1].deployment.mode = "live"
    with pytest.raises(ValueError, match=r"deployments \['other'\] are not paper"):
        synth(make_env(), strategies=strategies)

def test_run_task_pins_the_revision_and_command(schedules):
    """
    The RunTask input names this deploy's task definition (AD-32), the command and
    the network of sg-oxs-task; a late start is given up after 10 minutes (AD-28).
    """

    target = schedules["oxs-rebalance-demo-1445"]["Target"]
    assert target["Arn"] == "arn:aws:scheduler:::aws-sdk:ecs:runTask"
    assert target["RetryPolicy"]["MaximumEventAgeInSeconds"] == 600
    text = json.dumps(target["Input"])
    assert '{"Ref": "oxsliveTask' in text
    assert '\\"Command\\":[\\"python\\",\\"-m\\",\\"oxs.live\\",\\"rebalance\\",\\"demo\\",\\"--deployment\\",\\"demo\\",\\"--submit\\"]' in text
    performance = json.dumps(schedules["oxs-performance-demo"]["Target"]["Input"])
    assert '\\"performance\\",\\"demo\\",\\"--deployment\\",\\"demo\\"]' in performance
    assert '\\"AssignPublicIp\\":\\"ENABLED\\"' in text
    data = json.dumps(schedules["oxs-data-update-ibkr"]["Target"]["Input"])
    assert '\\"oxs.etl.workflow.workflow_md\\",\\"--account\\",\\"DEMO\\"' in data
    news = json.dumps(schedules["oxs-data-update-fed"]["Target"]["Input"])
    assert '\\"Command\\":[\\"python\\",\\"-m\\",\\"oxs.etl.workflow.workflow_fn\\"]' in news
    assert '{"Ref": "oxsdataupdateTask' in news and "--account" not in news
    research = json.dumps(schedules["oxs-research"]["Target"]["Input"])
    assert '\\"Command\\":[\\"opentelemetry-instrument\\",\\"python\\",\\"-m\\",\\"oxs.agent_hypothesis\\",\\"run\\"]' in research
    assert '{"Ref": "oxsresearchTask' in research and "ResearchSg" in research and "TaskSg" not in research

@pytest.mark.parametrize("mode", ["paper", "live"])
def test_daily_sim_names_its_deployment_and_mode(synth, make_env, strategies, resources, mode):
    """
    The daily simulation runs as oxs-live with the account, mode, folder and capital of its deployment, so the
    lines of a paper and a live account stay apart (AD-71).
    """

    for s in strategies:
        s.deployment.mode = mode
    strategies[0].deployment.capital = 250000.0
    compute = synth(make_env(trading_mode=mode), strategies=strategies)["compute"]
    text, = [json.dumps(s["Properties"]["Target"]["Input"]) for s in resources(compute, "AWS::Scheduler::Schedule").values()
             if s["Properties"]["Name"] == "oxs-daily-sim-demo"]
    command = ["python", "-m", "oxs.simulation", "daily-sim", "demo", "--deployment", "demo", "--account", "DEMO",
               "--mode", mode, "--folder", "deployments/demo", "--capital", "250000.0"]
    assert '\\"Command\\":[' + ",".join(f'\\"{x}\\"' for x in command) + "]" in text
    assert '{"Ref": "oxsliveTask' in text

def test_scheduler_role_starts_only_the_three_tasks(compute, resources):
    """
    oxs-scheduler: RunTask on oxs-live, oxs-data-update and oxs-research, PassRole on their four roles (AD-26),
    UpdateService on ib-gateway only (AD-55).
    """

    role, = resources(compute, "AWS::IAM::Role").values()
    assert role["Properties"]["RoleName"] == "oxs-scheduler"
    policy, = resources(compute, "AWS::IAM::Policy").values()
    run, pass_role, update = policy["Properties"]["PolicyDocument"]["Statement"]
    assert run["Action"] == "ecs:RunTask" and len(run["Resource"]) == 3
    assert pass_role["Action"] == "iam:PassRole" and len(pass_role["Resource"]) == 4
    assert update["Action"] == "ecs:UpdateService" and "GatewayService" in json.dumps(update["Resource"])

def test_paper_gateway_runs_in_windows(schedules, compute, resources):
    """
    Paper phase: the deploy leaves ib-gateway at 0 and schedules start and stop it around the
    enabled runs, every weekday in Chicago time; other's 14:45 is disabled, so it adds nothing (AD-55).
    """

    gateway = {n: s for n, s in schedules.items() if n.startswith("oxs-gateway-")}
    assert {n: s["ScheduleExpression"] for n, s in gateway.items()} == {
        "oxs-gateway-start-0845": "cron(45 8 ? * MON-FRI *)", "oxs-gateway-stop-0950": "cron(50 9 ? * MON-FRI *)",
        "oxs-gateway-start-1430": "cron(30 14 ? * MON-FRI *)", "oxs-gateway-stop-1735": "cron(35 17 ? * MON-FRI *)"}
    service, = resources(compute, "AWS::ECS::Service").values()
    assert service["Properties"]["DesiredCount"] == 0

@pytest.mark.parametrize("name, count", [("oxs-gateway-start-0845", 1), ("oxs-gateway-stop-0950", 0),
                                         ("oxs-gateway-start-1430", 1), ("oxs-gateway-stop-1735", 0)])
def test_gateway_schedule_sets_the_count(schedules, name, count):
    """
    A start schedule sets ib-gateway to 1 task, a stop schedule to 0 (AD-55).
    """

    schedule = schedules[name]
    assert schedule["Target"]["Arn"] == "arn:aws:scheduler:::aws-sdk:ecs:updateService"
    assert schedule["State"] == "ENABLED"
    text = "".join(p for p in schedule["Target"]["Input"]["Fn::Join"][1] if isinstance(p, str))
    assert f'"DesiredCount":{count}' in text

@pytest.mark.parametrize("overrides", [{"trading_mode": "live", "ib_gateway_count": 1}, {"schedules_enabled": False}])
def test_no_gateway_windows(synth, make_env, strategies, resources, overrides):
    """
    Live trading keeps the gateway running all day (AD-3); with the schedules off there is nothing to cover.
    """

    for s in strategies:
        s.deployment.mode = overrides.get("trading_mode", "paper")
    compute = synth(make_env(**overrides))["compute"]
    names = [s["Properties"]["Name"] for s in resources(compute, "AWS::Scheduler::Schedule").values()]
    assert not [n for n in names if n.startswith("oxs-gateway-")]

def test_live_gateway_reads_the_live_login(synth, make_env, strategies, resources):
    """
    trading_mode live: the gateway gets /oxs/ibkr/LIVE_TWS_USERID and LIVE_TWS_PASSWORD (AD-56).
    """

    for s in strategies:
        s.deployment.mode = "live"
    compute = synth(make_env(trading_mode="live", ib_gateway_count=1))["compute"]
    gateway, = [c for t in resources(compute, "AWS::ECS::TaskDefinition").values()
                for c in t["Properties"]["ContainerDefinitions"] if c["Name"] == "ib-gateway"]
    text = json.dumps(gateway["Secrets"])
    assert "LIVE_TWS_USERID" in text and "LIVE_TWS_PASSWORD" in text and "PAPER_" not in text
