# GSM Risk Skill

面向多资产组合的风险管理 Skill。通过对话确认持仓、传导模型、主观情景概率和投资约束，以 Python 计算组合损益、VaR、ES 及当前调仓与对冲方案。有争议的结果需回到数据、假设或模型讨论并重算。

## 安装

[下载 ZIP](https://github.com/Scott-Learner/GSM_Risk_Skill/archive/refs/heads/main.zip)，解压后将 **risk-management** 文件夹整体放入支持 Agent Skills 的客户端。以 Codex 为例，可放到项目的 `.agents/skills/` 下。保留 SKILL.md 与 scripts、assets、references、agents 的相对位置。

进入解压后的仓库根目录，在 Python 3.12 环境中安装依赖并执行离线自检。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r risk-management/requirements.txt
python risk-management/scripts/selfcheck.py
```

自检在临时目录生成合成数据并自动清理。需要验证 PDF、Excel 和 Notebook 生成时加 `--reports`。中文 PDF 需要中文字体，如 Noto Sans CJK SC。没有字体时可先用 `--tables-only`。

## 开始一次研究

在能访问上述 Python 环境的对话中输入：

> 用 $risk-management 分析我的持仓。先确认基础货币、信息截止日与风险主题，列出需要的数据和推荐的模型，再和我讨论情景概率。未批准前不使用衍生品。

也可以在仓库根目录直接运行命令。

```bash
python risk-management/scripts/risk_skill.py new --case portfolio
python risk-management/scripts/risk_skill.py status --case portfolio
```

这会在当前目录的 `.risk-workspace/cases/portfolio/` 下生成七份可编辑配置。默认使用示例参数，需用真实的假设、持仓和证据替换。将月度数据和来源表放入该案例的 data 目录。也可设置环境变量 RISK_WORKSPACE 将数据存到单独的私有目录。

| 文件 | 最小输入 |
|---|---|
| panel.csv | month_end（月末日期）、market（市场收益率，%）、equity（权益收益率，%）、rate（利率变动，bp）、stress（压力月为 1，否则 0，列名与 factors.stress 一致） |
| sources.csv | 各序列的 series_id、source_url（或本地文件名）、unit、retrieved_utc、vintage 或 sha256 |
| research_sources.csv | 可选，reference 和 url 记录研究证据 |

旧案例可继续用原压力列名，将采集规则的 stress.name 与 factors.stress 设成相同值。价格和汇率用 percent，利率变化用 bp。发布滞后的数据保留公告日期。取数日或版本确实未知时填 unknown，并披露限制。

默认模板用三类资产演示输入结构。替换变量时同步更新因子、方程、持仓代理和冲击。公开市场数据采集示例见 [public-data.yaml](risk-management/assets/public-data.yaml)，先调整截止日并核对口径。授权行情需用户自行提供。详情见 [研究指引](risk-management/references/01-research.md)。

输入就绪后执行：

```bash
python risk-management/scripts/risk_skill.py run --case portfolio --fresh
python risk-management/scripts/risk_skill.py whatif --case portfolio --prob 0.6 0.25 0.15
python risk-management/scripts/risk_skill.py verify --case portfolio
```

结果写入本地 runs 和 trials，各版本保留输入与完整性记录。未确认的运行只生成草稿。完成 G1–G4 后重新运行才能送审。报告用 Jensen 校准对照原组合和建议方案的 VaR，达标结论改变时在首页提示。研究工具不会发送交易指令。请勿把私人持仓、密钥、受限行情或生成结果提交至公共仓库。
