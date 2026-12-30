# T2 Architecture 测试架构

C4 图讲程序怎么分，D4 图讲数据怎么流，这里的两张图讲 `tests/` 里的测试覆盖了哪些程序和步骤。分两层：

| 层 | 图 | 回答什么 | 文件 |
|---|---|---|---|
| T1 | 测试覆盖图 | 每个 C4 container 有哪些测试？ | [svg](T1_coverage/T1-test-coverage-map.svg) · [源](T1_coverage/T1-test-coverage-map.puml) |
| T2 | 测试追溯矩阵 | 每个业务步骤由哪些测试检查？哪些步骤没有测试？ | [svg](T2_traceability/T2-test-traceability-matrix.svg) · [源](T2_traceability/T2-test-traceability-matrix.puml) |

## T1 测试覆盖图

![T1 测试覆盖图](T1_coverage/T1-test-coverage-map.svg)

## T2 测试追溯矩阵

![T2 测试追溯矩阵](T2_traceability/T2-test-traceability-matrix.svg)

## 编号

- **步骤编号**（LC1、RB5 这类）：和 任务流程图、D4 图是同一套编号、同一个含义，文字直接取自 [workflow_registry.md](../../2_Core_Entity/Workflow_Entity/workflow_registry.md) 的转移数据。
- **实体（例如 STR-3）**：和 D4 图相同，哪一步写、读取自 [data_registry.md R6](../../2_Core_Entity/Data_Entity/data_registry.md#r6-追溯矩阵)。
- **测试组 T-01、T-02…**：一个功能的测试合成一组，两张图用同一个编号。
- **test 1–N**：pytest 用例按测试组的顺序连续编号，一个参数化测试的每组参数算一个。加了测试，后面的编号会顺延。

图说明的是哪些功能有测试，不是代码行覆盖率。

- **doctest**：`src/` 里函数 docstring 的 `Examples`（`>>>` 开头的行和它下面的结果）也是测试。`pyproject.toml` 的 pytest 配置加了 `--doctest-modules`，在仓库根目录运行 `pytest` 时和 `tests/` 里的测试一起运行。doctest 不算进 test 1–N，两张图也不画。

## 重新生成

加、删测试后，在仓库根目录运行 `make test-diagrams`。它自动数用例、重排编号、生成两张图。

新加测试文件或代码文件时，先把它写进 [test-diagrams.py](render/test-diagrams.py) 的 `GROUPS`（属于哪一组、测哪个 container、检查哪几步），漏写会报错。两个 `.puml` 是生成的，不要手改。
