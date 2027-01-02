---
paths:
  - "docs/3_architecture/**/*.md"
---

# Architecture Document Style Guide

适用于 `docs/3_architecture/` 的文档，读者是 Ops 和写代码的人。用词和表格按 [common.md](common.md)。

## 1. 结构

- 开头依次写：本文件讲什么、不讲什么以及去哪里看、分为哪几节。
- 总览 README 只讲跨级别或跨 domain 的内容，单个 domain 的内容写进它自己的文件夹。
- 每个 Infra domain 的 README 先写设计，最后一节是"资源"。
- 总览 README 的最后一节写修改和重新生成：先改哪个文件，再运行哪个 `make` 命令。

## 2. 图和文字

- 图回答"怎么连在一起"，文字写图上看不出的原因、规则和限制，不逐个复述图上的方框。
- 每张图写明它回答什么问题，并给出图和源文件的链接。
- 总览 README 直接显示总览图：C1、C2、D1、I0、T0、T1、T2。Infra domain 的 README 直接显示本 domain 的全部 I 图，每张放在讲它的那一节。`C2_Container/README.md` 直接显示 C2_Container_Dataflow 和 Workflow_overview，`System_architecture/render/api/README.md` 直接显示 C2_Container_API。D2–D4、T3、每个任务的 C2、Workflow、API 图和每个 container 的 API 图在清单里放链接。
- 图和文字里的步骤、实体、决策编号和登记表相同，不另起编号。

## 3. 用词

- AWS 和软件架构的专有名词写英文原文，例如 security group、ECS task、container、stack，不翻译成中文。
- 资源名、命令、文件名和字段名写在反引号里。

## 4. 决策和未定的事

- 每个决策写编号、决定了什么、为什么、满足哪条非功能需求。编号 `AD-…` 给出后不改，也不重复使用。
- 正文用到决策时写编号，例如"versioning 开启（AD-11）"，不重复写原因。
- 还没决定的事写"未定义"或"待定"，给编号 `PD-…`，不写成已经决定。
- 写清是已部署、只有代码还是计划，不把计划写成现状。

## 5. 生成的内容

- `resources` 标记之间的资源表由 `make infra-resources` 生成，不手改。`.svg` 从源文件生成，不手改。
