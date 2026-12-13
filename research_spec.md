  # Research Spec

**版本**：v0.2

**日期**：2026-10-15

**描述**：本文档作为我们量化因子策略研究流程的通用说明书，它按模块说明每个环节研究的规则与方法。表述不绑定具体市场，适用于股票与 FICC（固定收益、外汇、大宗商品）。

M 代表研究模块（module）。

> 写作约定：
> - **表格**：属性统一、每格一个短语、用于查找和对照的信息，如资产类别与数据、样本分区及用途

> - **分点**：带条件、步骤或原因的规则与方法

> - **编号列表**：有先后顺序的步骤，如模型训练

> - **段落**：只讲一件事、前后逻辑连贯的定义或说明，如各节开头的定义

> - **标点**：列表项末尾不加句号，段落末尾加句号。

---
## M0. 研究框架
本文档是研究方法的说明书，按模块列出各环节可选用的方法，不规定唯一流程。开始一项研究时，先明确研究问题，再在各模块中选用合适的方法，并另建文档记录所选方法与参数。文中的编号表示有先后顺序的步骤，分点表示相互并列的方法，研究时可按需从中挑选。

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>模块</th>
         <th nowrap>名称</th>
         <th nowrap>小节</th>
         <th nowrap>子小节</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap rowspan="3"><a href="#m1-数据etl">M1</a></td>
         <td nowrap rowspan="3"><a href="#m1-数据etl">数据ETL</a></td>
         <td nowrap><a href="#m11-数据提取">M1.1 数据提取</a></td>
         <td nowrap><a href="#m111-资产分类">M1.1.1 资产分类</a><br><a href="#m112-数据入库">M1.1.2 数据入库</a><br><a href="#m113-存储结构">M1.1.3 存储结构</a></td>
      </tr>
      <tr>
         <td nowrap><a href="#m12-数据变换">M1.2 数据变换</a></td>
         <td nowrap><a href="#m121-标识符">M1.2.1 标识符</a><br><a href="#m122-格式统一">M1.2.2 格式统一</a><br><a href="#m123-存储结构">M1.2.3 存储结构</a></td>
      </tr>
      <tr>
         <td nowrap><a href="#m13-数据加载">M1.3 数据加载</a></td>
         <td nowrap><a href="#m131-存储格式">M1.3.1 存储格式</a><br><a href="#m132-存储结构">M1.3.2 存储结构</a></td>
      </tr>
      <tr>
         <td nowrap rowspan="2"><a href="#m2-因子库">M2</a></td>
         <td nowrap rowspan="2"><a href="#m2-因子库">因子库</a></td>
         <td nowrap><a href="#m21-因子分类">M2.1 因子分类</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m22-因子构建">M2.2 因子构建</a></td>
         <td nowrap><a href="#m221-算子定义">M2.2.1 算子定义</a><br><a href="#m222-因子入库">M2.2.2 因子入库</a></td>
      </tr>
      <tr>
         <td nowrap rowspan="3"><a href="#m3-研究样本">M3</a></td>
         <td nowrap rowspan="3"><a href="#m3-研究样本">研究样本</a></td>
         <td nowrap><a href="#m31-资产集">M3.1 资产集</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m32-未来收益率">M3.2 未来收益率</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m33-样本划分">M3.3 样本划分</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="2"><a href="#m4-因子研究与评价">M4</a></td>
         <td nowrap rowspan="2"><a href="#m4-因子研究与评价">因子研究与评价</a></td>
         <td nowrap><a href="#m41-截面">M4.1 截面</a></td>
         <td nowrap><a href="#m411-因子值">M4.1.1 因子值</a><br><a href="#m412-因子预处理">M4.1.2 因子预处理</a><br><a href="#m413-调仓频率">M4.1.3 调仓频率</a><br><a href="#m414-样本内分组">M4.1.4 样本内分组</a><br><a href="#m415-因子评价指标">M4.1.5 因子评价指标</a><br><a href="#m416-因子综合评分">M4.1.6 因子综合评分</a><br><a href="#m417-因子选择">M4.1.7 因子选择</a></td>
      </tr>
      <tr>
         <td nowrap><a href="#m42-时序">M4.2 时序</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="2"><a href="#m5-信号合成">M5</a></td>
         <td nowrap rowspan="2"><a href="#m5-信号合成">信号合成</a></td>
         <td nowrap><a href="#m51-截面">M5.1 截面</a></td>
         <td nowrap><a href="#m511-因子值标准化">M5.1.1 因子值标准化</a><br><a href="#m512-未来收益率调整">M5.1.2 未来收益率调整</a><br><a href="#m513-模型选择">M5.1.3 模型选择</a><br><a href="#m514-数据处理">M5.1.4 数据处理</a><br><a href="#m515-模型训练">M5.1.5 模型训练</a><br><a href="#m516-模型检验">M5.1.6 模型检验</a><br><a href="#m517-滚动训练">M5.1.7 滚动训练</a></td>
      </tr>
      <tr>
         <td nowrap><a href="#m52-时序">M5.2 时序</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="2"><a href="#m6-风险与成本">M6</a></td>
         <td nowrap rowspan="2"><a href="#m6-风险与成本">风险与成本</a></td>
         <td nowrap><a href="#m61-风险模型">M6.1 风险模型</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m62-成本模型">M6.2 成本模型</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="3"><a href="#m7-组合构建">M7</a></td>
         <td nowrap rowspan="3"><a href="#m7-组合构建">组合构建</a></td>
         <td nowrap><a href="#m71-权重构建">M7.1 权重构建</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m72-组合约束">M7.2 组合约束</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m73-调仓规则">M7.3 调仓规则</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="4"><a href="#m8-回测与执行">M8</a></td>
         <td nowrap rowspan="4"><a href="#m8-回测与执行">回测与执行</a></td>
         <td nowrap><a href="#m81-执行假设">M8.1 执行假设</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m82-绩效评价">M8.2 绩效评价</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m83-绩效归因">M8.3 绩效归因</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m84-稳健性检验">M8.4 稳健性检验</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap rowspan="3"><a href="#m9-实盘模拟">M9</a></td>
         <td nowrap rowspan="3"><a href="#m9-实盘模拟">实盘模拟</a></td>
         <td nowrap><a href="#m91-模拟交易">M9.1 模拟交易</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m92-监控指标">M9.2 监控指标</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m93-停用条件">M9.3 停用条件</a></td>
         <td nowrap>—</td>
      </tr>
      <tr>
         <td nowrap><a href="#m10-已知局限和待解决问题">M10</a></td>
         <td nowrap><a href="#m10-已知局限和待解决问题">已知局限和待解决问题</a></td>
         <td nowrap>—</td>
         <td nowrap>—</td>
      </tr>
   </tbody>
</table>
</div>

---

## M1. 数据ETL

本节按 ETL 流程分为三部分：
<a href="#m11-数据提取">M1.1</a> 定义原始数据的提取方式；
<a href="#m12-数据变换">M1.2</a> 定义原始数据的变换流程；
<a href="#m13-数据加载">M1.3</a> 定义清洗数据的加载方式。

数据按 ETL 流程的阶段分为三层，保存在 `data/` 下：
- **bronze**：原始数据，未做任何变换
- **silver**：中间数据，已完成部分变换
- **gold**：清洗数据，已完成全部变换

三层数据都不提交到 GitHub。

### M1.1 数据提取

数据提取指通过网页下载或 API 从数据源获取原始数据，不做任何修改，原样保存到 bronze 层。

#### M1.1.1 资产分类

每个数据集按两级归类，一级为资产类别，二级为工具类型，各类别的代码如下：

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>一级资产类别</th>
         <th nowrap>代码</th>
         <th nowrap>二级工具类型</th>
         <th nowrap>代码</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap rowspan="2">股票</td>
         <td nowrap rowspan="2"><code>EQ</code></td>
         <td nowrap>现货</td>
         <td nowrap><code>spot</code></td>
      </tr>
      <tr>
         <td nowrap>衍生品</td>
         <td nowrap><code>derivative</code></td>
      </tr>
      <tr>
         <td nowrap rowspan="2">固定收益</td>
         <td nowrap rowspan="2"><code>FI</code></td>
         <td nowrap>现货</td>
         <td nowrap><code>spot</code></td>
      </tr>
      <tr>
         <td nowrap>衍生品</td>
         <td nowrap><code>derivative</code></td>
      </tr>
      <tr>
         <td nowrap rowspan="2">外汇</td>
         <td nowrap rowspan="2"><code>FX</code></td>
         <td nowrap>现货</td>
         <td nowrap><code>spot</code></td>
      </tr>
      <tr>
         <td nowrap>衍生品</td>
         <td nowrap><code>derivative</code></td>
      </tr>
      <tr>
         <td nowrap>大宗商品</td>
         <td nowrap><code>CM</code></td>
         <td nowrap>衍生品</td>
         <td nowrap><code>derivative</code></td>
      </tr>
   </tbody>
</table>
</div>

#### M1.1.2 数据入库

每个数据集在 `data/data_library.md` 中登记一张数据卡片，卡片包含该数据集的元数据：
- **数据源**：数据所属的数据源
- **产品**：数据所属的数据源产品
- **一级资产类别**：数据所属的资产类别
- **二级工具类型**：数据所属的工具类型
- **获取方式**：网页下载或 API
- **数据字段**：每行数据包含的列名
- **数据频率**：每行数据对应的时间周期
- **发布时间**：每行数据实际能拿到的最早时间点

#### M1.1.3 存储结构

原始数据按数据源的产品和数据集分目录，每次下载存为一个文件。下载日期放在文件名最前面，同一个数据集的文件按名称排序即按下载日期排序：

`data/bronze/{source}_{product}/{dataset}/{download_date}_{filters}{suffix}`

路径示例：
- `data/bronze/sharadar_equity_prices/SEP/20261029_ALL.zip`
- `data/bronze/sharadar_fund_prices/SFP/20261101_date=20240101-_ticker=QQQ,SPY.zip`

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>数据信息</th>
         <th nowrap>字段</th>
         <th nowrap>格式</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap>数据源名称</td>
         <td nowrap><code>source</code></td>
         <td nowrap>英文小写</td>
      </tr>
      <tr>
         <td nowrap>数据源中的产品</td>
         <td nowrap><code>product</code></td>
         <td nowrap>英文小写，单词用下划线连接</td>
      </tr>
      <tr>
         <td nowrap>数据集名称</td>
         <td nowrap><code>dataset</code></td>
         <td nowrap>与数据源一致</td>
      </tr>
      <tr>
         <td nowrap>下载日期</td>
         <td nowrap><code>download_date</code></td>
         <td nowrap><code>YYYYMMDD</code></td>
      </tr>
      <tr>
         <td nowrap>下载条件</td>
         <td nowrap><code>filters</code></td>
         <td>
            下载整个数据集时为 <code>ALL</code><br>
            过滤条件、所选列各写成 <code>列名=取值</code>，列之间用 <code>_</code> 连接<br>
            多个取值用 <code>,</code> 连接<br>
            日期写成 <code>YYYYMMDD</code>，范围写成 <code>起点-终点</code>，任一端可以为空
         </td>
      </tr>
      <tr>
         <td nowrap>数据源返回的文件格式</td>
         <td nowrap><code>suffix</code></td>
         <td nowrap>与数据源一致</td>
      </tr>
   </tbody>
</table>
</div>

每个数据文件旁有一个同名的 `.json`，记录完整的下载参数，包括数据下载时间。

### M1.2 数据变换

数据变换指用同一套流程处理各类原始数据，得到清洗数据，过程中产生的中间数据若有需要，保存在 silver 层。

#### M1.2.1 标识符

原始数据的每一行加上标识符 `instrument_id`，取数据源给每个标的（instrument）的永久编号。标识符不随交易代码（symbol）变化，跨日期识别标的时一律用标识符。

#### M1.2.2 格式统一

各数据源的原始数据转换成相同的格式，各资产类别的标准列名如下：
- **股票**

  <div style="overflow-x: auto;">
  <table>
     <thead>
        <tr>
           <th nowrap>数据</th>
           <th nowrap>标准列名</th>
           <th nowrap>备注</th>
        </tr>
     </thead>
     <tbody>
        <tr>
           <td nowrap>标识符</td>
           <td nowrap><code>instrument_id</code></td>
           <td nowrap>数据源永久编号</td>
        </tr>
        <tr>
           <td nowrap>时间</td>
           <td nowrap><code>timestamp</code></td>
           <td nowrap>UTC 收盘时间</td>
        </tr>
        <tr>
           <td nowrap>开盘价</td>
           <td nowrap><code>open</code></td>
           <td nowrap>拆股复权</td>
        </tr>
        <tr>
           <td nowrap>最高价</td>
           <td nowrap><code>high</code></td>
           <td nowrap>拆股复权</td>
        </tr>
        <tr>
           <td nowrap>最低价</td>
           <td nowrap><code>low</code></td>
           <td nowrap>拆股复权</td>
        </tr>
        <tr>
           <td nowrap>收盘价</td>
           <td nowrap><code>close</code></td>
           <td nowrap>拆股复权</td>
        </tr>
        <tr>
           <td nowrap>原收盘价</td>
           <td nowrap><code>close_raw</code></td>
           <td nowrap>不复权</td>
        </tr>
        <tr>
           <td nowrap>复权收盘价</td>
           <td nowrap><code>close_adj</code></td>
           <td nowrap>拆股、分红、分拆复权</td>
        </tr>
        <tr>
           <td nowrap>成交量</td>
           <td nowrap><code>volume</code></td>
           <td nowrap>拆股复权</td>
        </tr>
     </tbody>
  </table>
  </div>

原始列名按映射表 `src/oxs/etl/provider/sharadar/metadata/field_map.csv` 转换成标准列名。

#### M1.2.3 存储结构

### M1.3 数据加载

数据加载指把清洗数据按统一的目录、命名和格式保存到 gold 层。

#### M1.3.1 存储格式

清洗数据以 Parquet 格式保存。Parquet 是一种列式存储的文件格式，同一列的数据连续存放，有以下特点：
- **按列读取**：只读需要的列，读取更快
- **压缩存储**：同一列数据类型相同，压缩后文件小
- **保留类型**：日期、数值等类型随文件保存，读取后无需转换

#### M1.3.2 存储结构

清洗数据按资产类别、工具类型和数据频率分目录，每次清洗存为一个文件。清洗日期放在文件名最后，同一个数据集的文件按名称排序即按清洗日期排序：

`data/gold/{asset_class}/{category}/{frequency}/{source}_{dataset}_{clean_date}.parquet`

路径示例：
- `data/gold/EQ/spot/daily/sharadar_SEP_20261116.parquet`

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>数据信息</th>
         <th nowrap>字段</th>
         <th nowrap>格式</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap>一级资产类别</td>
         <td nowrap><code>asset_class</code></td>
         <td nowrap>资产代码</td>
      </tr>
      <tr>
         <td nowrap>二级工具类型</td>
         <td nowrap><code>category</code></td>
         <td nowrap>类型代码</td>
      </tr>
      <tr>
         <td nowrap>数据频率</td>
         <td nowrap><code>frequency</code></td>
         <td nowrap>全小写</td>
      </tr>
      <tr>
         <td nowrap>数据源名称</td>
         <td nowrap><code>source</code></td>
         <td nowrap>全小写</td>
      </tr>
      <tr>
         <td nowrap>数据集名称</td>
         <td nowrap><code>dataset</code></td>
         <td nowrap>与数据源一致</td>
      </tr>
      <tr>
         <td nowrap>清洗日期</td>
         <td nowrap><code>clean_date</code></td>
         <td nowrap><code>YYYYMMDD</code></td>
      </tr>
   </tbody>
</table>
</div>

每个数据文件旁有一个同名的 `.json`，记录数据的起止日期和清洗用到的原始数据文件。

---

## M2. 因子库

本节按因子入库的流程分为两部分：
<a href="#m21-因子分类">M2.1</a> 定义因子的分类与编号；
<a href="#m22-因子构建">M2.2</a> 定义因子的构建与入库。

### M2.1 因子分类

因子分类指按因子主题给因子归类和编号。每条因子按主题归类，各主题的代码如下：

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>因子主题</th>
         <th nowrap>代码</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap>动量</td>
         <td nowrap><code>MOM</code></td>
      </tr>
      <tr>
         <td nowrap>反转</td>
         <td nowrap><code>REV</code></td>
      </tr>
      <tr>
         <td nowrap>规模</td>
         <td nowrap><code>SIZ</code></td>
      </tr>
      <tr>
         <td nowrap>价值</td>
         <td nowrap><code>VAL</code></td>
      </tr>
      <tr>
         <td nowrap>成长</td>
         <td nowrap><code>GRO</code></td>
      </tr>
      <tr>
         <td nowrap>质量</td>
         <td nowrap><code>QUA</code></td>
      </tr>
      <tr>
         <td nowrap>持有收益</td>
         <td nowrap><code>CAR</code></td>
      </tr>
      <tr>
         <td nowrap>流动性</td>
         <td nowrap><code>LIQ</code></td>
      </tr>
      <tr>
         <td nowrap>波动率</td>
         <td nowrap><code>VOL</code></td>
      </tr>
      <tr>
         <td nowrap>期限结构</td>
         <td nowrap><code>TRM</code></td>
      </tr>
      <tr>
         <td nowrap>信用</td>
         <td nowrap><code>CRD</code></td>
      </tr>
      <tr>
         <td nowrap>宏观</td>
         <td nowrap><code>MAC</code></td>
      </tr>
      <tr>
         <td nowrap>情绪</td>
         <td nowrap><code>SEN</code></td>
      </tr>
   </tbody>
</table>
</div>

因子编号为 `{主题代码}_{三位序号}`，记为 `factor_id`。

### M2.2 因子构建

因子构建指用算子写出因子的计算公式，并把因子的卡片和代码保存到因子库。

#### M2.2.1 算子定义

因子的计算公式沿用 WorldQuant 的算子写法，算子分为三类：
- **截面算子**：在每个时间点上，对全部标的一起计算
- **时序算子**：在每个标的上，对过去 `d` 根 bar 一起计算（`d` 包含当前 bar）
- **逐元素算子**：对每一行单独计算

各算子的含义如下：

<div style="overflow-x: auto;">
<table>
   <thead>
      <tr>
         <th nowrap>类别</th>
         <th nowrap>含义</th>
         <th nowrap>算子</th>
      </tr>
   </thead>
   <tbody>
      <tr>
         <td nowrap rowspan="7">时序</td>
         <td nowrap>过去第 <code>d</code> 根 bar 的值</td>
         <td nowrap><code>delay(x, d)</code></td>
      </tr>
      <tr>
         <td nowrap>过去 <code>d</code> 根 bar 的最小值</td>
         <td nowrap><code>ts_min(x, d)</code></td>
      </tr>
      <tr>
         <td nowrap>过去 <code>d</code> 根 bar 的均值</td>
         <td nowrap><code>ts_mean(x, d)</code></td>
      </tr>
      <tr>
         <td nowrap>过去 <code>d</code> 根 bar 中最大值距当前的 bar 数，最大值在当前 bar 时为 0，并列时取最近的一根</td>
         <td nowrap><code>ts_argmax(x, d)</code></td>
      </tr>
      <tr>
         <td nowrap>过去 <code>d</code> 根 bar 中最小值距当前的 bar 数，最小值在当前 bar 时为 0，并列时取最近的一根</td>
         <td nowrap><code>ts_argmin(x, d)</code></td>
      </tr>
      <tr>
         <td nowrap>过去 <code>d</code> 根 bar 中 <code>x</code> 与 <code>y</code> 的 Spearman 秩相关系数</td>
         <td nowrap><code>ts_spearman(x, y, d)</code></td>
      </tr>
      <tr>
         <td nowrap>每根 bar 增加 <code>c</code> 的计数</td>
         <td nowrap><code>ts_step(c)</code></td>
      </tr>
      <tr>
         <td nowrap rowspan="4">逐元素</td>
         <td nowrap>自然对数</td>
         <td nowrap><code>log(x)</code></td>
      </tr>
      <tr>
         <td nowrap>两者中的较大值</td>
         <td nowrap><code>max(x, y)</code></td>
      </tr>
      <tr>
         <td nowrap>条件 <code>c</code> 成立取 <code>x</code>，否则取 <code>y</code></td>
         <td nowrap><code>c ? x : y</code></td>
      </tr>
      <tr>
         <td nowrap>两个条件同时成立</td>
         <td nowrap><code>a &amp;&amp; b</code></td>
      </tr>
   </tbody>
</table>
</div>

#### M2.2.2 因子入库

每条因子在 `factor/factor_library.md` 中登记一张因子卡片，卡片包含该因子的元数据：
- **因子编号**：按主题代码和序号生成的编号
- **适用用途**：因子可用于截面、时序或两者
- **计算公式**：因子值的计算方式
- **经济逻辑**：因子能预测收益的原因
- **预期方向**：因子值与未来收益率的预期关系
- **所用数据**：计算用到的标准列
- **参数**：计算公式中的参数
- **来源文献**：计算公式的出处
- **负责人**：维护该因子的人

每条因子一个代码文件，保存在 `factor/code/{factor_id}.py`。

---

## M3. 研究样本

本节按研究样本的组成分为三部分：
<a href="#m31-资产集">M3.1</a> 定义研究的标的范围；
<a href="#m32-未来收益率">M3.2</a> 定义预测对象未来收益率；
<a href="#m33-样本划分">M3.3</a> 定义研究的时间范围。

### M3.1 资产集

资产集指每个时间点参与研究的标的集合，从清洗数据中按筛选条件选出。可选的筛选条件如下：
- **证券类型**：按标的的证券类型筛选
- **上市场所**：按标的上市的交易所筛选
- **价格**：按标的的价格筛选
- **波动**：按标的的日均振幅筛选
- **流动性**：按标的的日均成交额筛选

### M3.2 未来收益率

未来收益率指标的从第 t 个时间点收盘到第 t + `h` 个时间点收盘的收益率，即 `close_adj(t + h) / close_adj(t) − 1`，是因子评价、信号合成与回测共同的预测对象，期限 `h` 由使用它的模块设定。这一口径假设在第 t 个时间点收盘即可成交，衡量的是预测能力的理论上限。可选的调整方式如下：
- **超额收益**：未来收益率减去基准同期的收益率，基准由使用它的模块设定
- **波动率调整**：未来收益率乘以 `σ_tgt` / σ，得到按目标波动率配仓时的收益率；`σ_tgt` 为设定的目标波动率，σ 为只用第 t 个时间点及之前长度为 `L_σ` 的窗口估计的历史波动率，两者换算到同一时间尺度

### M3.3 样本划分

样本划分指把清洗数据按时间先后分成样本内和样本外两部分，各部分的用途如下：
- **In-Sample (IS)**：评价和筛选因子；训练信号合成模型时，再按时间先后分成两段：
    - **Training**：训练模型
    - **Validation**：选择超参数，确定模型
- **Out-of-Sample (OOS)**：检验因子和模型

相邻两段之间用 Embargo 隔开，Embargo 内的数据不参与评价。划分遵守以下规则：
- **Embargo 长度**：不短于最长的未来收益率期限，使前一段的未来收益率不会用到后一段的数据
- **回看历史**：不受分区限制，使后一段的因子值可以用到前一段的历史数据
- **存储方式**：只记录各部分的起止日期，数据本身不拆开存储
- **OOS 使用**：OOS 的结果只做报告，不用于筛选因子或调整模型

```mermaid
gantt
    title 样本划分示例
    dateFormat YYYY-MM
    axisFormat %Y
    tickInterval 1year

    %% Embargo 的任务名为零宽空格，条内不显示文字
    section IS
    Evaluation              :eval, 2010-01, 2021-09
    section Embargo
    ​                       :crit, emb, 2021-09, 2022-01
    section OOS
    Test                    :test, 2022-01, 2026-01
```

---

## M4. 因子研究与评价

本节按因子的用途分为两部分：
<a href="#m41-截面">M4.1</a> 定义截面用途的研究与评价方法；
<a href="#m42-时序">M4.2</a> 定义时序用途的研究与评价方法。

### M4.1 截面

截面研究指在每根 bar 上比较资产集内各 symbol 的因子值，检验因子值越高的 symbol，未来收益率是否也越高，即因子能否给 symbol 排序。

#### M4.1.1 因子值

因子值是因子库中因子公式在某个 `(timestamp, symbol)` 上的输出，由因子代码读取清洗数据算出。计算按清洗数据本身的频率进行，回看窗口按该频率定义，并注明对应的时间长度；所需历史不足时，因子值标为 NaN。

#### M4.1.2 因子预处理

因子值进入评价前，按因子特性选择以下预处理步骤：
1. **因子描述统计**：每个时间点的截面上，统计有效 symbol 数、因子值的均值、标准差、最小值、25% / 50% / 75% 分位数、最大值、峰度、偏度
2. **分布调整**：
   - **对数调整**：取值跨越多个数量级、明显右偏的因子，对因子值取自然对数
3. **异常值修正**：
   - **均值标准差法**：每个时间点的截面上，将偏离均值超过 3 倍标准差的值拉回到均值 ± 3 倍标准差
   - **中位数法**：每个时间点的截面上，将偏离中位数超过 3 倍 MAD 的值拉回到中位数 ± 3 × MAD，MAD 为各值与中位数之差的绝对值的中位数，乘以 1.4826 后与标准差可比
   - **固定比率法**：每个时间点的截面上，将高于 1 − `θ_win` 分位数或低于 `θ_win` 分位数的值，分别拉回到这两个分位数
4. **空缺值处理**：
   - **覆盖率**：每个时间点的截面上，因子值缺失的 symbol 默认不填补，有效 symbol 数占资产集全部 symbol 数的比例低于 `θ_cov` 时，该时间点不计入后续评价指标；通过筛选的调仓日个数记为 `T`
   - **有效数量**：每个时间点的截面上，因子值缺失的 symbol 默认不填补，有效 symbol 数低于 `N_min` 时，该时间点不计入后续评价指标；通过筛选的调仓日个数记为 `T`
   - **历史数据插值**：对每个 symbol，用最近一次的有效值向前填充缺失的因子值，最多填充 `N_fill` 个时间点，超过仍缺失则保持 NaN
5. **因子中性化**：每个时间点的截面上，以因子值为因变量、需要剔除的暴露为自变量做多元线性回归，取残差作为中性化后的因子值，需要剔除的暴露按资产类别选择

#### M4.1.3 调仓频率

调仓频率记为 `Δ`，决定多久取一次因子值。每个调仓日取一次因子值，相邻两个调仓日之间为一个调仓期。未来收益率按 M3.2 计算，期限 `h` 取一个调仓期，各项评价指标也以调仓期为单位计算。

#### M4.1.4 样本内分组

评价指标可以在样本内的全部调仓日上计算，也可以把样本内分组后在每组上分别计算，以检验因子在不同场景下的表现是否稳定。可选的分组方式如下：
- **按期分组**：把 IS 按日历分成互不重叠的若干长度为 `L_seg` 的段，段数记为 `P`，在每段上分别计算评价指标
- **按市值分组**：每个调仓日的截面上，按市值把资产集分成 `G_cap` 组，在每组内分别计算评价指标
- **按行业分组**：每个调仓日的截面上，按行业把资产集分组，组数记为 `G_ind`，在每组内分别计算评价指标；symbol 数过少的行业可合并或剔除

#### M4.1.5 因子评价指标

因子值预处理完成后，可以选用以下指标评价因子。

**通用规则**

计算评价指标时，可按需选用以下规则：
- **显著性检验**：按指标序列的特点选用调整方法
    - **自相关调整**：
        - **Newey-West HAC**：按 Newey-West (1994) 的方法，由序列自身的自相关结构自动选择滞后阶数
- **多空收益序列**：第 t 个调仓日按因子值分层，top 组和 bottom 组各占一半资金，按第 t 个调仓日收盘价建仓、第 t+1 个调仓日收盘价平仓，不做缩尾
- **年化**：按每年的调仓期数换算

**评价指标**

指标按计算顺序分为三类：
1. **主指标**：
   - **Rank IC**：
     - **计算方式**：每个调仓日的截面上，计算因子值与未来收益率的 Spearman 相关性
     - **目的**：衡量因子值排序对未来收益率排序的预测能力
     - **汇总**：Rank IC 均值、信息比率（Rank IC 均值 ÷ Rank IC 标准差，以下简称 IC IR）、滞后阶数、t 值、p 值、95% 置信区间、IC 胜率（Rank IC 正值占比）、偏度、Pearson 峰度
     - **范围**：样本内、样本内分组
   - **分层价差**：
     - **计算方式**：每个调仓日的截面上，先对未来收益率做比例为 `θ_win` 的双侧缩尾，再按因子值分为 `K` 组，bucket 1 最低，bucket `K` 最高，计算每组未来收益率的均值；多空价差为一半资金做多 top 组、一半做空 bottom 组的组合收益率，即 (top − bottom) / 2
     - **目的**：衡量按因子分组做多空能获得多大的收益差
     - **汇总**：top-bottom 多空价差均值、滞后阶数、t 值
     - **范围**：样本内、样本内分组
   - **Fama-MacBeth 回归**：
     - **计算方式**：每个调仓日的截面上，先对因子值做 z-score，再以未来收益率为因变量、因子值为自变量做一元线性回归，回归系数即该调仓期的因子收益率；对因子收益率序列做 t 检验
     - **目的**：衡量因子值每高 1 个标准差，未来收益率平均高多少
     - **汇总**：因子收益率均值、滞后阶数、t 值
     - **范围**：样本内
2. **方向判断**：
   - **反向检验**：
     - **计算方式**：计算 Rank IC 均值与多空价差均值，两者同时为负时判为反向
     - **目的**：识别因子值与未来收益率负相关的因子
     - **汇总**：判为反向的因子编号，这些因子不进入后续指标计算，单独分析
     - **范围**：样本内
   - **U 形检验**：
     - **计算方式**：计算各组未来收益率的均值，bucket 1 与 bucket `K` 都高于中间各组均值的平均时判为 U 形，都低于时判为倒 U 形；`K` 小于 3 时跳过
     - **目的**：识别因子值与未来收益率不单调的因子
     - **汇总**：判为 U 形或倒 U 形的因子编号，这些因子不进入后续指标计算，单独分析
     - **范围**：样本内
3. **副指标**：
- **IC 衰减**：
   - **计算方式**：在第 t 根 bar 的横截面上，计算因子值与 r(k) 的 Rank IC，记为 IC(k)，IC(0) 即主指标里的 Rank IC，r(k) 为第 t+k 根 bar 收盘到第 t+k+1 根 bar 收盘的增量收益率，k = 0, 1, …, `H`；再按 IC(k) = IC(0)×e^(−λk) 对各 k 的 Rank IC 均值做非线性最小二乘拟合，拟合 λ，半衰期为 ln(2)/λ 根 bar，λ ≤ 0 时记半衰期为无穷大
   - **目的**：衡量因子的预测力能撑多久
   - **汇总**：各 k 的 Rank IC 均值、λ、半衰期
   - **范围**：样本内

- **分层条件在险价值（CVaR）**：
   - **计算方式**：每根 bar 的横截面上计算未缩尾的多空价差，取在全部 bar 中最差的 `θ_CVaR` 比例求平均
   - **目的**：衡量最坏情况下平均亏多少，补充分层价差因缩尾而忽略的极端值
   - **汇总**：CVaR
   - **范围**：样本内

- **分层换手率**：
   - **计算方式**：每根 bar 的横截面上，统计 top 和 bottom bucket 里本根 bar 新进入、而上一根 bar 不在该 bucket 里的 symbol 数，占本根 bar 该 bucket symbol 数的比例
   - **目的**：衡量按因子调仓的频繁程度，作为交易成本的代理；换手既包含因子排名变化导致的部分，也包含 symbol 掉出资产集或数据缺失导致的部分，两者不做区分
   - **汇总**：top 和 bottom 各自的换手率均值，两者再取平均作为该因子的分层换手率
   - **范围**：样本内

- **分层净值**：
   - **计算方式**：把得到的多空价差序列复利成累计净值
   - **目的**：展示多空组合随时间的累计表现
   - **汇总**：top-bottom 净值序列
   - **范围**：样本内

- **分层夏普率**：
   - **计算方式**：对得到的多空价差序列计算均值与标准差之比，再乘以 √(每年 bar 数) 年化，每年 bar 数按主日历计算
   - **目的**：衡量多空组合承担单位风险获得的收益
   - **汇总**：top-bottom 夏普率
   - **范围**：样本内

- **分层最大回撤**：
   - **计算方式**：把得到的多空价差序列复利成净值曲线，对这条净值曲线计算最大回撤
   - **目的**：衡量多空组合历史上从高点到低点的最大亏损
   - **汇总**：top-bottom 最大回撤
   - **范围**：样本内

- **因子风险画像**：
   - **计算方式**：把多空价差序列按风险因子数据的频率复利聚合后，对该资产类别的共同风险因子做多元时间序列回归；风险因子集合按资产类别指定，例如：
     - 股票：美股 Fama & French (2015) 五因子加动量因子；A 股 Liu, Stambaugh & Yuan (2019) 的中国因子模型
   - **目的**：衡量因子的收益有多少来自已知风险因子的暴露，alpha 是扣除这些暴露后因子独有的部分；公开的风险因子数据可能覆盖不到整个 IS，回归只在两者重叠的区间上做；如需覆盖整个 IS，可按原文方法用本项目的数据自行构建
   - **汇总**：各风险因子的 β、Newey-West 标准误及 t 值、alpha 及其 t 值、调整后的 R²
   - **范围**：样本内

#### M4.1.6 因子综合评分
我们先对候选因子做初步筛选，再将通过筛选的因子的各项属性汇总为一个综合评分，用于排序，步骤如下：
1. **初筛**：
   - **显著性**：
      - **计算方式**：在 样本内，以下一根 bar 未来收益率判断，若 IC IR、Rank IC t 值、分层价差 t 值、因子风险画像 alpha t 值四者中有一项低于对应门槛 `IR_min`、`t_IC`、`t_spread`、`t_alpha`，或有效样本量 `T` 低于 `T_min`，直接剔除，不进入后续步骤。门槛依据情况而定，候选因子越多，门槛应相应提高
      - **目的**：剔除统计上不显著或效应过弱的因子，只让通过筛选的因子参与评分。判断只用样本内全部调仓日，不用按期数据，防止多次独立假设检验带来的假阳率升高

2. **属性计算**：
   - **稳定预测性**：
      - **计算方式**：在 IS 按期切分内，各段每个因子单独算下一根 bar 未来收益率的 Rank IC 均值，得到 `P` 个值，计算 S = 平均数 ÷（标准差 ÷ √P）
      - **目的**：同时衡量这个因子在各历史时段的效应大小与方向一致性，各段效应越大、越一致，S 值越高

   - **尾部风险**：
      - **计算方式**：在 样本内，用分层 CVaR 衡量，CVaR 越大越好
      - **目的**：衡量这个因子在极端行情下的下行风险有多大

   - **半衰期**：
      - **计算方式**：在 样本内，取 IC 衰减得到的半衰期，转成全部候选因子间的百分位排名；半衰期为无穷大的因子排名并列最优
      - **目的**：衡量这个因子的预测力能撑多久，半衰期越长，越不容易因为实际调仓被延迟而失效

   - **偏离度**：
      - **计算方式**：在 样本内，用 Rank IC 序列的偏度和峰度算一个惩罚值 D = max(−偏度, 0) × 峰度，即偏度为负时惩罚值等于偏度的绝对值乘以峰度，偏度为零或为正时惩罚值为 0，转成全部候选因子间的反向百分位排名
      - **目的**：衡量这个因子的预测关系会不会偶尔剧烈反转，只有负偏才说明存在反向失灵的风险

   - **可交易性**：
      - **计算方式**：在 样本内，把分层价差转成全部候选因子间的百分位排名，分层换手率转成全部候选因子间的反向百分位排名，两者取几何平均
      - **目的**：衡量实际交易这个因子的净摩擦成本有多大，价差大、换手率低的因子排名靠前

   - **风险暴露**：
      - **计算方式**：在 IS 内风险因子数据可得的区间上，将因子风险画像回归的 R²，转成全部候选因子间的反向百分位排名
      - **目的**：衡量这个因子的收益有多少是自己独有的，而不是已知风险因子暴露的另一种包装

3. **属性合成**：稳定预测性与尾部风险各自做 z-score 标准化；半衰期、偏离度、可交易性、风险暴露这四个属性已有的百分位排名，按排名 ÷（候选因子数 + 1）转成 (0, 1) 区间内的百分位，再各自用标准正态分布反函数（probit function）映射成同一尺度
   - **质量分**：稳定预测性、半衰期、偏离度算术平均
   - **交易分**：可交易性
   - **风险分**：尾部风险和风险暴露算术平均

4. **综合评分**：质量、交易、风险三项分别按权重 `ω_Q`、`ω_E`、`ω_R`（三者之和为 1）加权求和，得到单因子综合评分，按综合评分降序排列，作为后续因子选择的排序依据

#### M4.1.7 因子选择
我们根据以下规则选择因子进入后续的组合，入选的因子视为在 IS 样本中表现出色：
- **因子排名**：取因子综合得分排名前 `θ_top` 的候选因子进入后续组合

- **因子互补性**：按综合得分从高到低遍历入选因子，保留当前因子，剔除其余与它相关性过高的因子，在剩下的因子里重复这一过程，直到遍历完。相关性用两个因子值在每根 bar 横截面上的 Spearman 相关系数 ρ，再对 IS 全部 bar 取平均来衡量，按 |ρ| 与阈值 `ρ_max` 比较

- **因子交易表现**：看入选因子各自的分层收益率图（均值调整）、分层净值曲线、夏普率、最大回撤，作为简易版审查，了解实际交易这些因子可能遇到的问题，人为进行最后一步筛选

### M4.2 时序

时序研究指在每个 symbol 上比较各根 bar 的因子值，检验因子值越高的 bar，未来收益率是否也越高，即因子能否判断涨跌。

---

## M5. 信号合成

本节按因子的用途分为两部分：
<a href="#m51-截面">M5.1</a> 定义截面用途的信号合成方法；
<a href="#m52-时序">M5.2</a> 定义时序用途的信号合成方法。

### M5.1 截面

截面信号合成把入选因子合成一个信号，用来预测每根 bar 上各 symbol 之间的收益排序。

#### M5.1.1 因子值标准化
原始因子值量纲因公式而异，为了方便后续建模，我们在每根 bar 对该因子在横截面上的值做标准化，标准化后的数据面板作为之后模型拟合的输入，候选的标准化方法有以下几种：
- **Gauss-rank**：对有效样本按因子值做横截面排名，将排名转换成 (0, 1) 区间上的均匀分布，再用标准正态分布的反函数映射成正态分布的标准化值

- **z-score**：对有效样本的因子值先做比例为 `θ_win` 的横截面双侧缩尾，再算 z-score

#### M5.1.2 未来收益率调整
模型的预测目标（标签）可在未来收益率的基础上，在每根 bar 上做进一步调整，候选的方法有以下几种：
- **均值调整**：将未来收益率减去当期横截面全部有效 symbol 的等权平均值，预测资产相对于横截面平均的收益率

- **波动率调整**：将未来收益率除以各 symbol 的历史波动率（只用第 t 根 bar 及之前长度为 `L_σ` 的窗口估计）后再做均值调整，预测资产经风险调整后的相对收益率，避免高波动资

- **Gauss-rank**：对未来收益率做横截面 Gauss-rank 变换，预测资产在当期横截面的收益率排名

- **z-score**：对未来收益率先做比例为 `θ_win` 的横截面双侧缩尾，再算 z-score，预测资产的收益率在当期横截面高出平均几个标准差

#### M5.1.3 模型选择
我们按想要的输入和输出形式选择对应模型，合成组合信号。样本形式分为以下几种：
- **独立样本**：每个 (timestamp, symbol) 为独立观测，自变量 X_i 是该行入选因子的标准化值向量，因变量 y_i 是该行的预测目标。考虑以下模型：
   - **等权加法**：
      - 入选因子的标准化值直接等权平均，不需要训练

   - **Ridge Regression**：
      - 入选因子标准化值的线性加权，加 L2 惩罚压缩系数，系数可直接解释为各因子的权重
      - 超参数：正则化强度 α

   - **XGBoost**：
      - 梯度提升树，可以捕捉因子之间的非线性关系和交互作用
      - 超参数：树的最大深度、学习率、行/列采样比例、剪枝阈值

- **合并样本**：每个 timestamp 下，合并所有横截面的 symbol 为一个观测，自变量 X_i 是该 timestamp 下全部有效 symbol 的标准化值矩阵，因变量 y_i 是这些 symbol 各自的预测目标组成的向量。考虑以下模型：
   - **Transformer**：
      - 用自注意力在同一 timestamp 的全部 symbol 之间建模，不需要位置编码，symbol 之间没有顺序关系
      - 超参数：注意力头数、encoder 层数、隐藏维度、前馈层维度、dropout 比例、weight decay

#### M5.1.4 数据处理
训练前先确认入选因子的完整性，因为因子选择后的面板不一定对齐，缺失的标准化因子值按模型各自的方式处理，不统一填补：
- **等权加法**：缺失的因子不参与平均，由该行剩余的有效因子重新等权平分

- **Ridge Regression**：缺失的标准化因子值填 0，即该因子在当期横截面上的中间值

- **XGBoost**：缺失值交给树的分裂规则原生处理

- **Transformer**：缺失的标准化因子值填 0，并附加缺失指示特征。各 timestamp 的 symbol 数不同，组批时补齐的 symbol 位置用掩码屏蔽，不参与注意力计算

#### M5.1.5 模型训练
模型输入为标准化后的因子值，预测标签为调整后的未来收益率，训练包含以下步骤：
1. **训练目标**：在 Training 上训练模型，最小化模型预测值与预测标签之间的加权平方误差，加上模型自身的正则项。权重按 e^(−`κ`d) 做指数衰减，d 为观测距 Training 末尾的 bar 数，`κ` 为衰减速度，越大越偏重近期观测

2. **训练轮数**：仅适用于需要迭代训练的模型，有解析解的模型跳过这一步。用 early stopping，训练时每迭代一轮，在 Validation 上算一次平方误差，连续 `N_pat` 轮不再下降就停止，取平方误差最小的那一轮

3. **选择超参数**：训练多个候选超参数组合，各自按第 2 步确定训练轮数后，比较它们在 Validation 上的平方误差来选定。候选组合的搜索方式可选 grid search 或贝叶斯优化

#### M5.1.6 模型检验
组合信号的评价在 OOS Test 上只做一次，计算 Rank IC、分层价差、分层净值、分层夏普率、分层最大回撤作为组合信号的评价结果，并画出分层收益率图和分层净值曲线。**同时报告等权加法的同一组指标和图作为基准**。

#### M5.1.7 滚动训练

### M5.2 时序

时序信号合成把入选因子合成一个信号，用来预测每个 symbol 自身未来的涨跌。

---

## M6. 风险与成本

### M6.1 风险模型

### M6.2 成本模型

---

## M7. 组合构建

### M7.1 权重构建

### M7.2 组合约束

### M7.3 调仓规则

---

## M8. 回测与执行

### M8.1 执行假设

### M8.2 绩效评价

### M8.3 绩效归因

### M8.4 稳健性检验

---

## M9. 实盘模拟

### M9.1 模拟交易

模拟交易通过 Interactive Brokers（IBKR）的模拟账户进行，与实盘使用同一套接口，切换到实盘时只更换账户。

### M9.2 监控指标

### M9.3 停用条件

---

## M10. 已知局限和待解决问题
- **rank 排序**：单纯的 z-score 会被极端值放大分母、压缩其余差异，rank 只看名次、不受量级影响，但会丢失因子值的幅度信息，只保留排序。

- **零延迟假设的现实性**：零延迟假设是否现实，取决于所选 bar 频率与实际执行延迟的相对大小；spec 未固定频率，这个关系需要在选定具体频率后另行验证，不能一概而论。

- **样本量**

- **无多重检验校正**

- 金融数据间相关性做回归模型，有效样本少，无学习理论支撑，我们假设这个关系影响小
