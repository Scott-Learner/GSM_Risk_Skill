# 第四部分｜风险与当前决策

先展示原组合逐项重估、损失归因、VaR、ES、期内和到期破线概率及概率敏感性。把风险偏好和宏观判断分开。展示默认值，并根据真实约束提出替代值和理由，不能暗中调整。

| 偏好 | 偏好建议 |
|---|---|
| 目标 | baseline 最大化 S0 净损益，同值选更低 ES |
| 可选目标 | expected 最大化混合模拟均值，es 最小化混合 ES，utility 最大化均值减风险厌恶系数乘 ES |
| 预算 | 95% VaR 不超过净值 20%，S1 和 S2 损失分别不超过 11.5% 与 20% |
| 执行 | 现金扣费和初始保证金后至少 14.9%，单边换手不超过 15%，双权益组合可另设 5 个百分点权重差限制（默认关闭） |
| 持仓 | 全额、多头、无融资。仓位网格 5 个百分点，边界见 portfolio.yaml。其他组合逐项重新确认 |

## 工具库

先展示全部六类，再解释与持仓最相关的一到两种，问基金经理允许哪些、预算和限制，保留纯现货对照。未获许可不加入合约。公开数据需核实交易日、期限、合约代码、报价币和数据授权。

| 分类 | 程序名称 | 数据入口 |
|---|---|---|
| 权益 | EquityFuture、Put、PutSpread | [CME 日报](https://www.cmegroup.com/market-data/daily-bulletin.html)、[Cboe SPX](https://www.cboe.com/data/quotes/spx/options/) |
| 外汇 | FXForward、NDF、FXOption | [中国货币网远掉期](https://www.chinamoney.com.cn/chinese/bkcurvfsw/)、[期权波动率](https://www.chinamoney.com.cn/chinese/bkcurvfqq/)、[DTCC](https://pddata.dtcc.com/) |
| 利率 | TreasuryFuture、IRS | [CME](https://www.cmegroup.com/market-data/daily-bulletin.html)、[DTCC](https://pddata.dtcc.com/) |
| 波动率 | VIXFuture、VIXCall | [CFE 合约数据](https://datashop.cboe.com/cfe-summary)、[VIX 期权链](https://www.cboe.com/data/quotes/vix/options) |
| 信用 | CDS、CDX | [ICE Clear Credit](https://www.ice.com/cds-settlement-prices/) |
| 能源 | CommodityFuture、CommodityOption | [CME 结算](https://www.cmegroup.com/market-data/daily-settlements.html) |

各入口为取数指引。公开参考结算、期权内含波动率、场外成交、授权报价和模型估值分别标注。不得用 VIX 现货变化替代期货收益、在岸远期替代离岸 NDF 报价、评级利差直接替代可交易的 CDS 合约。没有可靠报价时只允许经确认并标注的教学假设。缺少联合历史时不将工具纳入模拟排序。

- hedging.allowed 为白名单，contracts 为备选合约，每次比较单一合约与现货配置，可列多档名义额。notional 表示初始净值比例，side 为 +1 或 −1，tenor_months 必须匹配持有期，fee_bp 按名义额计，margin、premium 用名义额比例。source 写明依据、方向和货币。报告实际执行前的剩余风险，禁止代用户成交。
- 外汇使用每单位外币的本币价格比，strike 为远期价除以即期价，卖出外币用 −1。期货直接输入独立合约价格百分比变化并标记 reference 为 contract。买入期权按到期内在价值减净权利金，strike 与 lower 为基准价比例，FXOption 和 CommodityOption 用 call 选择方向。期中仅按内在价值近似。利率和信用合约按有效久期或利差久期一阶估值，正号表示支付固定或购买保护。premium 应含适用的简化持有费用。无违约跳跃、曲线重估和变动保证金模拟。不要宣称为经纪商级估值。
- G4 确认偏好、授权合约及成本。先按所选目标优化现货，再固定仓位，在不对冲及获准合约中选满足硬约束且 ES 最低者。展示基准收益代价。仅当现货不可行时，才在全部合规仓位与合约中按原目标选择。所有费用从现金扣，保证金只计占用。若网格无解，报告约束、最接近限额的结果和可讨论建议，交易清单留空，不自行放宽。
- 完整报告、PM 简版、三册章节和工作簿引用相同表格。默认中文生成，英文需求由 Agent 翻译叙述、保留原表并逐项核对。审阅后 G5 只确认当前行动。到此结束。
