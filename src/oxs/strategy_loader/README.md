# 策略加载（oxs.strategy_loader）

实盘交易和仿真交易共用的库：读取并校验一个策略文件夹的 `config.yaml`，导入它的 `data.py` 和 `weights.py`（RB1）。实盘交易和仿真交易都 import 这一个文件，回测接受的配置，实盘也一定接受。

本文按从业务到技术的顺序分为 5 部分，技术索引附在文末：01. Business Overview、02. Business Workflow、03. Available Resources、04. Daily Operations、05. Current Status & Roadmap。

## 01. Business Overview

Business Overview 指这个模块替谁做什么、在整个系统的哪一步。

| 项目 | 内容 |
| --- | --- |
| 业务目标 | 配置写错时，在下单和回测之前就停下；回测和实盘按同一套规则读同一份配置 |
| 适用岗位 | Ops（主）、Researcher & PM |
| 职责 | RB1 读取并校验 `config.yaml`，导入 `data.py`、`weights.py`，交给调用方 |
| 不做的事 | 不取数、不算权重、不下单；不读写 S3 |
| 什么时候运行 | 自己不运行，由 `oxs.live` 的 rebalance、performance 和 `oxs.simulation` 的 backtest、daily-sim 在开始时调用 |

### 谁负责哪个 component

下表列出本模块 C3 图上每个 component 由哪个岗位负责：负责的岗位可以直接改，别人要改先找它。改了计算规则、输出字段或函数接口，还要联系“改了找谁”里的岗位；只改内部写法不用。由 `make diagrams` 生成。

<!-- component-owners:start（make diagrams 从 workspace.dsl 生成，不要手改） -->
| C3 分组 | 状态 | 负责岗位 | 改了找谁 | component |
| --- | --- | --- | --- | --- |
| 策略加载 | 已实现 | Ops | Researcher & PM、Risk & Trader | `loader.py` |
<!-- component-owners:end -->

## 02. Business Workflow

Business Workflow 指一个策略文件夹被加载时经过的步骤。

**场景和步骤**：本 container 的代码执行 [Workflow_RB](../../../docs/3_architecture/System_architecture/C2_Container/9_Workflows/3_AWS/RB_Rebalance/Workflow_RB.svg) 的 RB1；编号和每一步的转移数据见 [workflow_registry.md](../../../docs/2_Core_Entity/Workflow_Entity/workflow_registry.md)。

![C3 策略加载](../../../docs/3_architecture/System_architecture/C3_Component/strategy-loader/C3-strategy-loader.svg)

**接口**：代码文件之间、和别的 container 之间调用哪些函数，见 [API-strategy-loader](../../../docs/3_architecture/System_architecture/C3_Component/strategy-loader/API-strategy-loader.svg)；每个函数的输入、输出和出错见 [接口目录](../../../docs/3_architecture/System_architecture/render/api/interface-catalogue.md)。

```mermaid
flowchart LR
    C["strategy/{name}/config.yaml"] --> V{必填项齐全、取值合法？}
    V -->|否| X[报错，命令不运行]
    V -->|是| I[导入 data.py、weights.py]
    I --> S[Strategy 对象]
    S --> L[实盘交易：rebalance、performance]
    S --> B[仿真交易：backtest、daily-sim]
```

## 03. Available Resources

Available Resources 指你能查的文件和模板。

| 资源 | 内容 | 位置 |
| --- | --- | --- |
| 策略配置模板 | 每个配置项的含义、取值范围 | [strategy/strategy_template/config.yaml](../../../strategy/strategy_template/config.yaml) |
| 示例策略 | 已上线 paper 账户的完整配置 | [strategy/strategy_example/](../../../strategy/strategy_example/) |
| 单元测试 | 每条校验规则的通过和报错例子 | `tests/3_unit_test/strategy_loader/test_loader.py` |

## 04. Daily Operations

Daily Operations 指配置报错时怎么处理。

| 现象 | 先查什么 |
| --- | --- |
| 命令一开始就报 `ValueError` | 报错信息写着哪一项缺了或取值不对，对照策略配置模板改 `config.yaml` |
| 回测能跑、实盘报错 | 两边用同一份校验，先确认实盘 image 里的代码和策略文件夹是不是最新的 |

## 05. Current Status & Roadmap

Current Status & Roadmap 指已经能用的功能、现在的限制和计划。

| 类别 | 内容 |
| --- | --- |
| 已实现 | 读取并校验策略配置；导入取数和算权重的代码；实盘交易、仿真交易共用一份 |
| 现有限制 | 校验券商和订单类型时 import 了 `oxs.live.brokers`，所以仿真交易仍间接依赖实盘交易的代码 |
| 计划 | 券商接口里的领域定义抽到共享包以后，不再 import `oxs.live`（[草案](../../../docs/8_Project_Management/Draft/llx/broker_adapter_and_ledger.md)） |

## 技术索引

### C4 代码图

![C4 策略加载](../../../docs/3_architecture/System_architecture/C4_Code/C4-strategy-loader.svg)

### 运行

没有自己的命令。调用方式是 `from oxs.strategy_loader.loader import load_strategy`，`load_strategy("strategy_example")` 返回一个 `Strategy`。

### 规则

- **策略文件夹**：`loader.STRATEGY_ROOT` 是仓库根目录下的 `strategy/`，测试用 monkeypatch 改这个值。
- **必填项**：`config.yaml` 的必填项见 [loader.py](loader.py) 的 `REQUIRED_CONFIG`、`REQUIRED_PAPER`、`REQUIRED_LIMITS`；drawdown、costs、attribution 三个可选块不填就不启用，填了就按各自的键校验。
- **只有一份**：实盘交易和仿真交易都 import 这一个文件，不要在别的包里再放副本。
