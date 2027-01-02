# 测试架构图按 `tests/` 的文件夹重画

| 项目 | 内容 |
| --- | --- |
| 完成日期 | 2027-01-01 |
| 需求编号 | 无 |
| 上线 | commit e5185f7；不用部署 |

## 1. 做了什么

### 想法

- **谁做**：llx
- **状态**：做完
- **为什么改**：以前的 T1、T2 按 container 和业务步骤排，图上没有测试文件名。改完以后，看图就知道 `tests/` 里每个文件测什么、检查什么

### 草案

- **谁做**：llx
- **状态**：做完
- **范围和接口**：改 `docs/3_architecture/Test_architecture/`、引用它的文档和脚本，以及 3 个集成测试的文件名；不改测试内容
- **待决定**：无。2027-01-01 llx 定了：编号和 C4 一样从大到小，T1 和 `1_end_to_end_test/` 是端到端测试，T3 和 `3_unit_test/` 是单元测试；单元测试每个 container 一张图，集成测试按 workflow 分，端到端测试按场景分；取消按业务步骤查测试的矩阵，只在 README 留"没有测到什么"的表
- **验收标准**：`tests/` 的每个测试文件都在图上出现一次；新增文件没写说明时 `make test-diagrams` 报错；仓库里没有指向旧图的链接

### 代码

- **谁做**：llx
- **状态**：做完
- **步骤**：
  1. T0 总览、T1、T2、T3 共 13 张和"没有测到什么"的表，都由 [test-diagrams.py](../../../../3_architecture/Test_architecture/render/test-diagrams.py) 生成
  2. 3 个集成测试改名：`test_md_data_update.py`、`test_rb_rebalance.py`、`test_rb_strategy_data.py`
  3. 改了引用旧图和旧文件名的文档、规则和脚本，删除了 `T1_coverage/` 和 `T2_traceability/`

### 部署

- **谁做**：llx
- **状态**：不需要；不改运行的代码
