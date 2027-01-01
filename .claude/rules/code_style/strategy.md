---
paths:
  - "strategy/**/*.py"
  - "strategy/**/*.yaml"
---

# Strategy Code Style Guide

适用于 `strategy/` 里的策略文件夹和 `deployments.yaml`。Python 的命名、导入、docstring 和注释按 [common.md](common.md)，本文只写策略特有的规定。

## 1. Files

- 新策略从复制 `strategy/strategy_template/` 开始，文件夹名用小写字母和下划线。每个策略文件夹有以下文件：

| 内容 | 文件 |
| --- | --- |
| 策略卡片 | `README.md` |
| 全部设置和参数 | `config.yaml` |
| 读取数据 | `data.py` |
| 目标权重和限价 | `weights.py` |

- `strategy_template` 只放空白模板，填好的例子放在 `strategy_example`。
- 策略文件夹不保存行情数据。`records/` 由程序写，不手改。

## 2. config.yaml

- 每个块上方用中文注释写清含义、取值范围和读取它的文件，字段的注释写在同一行右边。

  例如：

  ```yaml
  # 回看长度：每次计算信号要往前读取多少个交易日的数据
  # 取值范围：正整数，= weights.py 用到的最长窗口 + 余量
  # 读取文件：oxs/live/workflow/workflow_rb.py（决定 data.py 的下载起点）
  lookback_sessions:
  ```

- `weights.py` 用到的每个参数都写进 `params`，每个参数一行，注释写清含义、单位和取值范围。
- `params` 只按 IS 的结果选，不按 OOS 改。
- 新增字段时，同时改 `strategy_template`、`strategy_example` 和 `src/oxs/strategy_loader/loader.py` 的校验。
- 账户 ID、密码和 token 不写进 `config.yaml`。

## 3. data.py

- 公开函数只有 `fetch(config, start, end)`，函数名和参数不改，返回模板 docstring 里规定的格式。
- 只从公有 gold 读数据，缺的数据用 `oxs.etl` 的函数下载，不自己写下载代码，也不在策略文件夹里存副本。
- 没有数据时抛出 `ValueError`，不返回空表。

## 4. weights.py

- 公开函数是 `compute(data, params)`；`paper.order_type` 是 `limit` 时再加 `limit_prices(data, params)`，不是时删掉它。函数名和参数不改。
- `compute` 按 4 步写，每步一行编号注释，变量名沿用模板。

  例如：

  ```python
  # 1. Signal: momentum from t-lookback to t-skip
  signal = close.shift(params["skip"]) / close.shift(params["lookback"]) - 1

  # 2. Eligible: keep the signal only where the product has a price at t
  eligible_signal = signal.where(close.notna())

  # 3. Select: True for the top_n products by eligible_signal each session
  selected_asset = eligible_signal.rank(axis=1, ascending=False, method="first") <= params["top_n"]

  # 4. Weights: equal weight on selected_asset, gross in total, 0 for the rest
  selected_asset_rebalance_weights = selected_asset.div(selected_asset.sum(axis=1), axis=0) * params["gross"]
  ```

- 第 t 行只用到第 t 个交易日为止的数据，不用 `shift(-1)` 这类读取以后数据的写法。
- 返回的权重和 `data` 的 index 相同，没有仓位写 0，不留 `NaN`。
- 只做计算：不读写文件、不连外部服务、不下单，策略参数都从 `params` 读，不在代码里写死。
- 风控上限写在 `config.yaml` 的 `paper.limits`，由 `oxs.risk` 检查，`weights.py` 不重复写。

## 5. deployments.yaml

- 用 `python -m oxs.live deployment {create,activate,pause,resume,stop,close}` 修改，不手改状态。
