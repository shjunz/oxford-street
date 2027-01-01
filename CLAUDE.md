# Oxford Street：给 Claude Code 的说明

本文件给 Claude Code 写代码时用。本文按项目规则和代码图谱分为 2 部分：

1. 项目规则
2. GitNexus 代码图谱

## 1. 项目规则

项目规则指 `.claude/rules/` 里的规则，每次会话自动加载，和下面 GitNexus 的要求同时适用：

- **文档同步**（`architecture-docs.md`）：改 `src/`、`strategy/`、`infra/`、`tests/` 前先读对应的文档，改完按 `docs/` 的文件夹顺序（需求 → 核心登记 → 架构 → 运行结果 → CI/CD → 基金记录 → 项目管理）逐个检查和更新，重新生成图；`docs/7_presentation/` 只在用户明确要求时更新。
- **项目管理**（`Project_Management.md`）：想法、草案、待办和贡献放在 `docs/8_Project_Management/` 的哪里、归谁、什么格式；归谁按 git 历史或正在对话的人，不按岗位。
- **代码风格**（`code_style/`）：`common.md` 是全部 Python 代码共用的命名、导入、docstring、注释和 `# %%` 单元；`src.md`、`strategy.md`、`infra.md`、`test.md` 是对应文件夹特有的规定，处理那个文件夹的文件时才加载。
- **文档风格**（`doc_style/`）：`common.md` 是全部中文文档共用的结构、用词和表格；`module.md`（模块 README）、`strategy_card.md`（策略卡片）、`registry.md`（需求和登记表）、`architecture.md`（架构）、`work_record.md`（CI/CD 和项目管理）、`fund_report.md`（基金）是各类文档的固定格式，处理那类文档时才加载。

## 2. GitNexus 代码图谱

GitNexus 代码图谱指 `.gitnexus/` 里的索引，记下每个函数、类、文件之间的调用和导入，用来在改代码前查影响范围、找执行流程。使用规则如下：

- **改代码前**：先用 `impact` 查要改的函数被谁调用、属于哪些流程，再读架构文档确认它在哪个 container、对应哪个步骤。
- **找代码**：问"X 怎么工作"时先用 `query` 和 `context`，图谱查不到（结果为空或 `UNKNOWN`）再用文本搜索。
- **提交前**：用 `detect_changes` 核对这次改动影响到的符号和流程。
- **索引过期**：提交或合并后运行 `make gitnexus` 重建索引。索引不进 git（`.gitnexus/.gitignore`），也不进 Docker image（`.dockerignore`），新 clone 的仓库先运行一次 `make gitnexus`。

下面两行 HTML 注释标记之间的内容由 `gitnexus analyze` 生成，重新生成时会被覆盖，不要手改。

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **oxford-street** (2712 symbols, 5169 relationships, 220 execution flows).

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only` from the project root — it auto-selects an available runner. No `.gitnexus/run.cjs` yet? Bootstrap with `npx`, `bunx`, or `pnpm dlx` — e.g. `bunx gitnexus@latest analyze` (npm 11 npx crash; #1939).

## Always Do

- **MUST run impact before editing.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers, processes, and risk. Never substitute grep for graph analysis.
- **MUST analyze graph changes before committing.** Use `detect_changes({scope: "all"})` (MCP) or `node .gitnexus/run.cjs detect-changes --scope all --repo .` (CLI fallback). `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review: `detect_changes({scope: "compare", base_ref: "main"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "main" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

## Never Do

- NEVER edit a function, class, or method before MCP/CLI impact analysis.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` which understands the call graph.
- NEVER commit before MCP/CLI graph change analysis.

## Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/oxford-street/context` | Codebase overview, check index freshness |
| `gitnexus://repo/oxford-street/clusters` | All functional areas |
| `gitnexus://repo/oxford-street/processes` | All execution flows |
| `gitnexus://repo/oxford-street/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
