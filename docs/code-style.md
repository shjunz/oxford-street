---
paths:
  - "**/*.py"
---

# Code Style Guide

## 1. Names

- 常量按大写命名，单词之间用下划线连接。

  例如：

  ```python
  DATA_DIR = Path(__file__).resolve().parents[3] / "data"
  SORT_KEYS = ["ticker", "date"]
  ```

- 函数、变量和模块按小写命名，单词之间用下划线连接。

  例如：

  ```python
  from oxs.simulation.sample_split import split_segments
  ```

- 类和异常按大驼峰命名。

  例如：

  ```python
  class OrderRecord:
      ...

  raise FileExistsError(path)
  ```

## 2. Imports

- 导入写在 `# Imports` 单元里，按标准库、第三方库、本地模块的顺序分成三组，组与组之间空一行。每组内先写 `import x`，再写 `from x import y`，两类各自按模块名的字母顺序排列。

  例如：

  ```python
  # %%
  # Imports
  import json
  from dataclasses import asdict
  from datetime import datetime, timedelta
  from zoneinfo import ZoneInfo

  import pandas as pd

  from oxs.live.brokers import make_broker
  from oxs.strategy_loader.loader import load_strategy
  ```

- 特殊格式的导入按以下规定写：

  - 通用缩写：用 `as` 改成业界通用的缩写。

    例如：

    ```python
    import numpy as np
    import pandas as pd
    ```

  - 避开名字冲突：和已有的名字重名时，用 `as` 改名。

    例如：

    ```python
    import time as clock_time
    from datetime import datetime, time
    ```

## 3. Docstrings

- 模块摘要写在文件开头，开头和结尾的 `"""` 各自单独占一行，摘要行写成 `<文件名> - <摘要>.`。摘要内容保持简短，描述本模块，名词短语或动词开头都可以，动词开头的用祈使句。`__init__.py` 不用写。

  例如：

  ```python
  """
  extract_ibkr.py - Download IBKR futures contract details and bars into the bronze layer.
  """
  ```

- 函数摘要写在 `def` 下一行，开头和结尾的 `"""` 各自单独占一行，摘要行写成一句清楚准确的话，名词短语或动词开头都可以，动词开头的用祈使句。
  例如：

  ```python
  def rank_ic(signal, fwd_ret):
      """
      Spearman correlation between signal and forward return.
      ...
      """

  def build_instruments(details):
      """
      Build the instrument tables from IBKR contract details.
      ...
      """
  ```

- `pd.DataFrame` 写成 `<值>. Index = <index>, Columns = <columns>.`。宽表和长表都要写全 Index 和 Columns，`Columns =` 后的多项只用逗号连接。

  例如：

  ```python
  def pivot_close(prices):
      """
      ...
      Parameters
      ----------
      prices : pd.DataFrame
          Prices. Index = row number, Columns = ticker, date, close.

      Returns
      -------
      wide : pd.DataFrame
          Close prices. Index = date, Columns = ticker.
      """
  ```

- `pd.Series` 写成 `<值> per <index>.`，和长表逐行对齐的写成 `<值> per row.`。

  例如：

  ```python
  def rank_ic(signal, fwd_ret):
      """
      ...
      Returns
      -------
      rankic : pd.Series
          Rank IC per timestamp.
      ...
      """

  def map_date_timestamps(dates, calendar):
      """
      ...
      Returns
      -------
      timestamps : pd.Series
          UTC close timestamp per row.
      ...
      """
  ```

- `bool` 结果写成 `True if <condition>.`，开关参数写成 `True to <action>.`。

  例如：

  ```python
  def u_shape_check(buckets):
      """
      ...
      Returns
      -------
      u_shape_flag : bool
          True if the factor is U-shaped or inverted U-shaped.
      ...
      """

  def download_table(table, path, /, columns=None, overwrite=False, **filters):
      """
      ...
      Parameters
      ----------
      ...
      overwrite : bool
          True to replace an existing file at `path`.
      ...
      """
  ```

- 抛出异常里每种异常类型占一行，条件写成 `If <condition>.`。

  例如：

  ```python
  def pivot_close(prices):
      """
      ...
      Raises
      ------
      ValueError
          If a column is missing.
          If (ticker, date) is not unique.
      """
  ```

## 4. Comments

- 注释写代码做了什么，简洁清晰即可。

  例如：

  ```python
  # Stop if the file already exists
  if path.exists() and not overwrite:
      raise FileExistsError(path)
  ```

- 注释和它的代码之间不空行。

  例如：

  ```python
  # Create the parent directories if they don't exist
  path.parent.mkdir(parents=True, exist_ok=True)
  ```

## 5. Cells

- 单元里只有一块代码时，`# %%` 下一行写一句注释，直接写代码。

  例如：

  ```python
  # %%
  # Contract details download
  def download_contracts(ib, symbol, exchange, download_date=None):
      ...
  ```

- 单元里有多块代码时，`# %%` 下一行先写标题，空行后再在每块代码上方各写一行注释。

  例如：

  ```python
  # %%
  # Bronze Path

  # File-name text of a single filter value: dates as YYYYMMDD
  def _scalar(value):
      ...

  # File-name text of a filter: a range as start-end, a list joined by commas
  def _filter_token(value):
      ...
  ```

## 6. Functions

- 函数写成 `def <函数名>(<参数>):`，下面紧接 docstring，参数和返回值的类型写在 docstring 的 Parameters 和 Returns 里。

  例如：

  ```python
  def pivot_close(prices):
      """
      ...
      Parameters
      ----------
      prices : pd.DataFrame
          Prices. Index = row number, Columns = ticker, date, close.

      Returns
      -------
      wide : pd.DataFrame
          Close prices. Index = date, Columns = ticker.
      """
  ```

- 特殊格式的函数按以下规定写：

  - 接口类（`typing.Protocol`）的方法：所有参数和返回值都写类型注解，没有返回值的写 `-> None`，完整的 docstring 写在实现这个接口的类里。

  例如：

  ```python
  class Broker(Protocol):
      ...
      def positions(self) -> dict[str, int]:
          """
          Shares held per symbol, negative for shorts.
          """

      def cancel_all(self) -> None:
          """
          Cancel every open order in the account.
          """
  ```

## 7. Paradigms

- 代码按用途选写法：一串步骤写成函数，只算结果的写成纯函数，一包字段写成 dataclass，要换实现的写成接口加 class，要记住状态的写成 class。

  - 一串步骤：一个命令写成一个函数，按步骤从上往下调用其他函数。

    例如：

    ```python
    def run_backtest(name, now=None):
        s = load_strategy(name)
        data = s.data.fetch(config, start, last)
        frame = s.weights.compute(data, params)
        bt = simulate(data, frame, s.config["rebalance"]["days"], order_type, limits, costs)
        ...
    ```

  - 只算结果：只根据参数算出返回值，不读写文件、不连外部服务、不改参数；读写和外部调用放在调用它的函数里。

    例如：

    ```python
    def execution_plan_orders(targets, contracts, positions, held, prices, capital, min_order_notional,
                              strategy, round_key):
        """
        Whole-contract orders that move the positions to the target weights.
        ...
        """
    ```

  - 一包字段：几个总是一起传的字段写成 `@dataclass(frozen=True)`，不写成 dict。

    例如：

    ```python
    @dataclass(frozen=True)
    class OrderIntent:
        ...
    ```

  - 要换实现：接口写成 `typing.Protocol`，每种实现写成一个 class，调用方只依赖接口。

    例如：

    ```python
    class Broker(Protocol):
        ...

    class IBKRBroker:
        ...
    ```

  - 要记住状态：跨多次调用要记住的连接、累计值、对话历史放进 class 的属性，不在函数之间来回传。

    例如：

    ```python
    # LLM calls of one run under the daily cost limit
    class Llm:
        ...
    ```

- 一个 class 只有一个方法、也不存状态时，改成函数；几个函数总是一起传同样几个参数时，改成 dataclass 或 class。

## 8. Package Files

- 每个包都有 `README.md` 和 `__init__.py`。`__init__.py` 开头的 docstring 列出包里的文件和各自做什么；给别的包用的函数在这里导入，并写进 `__all__`。

  例如：

  ```python
  '''
  oxs.simulation - Simulated trading of a strategy's target weights on historical
  data, the counterpart of oxs.live. ...

  Files:
      __main__.py             command line
      workflow/workflow_bt.py run_backtest           Workflow_BT: one run: gold -> weights -> backtest -> records/
      ...
  '''

  from oxs.simulation.simulation_engine import simulate

  __all__ = ["simulate", ...]
  ```

- 能直接运行的包（C3 的 container 标为 Python CLI）还有任务流程文件，有命令行的包再加一个 `__main__.py`：

  - 任务流程文件：一个任务一个文件，命名为 `workflow_<任务缩写>.py`，任务缩写是 `docs/3_architecture/System_architecture/C2_Container/` 里这个任务的 Workflow 图的缩写，小写。文件里每个命令一个公开函数，按 Workflow 图的步骤调用本包的其他文件和 library；模块 docstring 列出每个命令和它的步骤。包里只有一个任务时，文件放在包的根目录；有几个任务时，放进 `workflow/` 文件夹。几个任务共用的函数放在包根目录的单独文件里，不放进任何一个任务流程文件。

    各包的任务流程文件如下：

    | 包 | 任务流程文件 | Workflow 图 |
    | --- | --- | --- |
    | `oxs.agent_hypothesis` | `workflow_hy.py` | Workflow_HY |
    | `oxs.fund` | `workflow_fs.py` | Workflow_FS |
    | `oxs.simulation` | `workflow/workflow_bt.py`、`workflow/workflow_ds.py` | Workflow_BT、Workflow_DS |
    | `oxs.live` | `workflow/workflow_rb.py`、`workflow/workflow_pf.py` | Workflow_RB、Workflow_PF |
    | `oxs.etl` | `workflow/workflow_md.py`、`workflow/workflow_fn.py` | Workflow_MD、Workflow_FN |

    例如：

    ```python
    '''
    workflow_bt.py - One backtest run, started by hand by the Quant Developer:
    python -m oxs.simulation backtest STRATEGY.

    oxs.live never calls this module. The run
        1. loads the strategy (load_strategy accepts only paper.mode: paper)
        ...
    '''
    ```

  - `__main__.py`：命令行入口。用 `argparse` 定义子命令，按子命令调用任务流程文件的函数，不写业务步骤；读写文件的命令用 `oxs.runtime.task` 的 `run_task` 包起来，只读的命令用 `run_read_only` 包起来；文件结尾调用 `sys.exit(main())`。包里没有 `__main__.py` 时（数据ETL），任务流程文件自己写 `main()` 和 `if __name__ == "__main__":`，运行方式是 `python -m oxs.etl.workflow.workflow_md`。

    例如：

    ```python
    if args.command == "backtest":
        return workflow_bt.run_backtest(args.strategy)

    return run_task(lambda: workflow_ds.run_daily_sim(args.strategy, session=args.session),
                    " ".join(["python -m oxs.simulation", *argv]), strategy=args.strategy)


    if __name__ == "__main__":
        sys.exit(main())
    ```

- Library 包（C3 的 container 标为 Library）只有功能文件，不写 `__main__.py` 和 `workflow_*.py`。
