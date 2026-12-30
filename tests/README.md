# tests：自动测试

全部测试都离线运行：IB Gateway、券商和 S3 用假的代替，文件写在临时文件夹。

## T1 测试覆盖图

![T1 测试覆盖图](../docs/3_architecture/Test_architecture/T1_coverage/T1-test-coverage-map.svg)

## T2 测试追溯矩阵

![T2 测试追溯矩阵](../docs/3_architecture/Test_architecture/T2_traceability/T2-test-traceability-matrix.svg)

图上的步骤编号（LC1、RB5 这类）和 任务流程图、D4 图相同，编号规则见 [docs/3_architecture/Test_architecture](../docs/3_architecture/Test_architecture/README.md)。

## 文件夹

| 位置 | 内容 |
| --- | --- |
| `unit_test/` | 单元测试，文件夹结构和 `src/oxs/` 相同，一个代码文件对应一个 `test_*.py` |
| `integration_test/` | 集成测试：几个模块一起跑，例如一次调仓、下载到 gold |
| `functional_test/` | 端到端测试：像使用者一样从命令行跑完整流程 |
| `fakes.py` | 假的 IB Gateway 和券商，价格是编的 |
| `conftest.py` | 共用的临时数据文件夹和内存里的 S3 |
| `schema_check.py` | 按 JSON Schema 检查记录 |

## 运行

```bash
uv run pytest                          # 全部：tests/ 里的测试和 src/ 里的 doctest
uv run pytest src/oxs/live/workflow/workflow_rb.py   # 一个文件的 doctest
uv run pytest tests/unit_test/etl      # 一个文件夹
make test-diagrams                     # 加、删测试后更新上面两张图
```
