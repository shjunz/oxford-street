# tests：自动测试

全部测试都离线运行：IB Gateway、券商和 S3 用假的代替，文件写在临时文件夹。

## 测试总览

![T0 测试总览](../docs/3_architecture/Test_architecture/T0_overview/T0-test-overview.svg)

每个测试文件测什么、检查什么、哪些地方没有测到，见[测试架构](../docs/3_architecture/Test_architecture/README.md)：编号从大到小，T1 是端到端测试，按场景分；T2 是集成测试，按 workflow 分；T3 是单元测试，每个 container 一张图。

## 文件夹

| 位置 | 内容 |
| --- | --- |
| `1_end_to_end_test/` | 端到端测试：像使用者一样从命令行开始，几个 workflow 连着跑，按场景分文件 |
| `2_integration_test/` | 集成测试：一个 workflow 里的几个 container 一起跑，按 workflow 在哪里运行分成 `1_Manual/`、`2_Local/`、`3_AWS/`，文件名以 workflow 的缩写开头，例如 `3_AWS/test_rb_rebalance.py` |
| `3_unit_test/` | 单元测试，文件夹结构和 `src/oxs/` 相同，一个代码文件对应一个 `test_*.py` |
| `fakes.py` | 假的 IB Gateway、券商、Amazon Bedrock 和美联储新闻目录，价格是编的 |
| `samples/ibkr/` | 真实 IBKR 数据，只留在本地、不进 git；没有时用它的测试自动跳过，准备方法见它的 README |
| `example_fund.py` | 单元测试和集成测试共用的示例基金 |
| `conftest.py` | 共用的临时数据文件夹和内存里的 S3 |
| `schema_check.py` | 按 JSON Schema 检查记录 |

文件夹名以数字开头，Python 不能写 `from tests.3_unit_test… import`。测试文件之间要互相导入时用相对导入，例如 `from .conftest import make_strategy`；导入 `tests/` 下的共用文件照常写 `from tests.fakes import FakeBroker`。

## 运行

```bash
uv run pytest                          # 全部：tests/ 里的测试和 src/ 里的 doctest
uv run pytest src/oxs/live/workflow/workflow_rb.py   # 一个文件的 doctest
uv run pytest tests/3_unit_test/etl      # 一个文件夹
make test-diagrams                     # 加、删、改名测试后更新测试架构的图
```
