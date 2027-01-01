# tests/samples/ibkr：真实 IBKR 数据样本

这个文件夹放真实的 IBKR 数据，用来检查数据清洗代码和假行情 `FakeIB`（`tests/fakes.py`）是否符合真实情况。仓库是公开的，所以 git 里只有这份 README，数据由每个人在自己电脑上下载。

没有数据时，用到它的 4 个测试自动跳过，CI 里也是这样。改了 `FakeIB`、IBKR 下载或清洗代码以后，要在本地准备好数据再跑一次。

## 1. 准备数据

1. 登录 IB Gateway 的 paper 账户，在本机填好这个账户的 `IBKR_<账户名>_*` 连接设置。不要设置 `OXS_S3_BUCKET`，否则数据会写进 S3。
2. 在仓库根目录下载 MES 和 ES 的数据，`data/providers/ibkr/bronze/` 里已经有就跳过这一步：

   ```bash
   uv run python -m oxs.etl.workflow.workflow_md --account <账户名> --products MES:CME,ES:CME --start 2024-01-01
   ```

3. 把下载的文件复制到这里：

   ```bash
   for d in CONTRACT_DETAILS CONTFUT TRADES ADJUSTED_LAST; do
     cp -R "data/providers/ibkr/bronze/$d" tests/samples/ibkr/
   done
   ```

## 2. 运行测试

```bash
uv run pytest -rs tests/3_unit_test/etl/transform/market/ibkr/test_transform_ibkr.py
```

`-rs` 会列出跳过的测试和原因。结果里没有 skipped，才说明真实数据的测试都跑了。

## 3. 测试失败时改哪里

| 失败的测试 | 说明什么 | 先看哪里 |
| --- | --- | --- |
| `test_fake_gateway_files_have_the_columns_of_real_ones` | 假行情的字段和真实的不同 | `tests/fakes.py` 的 `FakeIB` |
| `test_real_days_without_volume_are_kept` | 清洗时丢了或改了真实的行 | `transform_ibkr.py` 的 `clean_bars` |
| `test_real_adjusted_close_equals_the_trade_close` | 调整后收盘价和成交收盘价不同 | 下载的原始文件 |
| `test_real_prices_are_on_the_tick_of_their_contract` | 价格不在最小变动价位上 | 下载的原始文件 |

真实数据出现新的情况时，把这种情况加进 `FakeIB`，数值用编的。真实价格不写进代码、测试和 PR。
