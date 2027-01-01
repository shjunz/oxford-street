---
paths:
  - "docs/5_CICD/**/*.md"
---

# Work Record Style Guide

适用于 `docs/5_CICD/` 的待办和完成记录，读者是全组。用词和表格按 [common.md](common.md)。

## 1. 格式的来源

- 固定格式只写在 `docs/5_CICD/README.md` 第 3 节，改文件前先读它，本文不重复：

| 文件 | 格式 |
| --- | --- |
| `<岗位>/next_update.md` | 第 3.1 节的结构，第 3.2 节的改动格式 |
| `<岗位>/history/YYYY_MM_DD_<英文短名>.md` | 第 3.3 节 |

- 改了格式就改 README 第 3 节，并运行 `make role-diagram`，它会检查 `next_update.md`。

## 2. 图

- `docs/5_CICD/README.md` 直接显示发布流程图 `ci-cd-overview.svg`，用一张表列出每个岗位的 `code.svg` 和 `data.svg` 链接。贡献图 `contribution-overview.svg` 放链接。
- `next_update.md` 和 `history/` 不直接显示图；改动涉及某张图时放链接。

## 3. 写法

- 一件事只出现在一个文件里，放在负责结果的岗位。
- "为什么改"写现在怎样、改完以后怎样，不写代码细节，让其他岗位也能看懂。
- 验收标准写成能判断对错的条件，不写"优化""完善"。
- 步骤写成能单独合并的 PR。要用户或其他人动手的事，写明谁来做。
- 状态按实际情况写：代码合并了但还没部署，就不写成上线。
- `history/` 里的文件做完以后不改内容，旧路径和旧名字也保留。
- 人只写 `roles.csv` 里的简称，不写真实姓名、邮箱、分成比例和金额。
