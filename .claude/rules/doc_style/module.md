---
paths:
  - "src/**/README.md"
  - "strategy/README.md"
  - "infra/README.md"
---

# Module README Style Guide

适用于 `src/oxs/` 各模块、`strategy/` 和 `infra/` 的 README，读者是用到这个模块的各个岗位。用词和表格按 [common.md](common.md)。

## 1. 开头

- 标题写成 `# <中文名>（<代码名>）`，例如 `# Pre-trade 风控（oxs.risk.pre_trade）`。
- 标题下用一两句话写这个模块做什么，再写一句说明本文按从业务到技术的顺序分为 5 部分，技术索引附在文末。

## 2. 固定章节

- 章节的名字、编号和顺序固定，每节第一句写成"<章节名> 指……"：

| 章节 | 回答的问题 |
| --- | --- |
| `## 01. Business Overview` | 替谁做什么，在整个系统的哪一步 |
| `## 02. Business Workflow` | 按什么步骤和规则做 |
| `## 03. Available Resources` | 有哪些数据、报告和工具，怎么拿到 |
| `## 04. Daily Operations` | 每天看什么，异常怎么查，能改什么 |
| `## 05. Current Status & Roadmap` | 做到哪一步，有什么限制和计划 |
| `## 技术索引` | 代码图、命令、规则、文件和测试 |

- **01. Business Overview**：用"项目、内容"两列的表，依次写业务目标、适用岗位、职责、不做的事、什么时候运行。
- **02. Business Workflow**：步骤写登记表里的编号，例如 RB9；计算规则写公式，复杂的加一个数值示例，并注明是示例数字。
- **图**：02 节直接显示本模块的 C3 图，技术索引直接显示 C4 图；相关的 Workflow 图和本模块的接口图（`API-…`）放链接。`infra/README.md` 没有 C3、C4 图，02 节显示 I0 总览图。
- **05. Current Status & Roadmap**：只写概况，具体待办写在 `docs/8_Project_Management/`，这里放链接。

## 3. 写法

- 前 5 节写给不看代码的人，函数名和文件名只在读者要用到时写。代码细节放进技术索引。
- "谁负责哪个 component"一节里 `component-owners` 标记之间的表由 `make diagrams` 生成，不手改。

## 4. 子文件夹的短 README

- 只用来分组或属于上级模块的文件夹，例如 `src/oxs/risk/`、`src/oxs/research/eval/`，不用第 2 节的固定章节。README 只写它是什么、有哪些内容、去哪里看完整说明。
