"""
compute_stack.py - The ECS cluster, ECR repositories, task definitions, the ib-gateway service and the EventBridge schedules.
"""

# The design is I2 (docs/3_architecture/Infra_architecture/I2_Compute/I2-compute.svg). The schedules are in
# this stack so that every deploy points them at the new task definition revisions (AD-32):
# a schedule in another stack would hold the revision ARN as a CloudFormation export, which
# cannot change while it is imported (AD-25).
#
# First deploy: the ECR repositories are created here, so deploy once with
# -c ib_gateway_count=0, push both images (make push-image, make ib-gateway-image), then deploy
# again; with a desired count of 1 and no image the service never becomes stable.
#
# Paper phase (AD-55): ib_gateway_count is 0 in cdk.json and schedules in the group oxs set the
# desired count to 1 and back to 0 around the runs; a deploy inside a window stops the gateway only
# when GatewayService or GatewayTask changes (CloudFormation then sets ib_gateway_count again).

# %%
# Imports
from datetime import time

import aws_cdk as cdk
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_ecr as ecr
from aws_cdk import aws_ecs as ecs
from aws_cdk import aws_iam as iam
from aws_cdk import aws_logs as logs
from aws_cdk import aws_scheduler as scheduler
from aws_cdk import aws_servicediscovery as sd
from aws_cdk import aws_ssm as ssm

from deploy_config import (AGENT_REPOSITORY, CLUSTER, CONNECTION_KEYS, DATA_TASK, GATEWAY, GATEWAY_PORTS, GATEWAY_REPOSITORY,
                           LIVE_TASK, LOGIN_KEYS, OXS_REPOSITORY, RESEARCH_SCHEDULE_GROUP, RESEARCH_TASK, SCHEDULE_GROUP,
                           TRACE_LOG_GROUP, TRACE_LOG_STREAM, daily_sim_command, env_name, gateway_windows, log_group, login_name, rebalance_schedules, ssm_name, trades)
from oxs.execution.rebalance_schedule import execution_rebalance_times

# %%
# Constants

# Tagged oxs and oxs-agent images kept in ECR: the running one and two to roll back to (AD-58)
OXS_IMAGES_KEPT = 3

# Sizes: (vCPU units, MiB); oxs-live AD-49, oxs-data-update R5, oxs-research AD-63, ib-gateway AD-33
LIVE_SIZE = (512, 2048)
DATA_SIZE = (1024, 4096)
RESEARCH_SIZE = (512, 2048)
GATEWAY_SIZE = (512, 2048)

# Seconds between SIGTERM and SIGKILL, the Fargate maximum: time to upload and drop the lock (step TK6)
STOP_TIMEOUT = cdk.Duration.seconds(120)

# Daily IBC restart inside the container, in GATEWAY_TIME_ZONE (AD-45)
GATEWAY_RESTART = "04:05 PM"
GATEWAY_TIME_ZONE = "America/Chicago"

# Java heap of IB Gateway in MB: the gnzsnz default 768 is small for a 2 GB task
GATEWAY_HEAP_MB = "1024"

# Scheduler: RunTask through the AWS SDK target, with the RunTask request as input; UpdateService
# for the gateway windows (AD-55)
RUN_TASK_TARGET = "arn:aws:scheduler:::aws-sdk:ecs:runTask"
UPDATE_SERVICE_TARGET = "arn:aws:scheduler:::aws-sdk:ecs:updateService"

# A start that keeps failing is given up after 10 minutes, the rebalance window (AD-28, AD-24)
RETRY_MAX_AGE = 600
RETRY_ATTEMPTS = 10

# performance and data_update: every weekday after the CME close, Chicago time (R5)
PERFORMANCE_CRON = "cron(15 16 ? * MON-FRI *)"
DATA_UPDATE_CRON = "cron(45 16 ? * MON-FRI *)"
PERFORMANCE_TIME = time(16, 15)
DATA_UPDATE_TIME = time(16, 45)
CLOSE_TIMEZONE = "America/Chicago"

# daily-sim: half an hour after the data update starts, which takes about 3 minutes (AD-71)
DAILY_SIM_CRON = "cron(15 17 ? * MON-FRI *)"

# Data update command per provider; the news providers need no account and no gateway (AD-62)
DATA_UPDATE_MODULES = {"ibkr": "oxs.etl.workflow.workflow_md"}
NEWS_UPDATE_MODULES = {"fed": "oxs.etl.workflow.workflow_fn"}

# oxs-research: every weekday after the Fed news update, Chicago time (AD-63)
RESEARCH_CRON = "cron(15 17 ? * MON-FRI *)"
RESEARCH_COMMAND = ["opentelemetry-instrument", "python", "-m", "oxs.agent_hypothesis", "run"]

# opentelemetry-instrument in oxs-research (AD-67): the AWS distro sends the spans, prompts and answers
# included, to TRACE_LOG_GROUP. No OpenTelemetry logs or metrics: the log lines already are in
# /ecs/oxs-research, and every metric would cost extra
TRACE_ENVIRONMENT = {
    "AGENT_OBSERVABILITY_ENABLED": "true",
    "AWS_GENAI_CONTENT_EXTRACTION_OPT_OUT": "true",
    "OTEL_PYTHON_DISTRO": "aws_distro",
    "OTEL_PYTHON_CONFIGURATOR": "aws_configurator",
    "OTEL_RESOURCE_ATTRIBUTES": f"service.name={RESEARCH_TASK},aws.log.group.names={TRACE_LOG_GROUP}",
    "OTEL_TRACES_EXPORTER": "otlp",
    "OTEL_LOGS_EXPORTER": "none",
    "OTEL_METRICS_EXPORTER": "none",
    "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
    "OTEL_EXPORTER_OTLP_TRACES_HEADERS": f"x-aws-log-group={TRACE_LOG_GROUP},x-aws-log-stream={TRACE_LOG_STREAM}",
}

# %%
# Stack
class ComputeStack(cdk.Stack):
    """
    Everything that runs, and when it starts.

    Parameters
    ----------
    scope : Construct
        CDK app.
    construct_id : str
        Stack name.
    env_config : Environment
        Settings of the environment.
    network : NetworkStack
        VPC, security groups and namespace.
    identity : IdentityStack
        Roles of oxs-identity.
    strategies : list of Strategy
        Strategy deployments to schedule (deploy_config.deployed_strategies).
    image_tag : str
        Git sha of the oxs and oxs-agent images.
    **kwargs
        cdk.Stack options.

    Raises
    ------
    ValueError
        If a strategy's or a data update's account has no client_id_base.
        If a data update's provider has no command.
        If a scheduled strategy's rebalance.timezone is not CLOSE_TIMEZONE in
        the paper phase, where the gateway windows need one time zone.
        If a deployment's mode is not the environment's trading_mode: the
        gateway logs in to one kind of account only (AD-56, AD-59).
    """

    def __init__(self, scope, construct_id, env_config, network, identity, strategies, image_tag, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # Every deployment trades the kind of account the gateway logs in to
        other_mode = sorted(s.owner for s in strategies if s.deployment.mode != env_config.trading_mode)
        if other_mode:
            raise ValueError(f"deployments {other_mode} are not {env_config.trading_mode} "
                             "(cdk.json trading_mode); one environment trades one kind of account")

        # Every account used must have its connection settings in SSM
        accounts = {s.owner: s.paper["account"].upper() for s in strategies}
        data_accounts = {p: a.upper() for p, a in env_config.data_update.items()}
        known = {a.upper() for a in env_config.client_id_base}
        missing = sorted((set(accounts.values()) | set(data_accounts.values())) - known)
        if missing:
            raise ValueError(f"cdk.json client_id_base has no entry for {missing}")
        unknown = sorted(set(data_accounts) - set(DATA_UPDATE_MODULES))
        if unknown:
            raise ValueError(f"no data update command for providers {unknown}")

        self.cluster = ecs.Cluster(self, "Cluster", cluster_name=CLUSTER, vpc=network.vpc)

        # Roles of oxs-identity, imported read-only: their permissions are complete there (pull,
        # logs, /oxs/ibkr/*), and grants from here would make the stacks depend on each other
        def role(name, r):
            return iam.Role.from_role_arn(self, name, r.role_arn, mutable=False)
        execution_role = role("ExecutionRole", identity.execution_role)
        task_role = role("TaskRole", identity.task_role)
        data_role = role("DataRole", identity.data_role)
        research_role = role("ResearchRole", identity.research_role)
        gateway_role = role("GatewayRole", identity.gateway_role)

        # Images: tags are git shas or IB Gateway versions, never moved (AD-31); oxs keeps the last
        # OXS_IMAGES_KEPT tagged images, the running one and two to roll back to (AD-39, AD-58). Untagged
        # manifests have no rule: they may belong to a kept image index
        def oxs_repository(construct, name):
            return ecr.Repository(
                self, construct, repository_name=name, removal_policy=cdk.RemovalPolicy.RETAIN,
                image_tag_mutability=ecr.TagMutability.IMMUTABLE,
                lifecycle_rules=[ecr.LifecycleRule(description=f"keep the last {OXS_IMAGES_KEPT} tagged images",
                                                   tag_status=ecr.TagStatus.TAGGED, tag_pattern_list=["*"],
                                                   max_image_count=OXS_IMAGES_KEPT)])
        oxs_repo = oxs_repository("OxsRepository", OXS_REPOSITORY)
        # oxs-research only: the same code with LangChain, LangGraph and OpenTelemetry, which trading does not need (AD-67)
        agent_repo = oxs_repository("AgentRepository", AGENT_REPOSITORY)
        gateway_repo = ecr.Repository(
            self, "GatewayRepository", repository_name=GATEWAY_REPOSITORY, removal_policy=cdk.RemovalPolicy.RETAIN,
            image_tag_mutability=ecr.TagMutability.IMMUTABLE)
        oxs_image = ecs.ContainerImage.from_ecr_repository(oxs_repo, tag=image_tag)
        agent_image = ecs.ContainerImage.from_ecr_repository(agent_repo, tag=image_tag)

        # Connection settings of the accounts, injected from SSM before the container starts (AD-9)
        params = {}

        # Connection secrets of some accounts; each SSM parameter is looked up once
        def connection(names):
            secrets = {}
            for account in sorted(set(names)):
                for key in CONNECTION_KEYS:
                    if (account, key) not in params:
                        params[account, key] = ssm.StringParameter.from_string_parameter_name(
                            self, f"{account}{key}", ssm_name(account, key))
                    secrets[env_name(account, key)] = ecs.Secret.from_ssm_parameter(params[account, key])
            return secrets

        # One oxs task definition (oxs-live, oxs-data-update, oxs-research), ARM64 (AD-2)
        def oxs_task(name, size, names, run_role, image=oxs_image, environment=None):
            task = ecs.FargateTaskDefinition(
                self, f"{name}Task", family=name, cpu=size[0], memory_limit_mib=size[1],
                runtime_platform=ecs.RuntimePlatform(cpu_architecture=ecs.CpuArchitecture.ARM64,
                                                     operating_system_family=ecs.OperatingSystemFamily.LINUX),
                execution_role=execution_role, task_role=run_role)
            task.add_container(
                name, container_name=name, image=image, essential=True, stop_timeout=STOP_TIMEOUT,
                environment={"OXS_S3_BUCKET": env_config.bucket_name, **(environment or {})},
                secrets=connection(names),
                logging=ecs.LogDriver.aws_logs(stream_prefix=name, log_group=logs.LogGroup(
                    self, f"{name}Logs", log_group_name=log_group(name), retention=logs.RetentionDays.ONE_MONTH,
                    removal_policy=cdk.RemovalPolicy.DESTROY)))
            return task

        self.live_task = oxs_task(LIVE_TASK, LIVE_SIZE, accounts.values(), task_role)
        self.data_task = oxs_task(DATA_TASK, DATA_SIZE, data_accounts.values(), data_role)
        # oxs-research: no IBKR settings, its own role (AD-63), image and trace (AD-67)
        self.research_task = oxs_task(RESEARCH_TASK, RESEARCH_SIZE, [], research_role, agent_image, TRACE_ENVIRONMENT)
        # X-Ray does not create the log group of the spans
        logs.LogGroup(self, "TraceLogs", log_group_name=TRACE_LOG_GROUP, retention=logs.RetentionDays.ONE_MONTH,
                      removal_policy=cdk.RemovalPolicy.DESTROY)

        # IB Gateway: community image with IBC (AD-43, AD-44), x86_64 only (AD-2)
        gateway_task = ecs.FargateTaskDefinition(
            self, "GatewayTask", family=GATEWAY, cpu=GATEWAY_SIZE[0], memory_limit_mib=GATEWAY_SIZE[1],
            runtime_platform=ecs.RuntimePlatform(cpu_architecture=ecs.CpuArchitecture.X86_64,
                                                 operating_system_family=ecs.OperatingSystemFamily.LINUX),
            execution_role=execution_role, task_role=gateway_role)
        gateway_task.add_container(
            GATEWAY, container_name=GATEWAY, essential=True,
            image=ecs.ContainerImage.from_ecr_repository(gateway_repo, tag=env_config.gateway_image),
            environment={
                "TRADING_MODE": env_config.trading_mode,
                "READ_ONLY_API": "no",
                "AUTO_RESTART_TIME": GATEWAY_RESTART,
                "TWOFA_TIMEOUT_ACTION": "restart",
                "RELOGIN_AFTER_TWOFA_TIMEOUT": "yes",
                "EXISTING_SESSION_DETECTED_ACTION": "primary",
                "TIME_ZONE": GATEWAY_TIME_ZONE,
                "TZ": GATEWAY_TIME_ZONE,
                "JAVA_HEAP_SIZE": GATEWAY_HEAP_MB,
            },
            # The login of the trading mode, SecureString parameters put in by hand (AD-9, AD-56)
            secrets={key: ecs.Secret.from_ssm_parameter(
                         ssm.StringParameter.from_secure_string_parameter_attributes(
                             self, f"Login{key}", parameter_name=login_name(env_config.trading_mode, key)))
                     for key in LOGIN_KEYS},
            port_mappings=[ecs.PortMapping(container_port=p, protocol=ecs.Protocol.TCP)
                           for p in GATEWAY_PORTS.values()],
            logging=ecs.LogDriver.aws_logs(stream_prefix=GATEWAY, log_group=logs.LogGroup(
                self, "GatewayLogs", log_group_name=log_group(GATEWAY), retention=logs.RetentionDays.ONE_MONTH,
                removal_policy=cdk.RemovalPolicy.DESTROY)))

        # One gateway at a time: stop the old one before the new one logs in (AD-3, AD-38)
        self.gateway = ecs.FargateService(
            self, "GatewayService", service_name=GATEWAY, cluster=self.cluster, task_definition=gateway_task,
            desired_count=env_config.ib_gateway_count, min_healthy_percent=0, max_healthy_percent=100,
            assign_public_ip=True, security_groups=[network.gateway_sg],                       # AD-8
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            circuit_breaker=ecs.DeploymentCircuitBreaker(enable=True, rollback=False),        # fail fast
            cloud_map_options=ecs.CloudMapOptions(
                cloud_map_namespace=network.namespace, name=GATEWAY,
                dns_record_type=sd.DnsRecordType.A, dns_ttl=cdk.Duration.seconds(10)))      # AD-6

        self._schedules(env_config, network, identity, strategies, data_accounts)

    def _schedules(self, env_config, network, identity, strategies, data_accounts):
        """
        The schedule groups oxs-live-sg and oxs-research-sg, their role, one
        schedule per rebalance time, per deployment's performance and daily
        simulation and per provider's data update, and the oxs-research schedule.

        Parameters
        ----------
        env_config : Environment
            Settings of the environment; schedules_enabled switches them on.
        network : NetworkStack
            Subnets and sg-oxs-task.
        identity : IdentityStack
            Roles the started tasks get.
        strategies : list of Strategy
            Strategy deployments to schedule; one with paper.enabled false gets DISABLED
            schedules, a paused or stopped one a DISABLED rebalance (AD-59).
        data_accounts : dict
            Account name per provider.

        Returns
        -------
        None
        """

        group = scheduler.CfnScheduleGroup(self, "ScheduleGroup", name=SCHEDULE_GROUP)
        # Research schedules go here, stopped apart from trading (AD-65)
        research_group = scheduler.CfnScheduleGroup(self, "ResearchScheduleGroup", name=RESEARCH_SCHEDULE_GROUP)

        # Scheduler role: start these three task definitions and nothing else (AD-26)
        role = iam.Role(self, "SchedulerRole", role_name="oxs-scheduler",
                        assumed_by=iam.ServicePrincipal("scheduler.amazonaws.com", conditions={
                            "StringEquals": {"aws:SourceAccount": self.account}}))
        role.add_to_policy(iam.PolicyStatement(
            actions=["ecs:RunTask"],
            resources=[self.live_task.task_definition_arn, self.data_task.task_definition_arn,
                       self.research_task.task_definition_arn],
            conditions={"ArnEquals": {"ecs:cluster": self.cluster.cluster_arn}}))
        role.add_to_policy(iam.PolicyStatement(
            actions=["iam:PassRole"], resources=[identity.execution_role.role_arn, identity.task_role.role_arn,
                                                 identity.data_role.role_arn, identity.research_role.role_arn]))
        role.add_to_policy(iam.PolicyStatement(
            actions=["ecs:UpdateService"], resources=[self.gateway.service_arn]))

        subnets = [s.subnet_id for s in network.vpc.public_subnets]

        # One EventBridge schedule that starts a task with a command
        def add(name, expression, timezone, task, command, enabled, description, in_group=group,
                security_group=network.task_sg):
            # RunTask request, with the task definition revision of this deploy (AD-32)
            request = {
                "Cluster": self.cluster.cluster_arn,
                "TaskDefinition": task.task_definition_arn,
                "LaunchType": "FARGATE",
                "PlatformVersion": "LATEST",
                "Count": 1,
                "NetworkConfiguration": {"AwsvpcConfiguration": {
                    "Subnets": subnets, "SecurityGroups": [security_group.security_group_id],
                    "AssignPublicIp": "ENABLED"}},
                "Overrides": {"ContainerOverrides": [{"Name": task.default_container.container_name,
                                                      "Command": command}]},
            }
            scheduler.CfnSchedule(
                self, name, name=name, group_name=in_group.ref, description=description,
                schedule_expression=expression, schedule_expression_timezone=timezone,
                flexible_time_window=scheduler.CfnSchedule.FlexibleTimeWindowProperty(mode="OFF"),
                state="ENABLED" if enabled else "DISABLED",
                target=scheduler.CfnSchedule.TargetProperty(
                    arn=RUN_TASK_TARGET, role_arn=role.role_arn, input=self.to_json_string(request),
                    retry_policy=scheduler.CfnSchedule.RetryPolicyProperty(
                        maximum_event_age_in_seconds=RETRY_MAX_AGE, maximum_retry_attempts=RETRY_ATTEMPTS)))

        # Per deployment: one rebalance per time (AD-24 skips late ones) while it is active, one
        # performance and one daily simulation while it holds the account (AD-59, AD-71); every command
        # names the deployment. oxs.simulation does not read the registry, so its command carries the
        # deployment's account, mode, folder and capital
        live = ["python", "-m", "oxs.live"]
        for s in strategies:
            enabled = env_config.schedules_enabled and bool(s.paper["enabled"])
            deployment = ["--deployment", s.owner]
            for x in rebalance_schedules(s):
                add(x["name"], x["expression"], x["timezone"], self.live_task,
                    [*live, "rebalance", s.name, *deployment, "--submit"], enabled and trades(s),
                    f"{s.name} {s.owner} rebalance --submit")
            add(f"oxs-performance-{s.owner}", PERFORMANCE_CRON, CLOSE_TIMEZONE, self.live_task,
                [*live, "performance", s.name, *deployment], enabled, f"{s.name} {s.owner} performance")
            add(f"oxs-daily-sim-{s.owner}", DAILY_SIM_CRON, CLOSE_TIMEZONE, self.live_task,
                daily_sim_command(s), enabled, f"{s.name} {s.owner} daily simulation ({s.deployment.mode})")

        # Per provider: the nightly data update
        for provider, account in sorted(data_accounts.items()):
            add(f"oxs-data-update-{provider}", DATA_UPDATE_CRON, CLOSE_TIMEZONE, self.data_task,
                ["python", "-m", DATA_UPDATE_MODULES[provider], "--account", account],
                env_config.schedules_enabled, f"{provider} data update")
        for provider, module in sorted(NEWS_UPDATE_MODULES.items()):
            add(f"oxs-data-update-{provider}", DATA_UPDATE_CRON, CLOSE_TIMEZONE, self.data_task,
                ["python", "-m", module], env_config.schedules_enabled, f"{provider} news data update")

        # Economic hypotheses from the day's news, in the group oxs-research-stop disables (AD-63, AD-65)
        add(RESEARCH_TASK, RESEARCH_CRON, CLOSE_TIMEZONE, self.research_task, RESEARCH_COMMAND,
            env_config.schedules_enabled, "economic hypotheses from the day's news", research_group,
            network.research_sg)

        # Paper phase: ib-gateway only runs in windows around the enabled runs (AD-55)
        if env_config.trading_mode != "paper" or not env_config.schedules_enabled:
            return
        starts = [DATA_UPDATE_TIME] if data_accounts else []
        for s in strategies:
            if not s.paper["enabled"]:
                continue
            if s.timezone != CLOSE_TIMEZONE:
                raise ValueError(f"{s.owner}: gateway windows need rebalance times in {CLOSE_TIMEZONE}")
            starts += [*(execution_rebalance_times(s.config["rebalance"]) if trades(s) else []), PERFORMANCE_TIME]
        for start, stop in gateway_windows(starts):
            for name, at, count in [("start", start, 1), ("stop", stop, 0)]:
                scheduler.CfnSchedule(
                    self, f"Gateway{name}{at:%H%M}", name=f"oxs-gateway-{name}-{at:%H%M}", group_name=group.ref,
                    description=f"{GATEWAY} desired count {count}",
                    schedule_expression=f"cron({at.minute} {at.hour} ? * MON-FRI *)",
                    schedule_expression_timezone=CLOSE_TIMEZONE,
                    flexible_time_window=scheduler.CfnSchedule.FlexibleTimeWindowProperty(mode="OFF"),
                    state="ENABLED",
                    target=scheduler.CfnSchedule.TargetProperty(
                        arn=UPDATE_SERVICE_TARGET, role_arn=role.role_arn,
                        input=self.to_json_string({"Cluster": self.cluster.cluster_arn,
                                                   "Service": self.gateway.service_name, "DesiredCount": count}),
                        retry_policy=scheduler.CfnSchedule.RetryPolicyProperty(
                            maximum_event_age_in_seconds=RETRY_MAX_AGE, maximum_retry_attempts=RETRY_ATTEMPTS)))
