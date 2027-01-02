---
paths:
  - "docs/5_CICD/**/*.md"
  - "docs/8_Project_Management/**/*.md"
---

# Work Record Style Guide

适用于 `docs/5_CICD/` 和 `docs/8_Project_Management/`，读者是全组。流程、归属和固定格式只写在 [Project_Management.md](../Project_Management.md)，用词和表格按 [common.md](common.md)，本文只写这两个文件夹特有的写法。

## 1. 图

- `docs/5_CICD/README.md` 直接显示发布流程图 `ci-cd-overview.svg`，用一张表列出每个岗位的 `code.svg` 和 `data.svg` 链接。贡献图 `contribution-overview.svg` 在 `docs/8_Project_Management/`，放链接。
- 想法、草案、`next_update.md` 和 `archive/` 不直接显示图；改动涉及某张图时放链接。

## 2. 写法

- "为什么改"写现在怎样、改完以后怎样，不写代码细节，让其他人也能看懂。
- 草案写给还不了解这件事的人讨论：先写清楚选哪种做法、为什么，再写细节。
- 验收标准写成能判断对错的条件，不写"优化""完善"。
- 步骤写成能单独合并的 PR。要用户或其他人动手的事，写明谁来做。
- 状态按实际情况写：代码合并了但还没部署，就不写成上线。
- `archive/` 里的文件做完以后不改内容，旧路径和旧名字也保留。
- 人只写 `roles.csv` 里的简称，不写真实姓名、邮箱、分成比例和金额。
