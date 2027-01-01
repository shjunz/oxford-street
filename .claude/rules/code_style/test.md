---
paths:
  - "tests/**/*.py"
---

# Test Code Style Guide

适用于 `tests/` 里的全部测试。命名、导入顺序、注释和 `# %%` 单元按 [common.md](common.md)，本文只写测试特有的规定。本文按适用范围分为 5 部分：

1. 选择测试类型
2. 共同格式
3. 单元测试
4. 集成测试
5. 端到端测试

## 1. 选择测试类型

- 按要检查的内容选类型，能用单元测试检查的，不写成集成测试或端到端测试。

| 项目 | 端到端测试 | 集成测试 | 单元测试 |
| --- | --- | --- | --- |
| 文件夹 | `1_end_to_end_test/` | `2_integration_test/` | `3_unit_test/` |
| 检查内容 | 一条命令的完整流程 | 几个模块接在一起的结果 | 一个函数或 class 的规则 |
| 运行入口 | 命令行 | 任务流程函数 | 被测函数 |
| 假的部分 | 券商、行情、S3、时间 | 券商、行情、S3、时间 | 被测函数用到的外部连接 |
| 核对内容 | 退出码、文件、发出的订单 | 运行记录、发出的订单 | 返回值、报错 |
| 数量 | 最少 | 较少 | 最多 |

## 2. 共同格式

- 测试函数按"准备 → 运行 → 核对"的顺序写，三步之间不写 `# 准备` 这类注释。

  例如：

  ```python
  def test_buys_and_sells_both_cost():
      """
      Each contract's own tick and multiplier; a sell is a cost too.
      """

      costs = execution_estimate_costs(ORDERS, PRICES, TICKS, 0.5, 2)
      assert costs["commission"].tolist() == [2.0, 0.5]
      assert costs["slippage"].tolist() == [10.0, 2.0]
  ```

- 函数名写成 `test_<情况或规则>`，读名字就知道检查什么，不写 `test_1`、`test_works`。

  例如：

  ```python
  def test_closed_market_blocks_submit(run):
  def test_reject_needs_a_reason(proposed):
  ```

- 每个测试都写 docstring，用一两句话写出必须成立的规则，不复述代码。docstring 后空一行。

  例如：

  ```python
  def test_reject_needs_a_reason(proposed):
      """
      rejected without a reason is refused and nothing is written.
      """

  ```

- 一个测试只检查一条规则。一条规则需要几个 `assert` 时，写在同一个测试里。

- 变量按内容命名，例如 `record`、`costs`、`status`，不统一叫 `result`。

- 期望值直接写出数字或文字，不用被测代码再算一遍。浮点数用 `pytest.approx` 比较。

  例如：

  ```python
  assert daily["management_fee"].iloc[-1] == pytest.approx(30.0)
  ```

- 检查报错用 `pytest.raises`，里面只放会报错的那一行，并用 `match` 写出报错信息里的关键词。

  例如：

  ```python
  with pytest.raises(ValueError, match="reason"):
      review.review(ID, "rejected", None, "qr", _at(9))
  ```

- 同一条规则的多组输入用 `@pytest.mark.parametrize`，不用 `for` 循环逐组检查：每组算一个单独的测试，一组失败时其他组照样检查。只用来准备数据的循环可以保留。

  例如：

  ```python
  @pytest.mark.parametrize("weight", [-0.01, -1e-12])
  def test_any_short_fails_without_allow_shorts(weight):
      """
      Even a tiny negative weight breaks allow_shorts: false.
      """

      assert risk_weights(pd.Series({"A": weight}), LIMITS) == ["negative weights but allow_shorts is false"]
  ```

- 测试里不用 `if` 决定检查什么，否则可能一个 `assert` 都没运行却显示通过。每种情况写成一个测试。

- 准备用的内容按用途放在以下位置：

  - 几个测试共用的固定值：写成大写常量，放在 `# Constants` 单元。
  - 几个测试共用的准备步骤：写成 `@pytest.fixture` 或以 `_` 开头的函数，放在 `# Helpers` 单元。
  - 几个文件共用的 fixture：放在所在文件夹的 `conftest.py`。
  - 三类测试共用的假连接：放在 `tests/fakes.py`。
  - 真实数据样本：放在 `tests/samples/`，只留在本地，不进 git。没有样本时用 `pytest.skip` 跳过，测试里不写真实数值。

- 测试不连网络、不用真实账户、不写仓库里的文件。文件写进 `tmp_path` 或 `data_dir`，时间写成固定值，随机数写明种子。

- 测试文件之间用相对导入，`tests/` 下的共用文件用绝对导入。

  例如：

  ```python
  from tests.fakes import FakeBroker

  from .conftest import make_strategy
  ```

- 修好一个 bug 时，加一个修复前会失败的测试。

- 测试失败时，先判断是代码错了还是规则变了。只有规则变了才改 `assert`。

## 3. 端到端测试

- 一个文件对应一条使用者会走的完整流程，例如 `test_trading_round.py`、`test_s3_round.py`。

- 从命令行进入：调用 `cli.main([...])`，或用 `subprocess` 运行 `python -m ...`，参数和使用者输入的相同。

- 只在最外层替换券商、行情、S3 和时间，不替换 `oxs` 里的计算、风控和读写。

- 先核对退出码，再核对写出的文件和发出的订单。

  例如：

  ```python
  def test_submitted_round(round_env, nightly):
      """
      With paper.enabled true, rebalance --submit --force sends every planned
      order once as a market order and records them.
      """

      round_env["set_config"](paper={"enabled": True})
      assert cli.main(["rebalance", "strategy_example", "--submit", "--force"]) == 0
      record = _record(round_env["folder"])
      assert record["status"] == "submitted" and record["mode"] == "submit"
      sent = round_env["brokers"][-1].submitted
      assert sorted(cid for cid, _ in sent) == sorted(o["client_order_id"] for o in record["orders"])
  ```

- 每条流程检查正常走完的情况，以及出错后果最严重的情况，例如重启后重复下单。其他错误情况放在单元测试或集成测试。

## 4. 集成测试

- 一个文件对应一个 workflow（或它的一段），文件名以 workflow 的缩写开头，缩写和 `9_Workflows/` 相同；检查几个 workflow 共用规则的文件不加缩写。例如 `test_rb_rebalance.py`、`test_md_data_update.py`。有命令的 workflow 都要有集成测试。

- 文件放进和 `9_Workflows/` 同名的文件夹：`1_Manual/`、`2_Local/`、`3_AWS/`；检查几个 workflow 共用规则的文件直接放在 `2_integration_test/` 下。

- 从任务流程函数开始运行，中间的模块都用真的，只替换券商、行情、S3 和时间。

- 用 fixture 准备一套能正常运行的默认情况，每个测试只写和默认不同的参数。

  例如：

  ```python
  def test_closed_market_blocks_submit(run):
      """
      A closed market blocks a --submit run.
      """

      record = run(submit=True, broker={"is_open": False})
      assert record["status"] == "blocked" and run.broker.submitted == []
  ```

- 同时核对运行记录和对外动作。会下单的流程必须核对 `broker.submitted`，被拦住时它是空的。

- 写出运行记录的流程，用 `schema_errors` 检查记录符合 schema。

  例如：

  ```python
  assert schema_errors("run-record", record) == []
  ```

- 单个函数的边界情况放在单元测试，这里只检查模块之间的连接和流程的分支。

## 5. 单元测试

- 一个代码文件对应一个测试文件，文件夹结构和 `src/oxs/` 相同，例如 `src/oxs/risk/pre_trade/weight_limits.py` 对应 `tests/3_unit_test/risk/pre_trade/test_weight_limits.py`。`infra/` 的测试放在 `tests/3_unit_test/infra/`。

- 直接调用被测函数，核对返回值或报错。

  例如：

  ```python
  def test_net_limit_with_shorts():
      """
      With shorts allowed, a net exposure above max_net still fails.
      """

      limits = {**LIMITS, "max_gross": 2.0, "max_net": 0.5, "max_weight": 1.0, "allow_shorts": True}
      assert risk_weights(pd.Series({"A": 0.4, "B": 0.4, "C": -0.4}), limits) == []
      assert risk_weights(pd.Series({"A": -0.4, "B": -0.4}), limits) == ["net -0.800 > max_net 0.5"]
  ```

- 每条规则检查以下 3 种情况，不适用的不写：

  - 正常：常见的输入得到正确结果。
  - 边界：正好等于上限、空表、`NaN`。
  - 错误：不合法的输入被拒绝。

- 输入写成能一眼看懂的小数据，只放这条规则需要的行和列。

- 只替换外部连接和时间，不替换被测函数自己的计算。

- 券商适配器的测试用这家券商自己的假连接，模拟它的字段和错误码，例如 `test_ibkr.py` 的 `FakeSocket`。
