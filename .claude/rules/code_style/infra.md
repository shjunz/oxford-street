---
paths:
  - "infra/**/*.py"
  - "infra/cdk.json"
---

# Infra Code Style Guide

适用于 `infra/` 里的 AWS CDK 代码。Python 的命名、导入、docstring 和注释按 [common.md](common.md)，本文只写 CDK 特有的规定。

## 1. Files

- 代码按以下分工放，新资源放进已有的 stack，不为一个资源新建 stack：

| 内容 | 文件 |
| --- | --- |
| 创建全部 stack、写明先后顺序 | `app.py` |
| 共用的名字和环境设置 | `deploy_config.py` |
| 一个 stack 的资源 | `<名称>_stack.py` |
| 和别的 domain 共用一个 stack 的资源（I5、I6、I7，AD-69） | `security.py`、`monitoring.py`、`cost.py`，由 `<名称>_stack.py` 调用 `build(self, …)` |
| 各环境的公开设置 | `cdk.json` |

- 模块 docstring 下面用注释写出对应的 I 图和决策编号（AD-…）。

  例如：

  ```python
  # The design is I1 (docs/3_architecture/Infra_architecture/I1_Network/I1-network.svg): no private subnet and no NAT
  # Gateway (AD-4); S3 through the free gateway endpoint (AD-5).
  ```

## 2. Stacks

- 一个 stack 写成一个继承 `cdk.Stack` 的 class，资源在 `__init__` 里创建。别的 stack 要用的资源存成 `self` 的属性，并写进 docstring 的 Attributes。

  例如：

  ```python
  class NetworkStack(cdk.Stack):
      """
      The network of every ECS task and service.
      ...
      Attributes
      ----------
      vpc : ec2.Vpc
          VPC oxs.
      """

      def __init__(self, scope, construct_id, env_config, **kwargs):
          super().__init__(scope, construct_id, **kwargs)
  ```

- AWS 模块导入时改成短名，例如 `from aws_cdk import aws_ec2 as ec2`。
- 已经部署的资源不改 construct id，例如 `"Vpc"`：改了会删掉旧资源、新建一个。在 `build` 里直接用传进来的 stack 建资源，不再包一层 `Construct`，包一层也会改掉 id。

## 3. Names and Settings

- 资源名字写成 `deploy_config.py` 的常量，stack 引用常量，不重复写字符串。命名按 AD-27。
- CPU、内存、时间和重试次数写成文件开头的常量，注释写明单位和决策编号。

  例如：

  ```python
  # Seconds between SIGTERM and SIGKILL, the Fargate maximum: time to upload and drop the lock (step TK6)
  STOP_TIMEOUT = cdk.Duration.seconds(120)
  ```

- prod 和 dev 的差别写在 `cdk.json`，代码里不写 `if name == "prod"`。

## 4. Security

- 仓库是公开的：AWS 账号和告警邮箱从环境变量或不进 git 的本地设置读（AD-42），IBKR 的账号和密码手动放进 SSM，都不写进代码、`cdk.json` 和测试。
- 权限只给需要的角色、需要的 prefix 和动作，用 `grant_read(role, prefix)` 这类方法，不给整个 bucket 的权限。
- security group 的来源写成另一个 security group，不写 IP 段。

## 5. Data Protection

- 放数据和 image 的资源写 `removal_policy=cdk.RemovalPolicy.RETAIN`，能重新生成的资源才写 `DESTROY`。

## 6. Checks

- 每个 stack 有一个测试文件 `tests/3_unit_test/infra/test_<名称>_stack.py`，核对生成的 CloudFormation 模板，不连 AWS；`security.py`、`monitoring.py`、`cost.py` 各有一个 `test_<名称>.py`。
- 改完先运行测试和 `cdk synth`，再看 `cdk diff`。`cdk diff` 里出现 replace 或 destroy 时，先停下问用户。
