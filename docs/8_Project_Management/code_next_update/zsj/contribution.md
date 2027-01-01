# zsj 的代码和部署贡献

本文记下 zsj 做完的代码和部署，一条需求一行，用来算得分。算法见 [项目管理](../../README.md) 第 4 节。

| 改动 | 需求编号 | 阶段 | 占比 | 做了什么 | 证据 |
| --- | --- | --- | --- | --- | --- |
| 2026-12-30 起点 | FR-DATA-006 | 代码 | 5% | 期货行情采集与公有 gold | git blame：`src/oxs/etl/extraction/market/ibkr/extract_ibkr.py`，加上 `unify.py`、`paths.py` |
| 2026-12-30 起点 | FR-RES-001 | 代码 | 65% | 因子构造与前向收益 | git blame：`src/oxs/research/factor/operators.py` |
| 2026-12-30 起点 | FR-RES-002 | 代码 | 75% | 横截面因子评价 | git blame：`src/oxs/research/eval/cs/metrics.py` |
| 2026-12-30 起点 | FR-RES-006 | 代码 | 100% | 因子库与因子卡片（已做完的部分） | git blame：`src/oxs/factor/factor_library.md` |
| 仓库与协作管理 | FR-INFRA-008 | 代码 | 1% | 最早的仓库和说明 | git blame：`.claude/rules/`、`.github/`、`CLAUDE.md`、`README.md`、`Makefile`、`docs/5_CICD/`、`docs/8_Project_Management/`（llx 6,522 行，zsj 37 行） |
