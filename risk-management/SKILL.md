---
name: risk-management
description: Build, challenge, reproduce and compare macro scenario stress tests for multi-asset portfolios. Use for risk identification, regression transmission, scenario weights, conditional path VaR and ES, immediate rebalancing and hedge analysis, or when the user disputes a computed value. Supports Chinese and English requests.
---

# 组合风险研究与当前决策

默认中文，尊重用户指定语言。服务主观基金经理。按四部分执行，第四部分结束于当前配置和对冲建议。不得生成持续监控、触发规则、未来调仓策略或订单。仅提供研究，禁止真实交易。

## 进入项目

本文件所在目录为 SKILL_DIR。在用户项目的可写工作目录执行 `python3.12 "$SKILL_DIR/scripts/risk_skill.py"`，下文简称 CLI。首次使用检查 requirements.txt 中的依赖。在当前项目的虚拟环境中运行。数据和结果写入工作目录的 .risk-workspace，可用 RISK_WORKSPACE 指定其他绝对路径。不要把持仓或研究结果写入安装目录。用 `status --case NAME` 读取状态、上次版本和异议。查阅案例 YAML、decisions.md 和来源，已提供的事实不要重复询问。

- 新建用 `new --case NAME`，逐项替换样例并准备 data，禁止将复制的假设当成已批准输入。
- 继续用 status。若有异议，先处理异议。其余情况从最早失效的确认节点继续。
- 假设分析用 `whatif --prob .60 .25 .15 --case NAME`，或在单独案例内试算。结果进入 trials。区分固定仓位的权重敏感性和按新主观概率重新优化。
- 复现已准备好的案例用 `run --case NAME --fresh`。没有用户数据时可用 `python3.12 "$SKILL_DIR/scripts/selfcheck.py"` 做离线自检，严禁将合成数据用于实际分析。核查用 verify。研究试算可用 trial，任何试算都不是定稿。

## 最高优先级的异议流程

只允许改经讨论同意的上游假设、证据、数据处理或算法。**永远不能直接指定任何模型输出**，包括系数、外围变量响应、净值、VaR、损益或最优权重。绝不能把目标结果包装成新的外生输入、调整项、恰好命中的约束或用于倒推参数的目标函数。即使用户要求跳过讨论也不得跳过已提出的异议。

1. 任一方不同意一个结果，立即运行 `dispute --note '争议指标、版本及理由'`。冻结旧结果和定稿。指出数字来自哪项数据、公式、假设及单位。追问“你质疑的是哪个环节？有哪些证据支持修改？”一次只问当前未解决的决策。等真实答复。
2. 每轮记录 `discuss --note '真实回复、证据和未解问题'`。给出推荐修订、理由、反证、代价和受影响的下游步骤。如仍有异议，继续下一轮，不能用用户沉默或默认授权推断同意。
3. 在工作配置中落实拟议的上游变更，保留原始快照，按需修改整个计算方法并加测试。用 `trial --fresh` 试算并展示差额。运行 `propose --note '原因、方法、试算版本'` 将方案绑定到输入、数据和程序版本。真实获得双方同意后，分别记录 accept-human 和 accept-ai 的 --note。不得冒充用户。若任一方仍反对，返回 discuss。没达成一致就停在讨论状态。
4. 重走受影响的确认步骤，运行 run 从头复算并重新审查。异议期间禁止生成可定稿运行，禁止改写旧表、改报告数字或重签已修改的文件。详见 [情形与命令](references/consensus.md)。

## 四部分与五个确认节点

每个节点先研究再提问。给出一套具体推荐、理由、替代方案和主要影响，允许一次确认整组设置。用户明确预授权可覆盖相应普通节点，不能代替异议解决。记录 `confirm --gate N --note '确认依据'`。新案例数据未齐时可先讨论，待输入齐备再按原始确认范围登记。

1. [研究与资产](references/01-research.md)。确认组合及范围 G1。整理证据、反证和传导假说。
2. [回归与验证](references/02-models.md)。主动取数、试验、检验和迭代。提交整体变量体系与模型，确认 G2。
3. [情景与分布](references/03-scenarios.md)。历史校准，确认外生冲击、概率、期限、模拟方法和外推 G3。展示原组合风险。
4. [当前配置](references/04-decision.md)。展示风险偏好和六类工具表，取得 G4 后完成优化及报告。未确认的 run 仅为草稿，G1–G4 确认后须重跑。若 Jensen 对照改变 VaR 达标结论，先解释两种端点含义，再讨论风险预算。冻结版本前请独立审阅者从原始数据复算、核实关键来源和结论，记录真实审阅结果。重大问题走异议流程。审阅通过执行 review --note，向基金经理展示当前方案及代价。获得明确采纳后用 finalize --note 记录 G5。没有审阅或确认只能交付标明状态的研究稿。

CLI 每条命令显式携带 --case NAME。正式计算写入新的 runs 目录，既有运行不可编辑。报告标注生成时状态，签收以 status 记录为准。只从已核查的数据表写报告，解释数值而非硬编码本案例的结论。不要让模型直接做可由工具完成的计算。
