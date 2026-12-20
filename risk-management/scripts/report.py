"""Generate the four sections and an abbreviated portfolio-manager edition."""
import os
import tempfile
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR',tempfile.gettempdir()+'/risk_skill-mpl')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd
import unicodedata
import re
import json

ink='#102F44'
teal='#007969'
warm='#B8492F'
gray='#486372'
ice='#EDF5F4'
colors=[teal,'#CA802A',warm]


def font():
    choices=['Heiti TC','Hiragino Sans GB','PingFang SC','Noto Sans CJK SC','Source Han Sans SC','Microsoft YaHei','SimHei','WenQuanYi Zen Hei','Arial Unicode MS']
    found={i.name for i in fm.fontManager.ttflist}
    for key in choices:
        if key in found:
            plt.rcParams.update({'font.family':key,'pdf.fonttype':42,'axes.unicode_minus':False,'text.parse_math':False})
            return
    raise ValueError('Install a CJK font, e.g. Noto Sans CJK SC, then refresh the Matplotlib font cache.')


def split(text,n):
    lines=['']
    width=0
    for ch in re.findall(r'[A-Za-z0-9+%./−–-]+|.',text):
        dx=sum(1 if unicodedata.east_asian_width(part) in 'WF' else .56 for part in ch)
        if width+dx>n and ch not in '。，、？！）':
            lines.append('')
            width=0
        lines[-1]+=ch
        width+=dx
    return '\n'.join(lines)


class Page:
    def __init__(self,label,title,sub,date,status):
        self.fig=plt.figure(figsize=(8.27,11.69))
        self.figures=[self.fig]
        self.heading=(label,title,sub,date,status)
        self.md=['## '+title,sub]
        self.y=.801
        self.fig.add_artist(Rectangle((.07,.935),.042,.008,color=teal))
        self.txt(.13,.935,'RISK SKILL     /     '+label,10,teal)
        self.txt(.93,.935,date,10,gray,'right')
        self.txt(.067,.864,title,22,ink)
        self.txt(.07,.828,sub,10,gray)
        self.fig.add_artist(Rectangle((.07,.072),.86,.001,color='#BBD4D2'))
        self.txt(.07,.042,'RISK MANAGEMENT     /     '+label,8,teal)
        self.txt(.93,.042,status+'   ·   非成交报价',8,gray,'right')

    def reserve(self,height):
        if self.y-height>=.095:
            return False
        next_page=Page(*self.heading)
        self.fig,self.y=next_page.fig,next_page.y
        self.figures.append(self.fig)
        return True

    def txt(self,x,y,s,sz=10,col=ink,ha='left'):
        self.fig.text(x,y,str(s),fontsize=sz,color=col,ha=ha,va='baseline')

    def para(self,s,heading=False):
        self.md.append(('### ' if heading else '')+s)
        block=split(str(s),38 if heading else 46)
        self.reserve(.022*len(block.splitlines())+(.06 if heading else .015))
        self.y-=.021 if heading else .015
        for line in block.splitlines():
            self.reserve(.022)
            self.txt(.07,self.y,line,12 if heading else 10.4,teal if heading else ink)
            self.y-=.022
        self.y+=.007

    def table(self,header,rows,ratios=None,step=.030):
        self.md.extend(['| '+' | '.join(header)+' |','| '+' | '.join(['---']*len(header))+' |'])
        widths=np.array(ratios or [1]*len(header),float)
        widths=widths/sum(widths)*.86
        self.reserve(.021+step*min(1+len(rows),5))
        self.y-=.011
        def draw(i,row):
            self.y-=step
            self.fig.add_artist(Rectangle((.07,self.y),.86,step,color=ink if not i else (ice if i%2 else '#F7F9FA'),linewidth=0))
            x=.07
            for j,s in enumerate(row):
                sz=min(9.5,(widths[j]-.019)*580/max(1,sum(1 if unicodedata.east_asian_width(c) in 'WF' else .57 for c in str(s))))
                self.txt(x+.009 if not j else x+widths[j]-.009,self.y+step*.38,s,sz,'white' if not i else ink,'left' if not j else 'right')
                x+=widths[j]
        draw(0,header)
        for i,row in enumerate(rows,1):
            if self.reserve(step):
                draw(0,header)
            draw(i,row)
            self.md.append('| '+' | '.join(str(s) for s in row)+' |')
        self.y-=.01

    def axes(self,height):
        self.reserve(height+.089)
        self.y-=height+.044
        ax=self.fig.add_axes([.14,self.y,.75,height])
        self.y-=.045
        ax.spines[['top','right','left']].set_visible(False)
        ax.spines['bottom'].set_color('#BCD1D6')
        ax.tick_params(labelsize=8,colors=gray,length=0,pad=7)
        ax.grid(axis='y',color='#E1EAED',linewidth=.65)
        ax.set_axisbelow(True)
        return ax


def render(out,c,t,m,status='研究稿'):
    font()
    a=c['portfolio']['assets']
    nav=c['portfolio']['nav_m']
    date=c['portfolio']['as_of']
    cur=c['portfolio']['currency']
    unit='百万'+('美元' if cur=='USD' else cur)
    p=c['preferences']
    cfg=p['simulation']
    scenarios=c['scenarios']
    df=t['plans'].set_index('plan')
    sel=m['selected']
    chosen=sel or 'initial'
    base=df.loc['initial']
    final=df.loc[chosen]
    probs='/'.join(f'{x*100:g}' for x in scenarios['probabilities'])
    limit=p['loss_limit']
    budget=p['max_var']
    conf=f"{cfg['confidence']*100:g}"
    dis=f"{cfg['months']} 个月"
    fmt=lambda x:f'{x:.2%}' if pd.notna(x) else '—'
    cash=lambda x:f'{nav*x:,.2f}' if pd.notna(x) else '—'
    def name(k):
        return {'initial':'原组合','spot':'调仓现货'}.get(k,'现货 + '+df.loc[k,'hedge']+' #'+str(df.loc[k,'contract']))
    pages=[]
    def new(label,title,sub):
        page=Page(label,title,sub,date,status)
        pages.append(page)
        return page
    q=new('DECISION    /    01','当前决策与风险预算',f"{c['beliefs']['title']}   /   期初净值 {nav:g} {unit}   /   主观权重 {probs}")
    q.para(('建议方案  ·  '+name(chosen)) if sel else '当前约束下没有可行组合',True)
    methods=t['methods'].set_index('method')
    for k in ('initial',sel):
        if k:
            alt_var=methods.loc['Jensen:'+k,'var']
            if (alt_var>budget+1e-10)!=(df.loc[k,'var']>budget+1e-10):
                q.para(f"{name(k)}的 VaR 达标结论随均值口径改变。Jensen 校准后为 {cash(alt_var)} {unit}，请复核。",True)
    if sel:
        q.para('、'.join(f"{x.asset} {x.target:.1%}" for x in t['trades'].itertuples())+'。以上为交易成本扣除前的目标权重。')
        if final.contract:
            h=c['hedging']['contracts'][int(final.contract)-1]
            q.para(f"{h['kind']} 名义额 {cash(h['notional'])} {unit}，期限 {h['tenor_months']} 个月。{h['source']}")
    else:
        q.para('当前网格内没有合规组合。保留原组合用于比较，建议核查换手限制或缩小网格步长后重新求解。')
    q.table(['方案',f'VaR {conf}%',f'ES {conf}%','期内破线','到期破线','主口径合规'],[[name(k),cash(r['var']),cash(r.es),fmt(r.breach),fmt(r.terminal_breach),'是' if r.feasible else '否'] for k,r in df.iterrows()],[1.7,1,1,1.15,1.15,.7])
    q.para(f'{dis}持有期损失，单位为{unit}。破线指净值低于期初的 {1-limit:.1%}，期内按月末观察。')
    ax=q.axes(.15)
    for j,(k,r) in enumerate(df.iterrows()):
        width=.74/len(df)
        vals=r[['s0','s1','s2']].astype(float).values*nav
        ax.bar(np.arange(3)+(j-(len(df)-1)/2)*width,vals,width*.94,color=[gray,'#5FAD9C',teal,warm][j%4],label=name(k))
    ax.set_xticks(range(3),[r['name'] for r in scenarios['cases'][:3]])
    ax.axhline(0,lw=.7,color=ink)
    ax.legend(ncol=3,frameon=False,fontsize=8,loc='upper center',bbox_to_anchor=(.5,1.23))
    q.para(f"图中为独立的压力重估损益（{unit}）。混合 VaR 限额 {cash(budget)}，原组合 {cash(base['var'])}，{name(chosen)}为 {cash(final['var'])}。")
    if sel:
        q.para(f"相对原组合，基准净损益变化 {nav*(final.s0-base.s0):+.4f}，极端情景净损益变化 {nav*(final.s2-base.s2):+.4f}。压力重估不代表未来实际总回报。")

    q=new('PART 1    /    RESEARCH','哪些风险会共同影响持仓',c['beliefs']['horizon'])
    for risk,view,opp in c['beliefs']['risks']:
        q.para(risk,True)
        q.para(view+' '+opp)
    q.para('最重要的损失来源',True)
    worst=t['events'].iloc[2]
    driver=min(a,key=lambda x:worst[x['name']])
    q.para(f"S2 下，{driver['name']}对期初组合的损益贡献为 {nav*worst[driver['name']]:+.2f} {unit}，在所有持仓中最低。单项敞口与汇率折算见第四部分。")
    q.para('代理资产与证据边界',True)
    q.para(c['beliefs']['limitations'])
    q.para('持仓代理包括'+'、'.join(x['proxy'] for x in a)+'。使用的市场数据来源见工作簿 sources。')

    q=new('PART 2    /    TRANSMISSION','哪些变量进入定价','月频同期传导   /   斜率基于历史样本   /   仅条件解释，不作为无条件预测')
    diag=t['diagnostics']
    co=t['coefficients'].query("model=='main'")
    q.para('核心冲击与响应变量',True)
    q.para('，'.join(k+' · '+v for k,v in c['factors']['labels'].items())+'。')
    for spec in c['models']['equations']:
        y=spec['target']
        b=co[co.target==y]
        formula='  '.join(f'{r.beta:+.4f} × '+('Δ('+r.term+')' if 'base' in spec else r.term) for r in b.itertuples() if r.term!='const')
        offset=spec.get('base',cfg['months']*b.iloc[0].beta)
        q.para(f'{y} = {offset:.4g}  '+formula)
    q.para('Δ 表示相对 S0 的变化。有锚点时截距相消，无锚点时按持有月数累计月度截距。')
    rows=[[r.model+' / '+r.target,int(r.n),f'{r.r2:.3f}',f'{r.mae:.2f}',f'{r.stress_mae:.2f}' if pd.notna(r.stress_mae) else '—',f'{r.max_vif:.2f}'] for r in diag.dropna(subset=['n']).itertuples()]
    q.table(['模型','月份','R2','样本外MAE','压力MAE','最大VIF'],rows,[1.25,.75,.7,1.2,1,.9],.032)
    q.para('如何解读回归误差',True)
    q.para('扩窗估计只用此前数据，测试期给定同期因子。备选模型与主模型按共同月份比较，配对误差见工作簿 diagnostics，勿跨样本排名。')
    q.para('短样本和低拟合度会扩大模型不确定性。月度斜率用于累计冲击是线性近似，模拟区间未覆盖全部参数误差。')

    sc=t['shocks']
    q=new('PART 3    /    SCENARIOS','三种情景如何改变资产价格',f'主观概率 {probs}   /   '+scenarios['reason'])
    for i,row in enumerate(scenarios['cases'][:3]):
        q.para(f"{row['id']}   {row['name']}  ·  {scenarios['probabilities'][i]:.1%}",True)
        q.para(scenarios['stories'][i])
    keys=list(c['factors']['labels'])
    q.table(['变量','S0','S1','S2'],[[c['factors']['labels'][k]]+[f'{z:+.2f}' for z in sc[k][:3]] for k in keys],[1.6,1,1,1],.033)
    q.para('哪些冲击超出样本',True)
    outside=t['historical_ranges'].query("outside and id in ['S0','S1','S2']")
    q.para('；'.join(f'{r.id} {r.factor} 为 {r.shock:g}，历史区间 [{r.low:.1f}, {r.high:.1f}]' for r in outside.itertuples())+'。' if len(outside) else '主情景外生变量均在样本滚动区间内。')
    q.para(f"若把越界的外生变量限制在各自 {dis}历史范围内再完整传导，S2 原组合损益为 {cash(t['range_control'].iloc[2].initial)} {unit}。该对照不替换原判断。")
    ev=t['events']
    q=new('PART 4    /    EXPOSURE','压力损失来自哪些持仓',f'即时重估   /   逐项贡献以{unit}计   /   原组合不计交易费')
    q.table(['原持仓','S0','S1','S2'],[[x['name']]+[cash(v) for v in ev[x['name']][:3]] for x in a]+[['合计']+[cash(v) for v in ev.initial[:3]]],[1.5,1,1,1],.028)
    q.para('本币债券收益按负修正久期乘收益率变化估计。外币资产按两项毛收益相乘后减一，保留汇率交叉项。大幅利率变动下久期法忽略凸性。')
    q.para('重估对照与情景分叉',True)
    q.table(['情景','原组合',name(chosen),'变化'],[[r['id']+' '+r['name'],cash(r.initial),cash(r[chosen]),cash(r[chosen]-r.initial)] for _,r in ev.iterrows()],[1.6,1,1.5,1],.024)
    q.para('仅前三个情景进入混合分布。其余情景单独检验宏观判断，不能重复赋予概率。')

    q=new('PART 4    /    DISTRIBUTIONS','同一情景下，净值仍有分散度',f"每个主情景 {cfg['draws']:,} 条路径   /   随机种子 {cfg['seed']}   /   {cfg['method']}")
    pool=m['pool']
    q.para(f"历史池截至 {pool['end']}，共 {pool['months']} 个月，其中 {pool['stress']} 个压力月。基准使用全样本，两个不利情景使用压力样本。{c['factors']['pool_note']}")
    ax=q.axes(.145)
    fan=t['fans']
    for i,col in enumerate(colors):
        r=fan[(fan.plan=='initial')&(fan.id=='S'+str(i))]
        ax.fill_between(r.month,r.p05*100,r.p95*100,color=col,alpha=.13)
        ax.plot(r.month,r.p50*100,lw=1.6,color=col,label='S'+str(i))
    ax.axhline(100*(1-limit),ls='--',color=ink,lw=1,label='损失限额')
    ax.legend(ncol=4,frameon=False,fontsize=8,loc='upper center',bbox_to_anchor=(.5,1.25))
    ax.set_ylabel('原组合净值  /  期初 100',fontsize=8)
    q.para('实线为各月末中位数。阴影按月给出第 5 至 95 百分位，不保证覆盖整条路径。')
    q.table(['原组合','VaR','ES','期内破线','到期破线'],[[r.id,cash(r.var),cash(r.es),fmt(r.breach),fmt(r.terminal_breach)] for r in t['conditional'].query("plan=='initial'").itertuples()],step=.025)
    q.para('分布假设对照   /   '+unit,True)
    names={'Jensen:initial':'原组合均值校准','Jensen:'+str(sel):'建议方案均值校准'}
    q.table(['原组合或指定方案','混合 VaR','混合 ES','期内破线'],
            [[names.get(k,k),cash(r['var']),cash(r.es),fmt(r.breach)] for k,r in methods.iterrows()],step=.025)
    q.para('主模拟以对数变化为中心。Jensen 对照固定仓位和随机抽样，将价格及汇率各因子的算术均值校准到情景端点。')
    if methods['var'].isna().any():
        q.para('表中横线表示无法估计，原因见工作簿 methods。')

    q=new('PART 4    /    SENSITIVITY','概率判断会改变风险预算结论','固定仓位对照   /   每隔 5 个百分点遍历三情景权重   /   231 组')
    sens=t['sensitivity']
    ss=sens[sens.plan==chosen]
    ax=q.axes(.211)
    z=ax.scatter(100*ss.p1,100*ss.p2,c=ss['var']*nav,s=54,cmap='YlOrRd',marker='s')
    ax.scatter([100*scenarios['probabilities'][1]],[100*scenarios['probabilities'][2]],s=100,edgecolors=ink,facecolors='none',lw=2)
    ax.set_xlabel('S1 概率（%）',fontsize=9)
    ax.set_ylabel('S2 概率（%）',fontsize=9)
    cb=q.fig.colorbar(z,ax=ax,pad=.03)
    cb.ax.tick_params(labelsize=8)
    q.para(f"圆圈为采用的主观权重。颜色表示{name(chosen)}的 VaR（{unit}），S0 取剩余概率。网格中有 {sum(ss['var']>budget)} 组超预算，网格占比没有概率含义。")
    cases=[(90,10,0),(80,15,5),(70,20,10),(60,25,15)]
    rows=[]
    for x,y,z in cases:
        sub=sens[(sens.p0==x/100)&(sens.p1==y/100)].set_index('plan')
        rows.append([f'{x}/{y}/{z}']+[cash(sub.loc[k,'var']) for k in df.index])
    q.table(['权重 (%)']+[name(k) for k in df.index],rows)
    fixed=sens[(sens.p0==.6)&(sens.p1==.25)&(sens.plan==chosen)].iloc[0]['var']
    q.para(f"60/25/15 下，固定{name(chosen)}的 VaR 为 {cash(fixed)} {unit}，{'超过' if fixed>budget else '未超过'}预算。另行改变主观权重并重跑优化时，仓位可以改变。")
    q.para('先给每条模拟路径分配所属情景概率除以模拟次数的权重，按损失从大到小累计。达到尾部概率时取 VaR，ES 只计入边界路径所需的分数权重。')
    crossing=t['reverse'].query('initial < @neg',local_dict={'neg':-limit}) if len(t['reverse']) else []
    q.para(f'反向压力测试从 S0 沿核心变量到 S2 的方向，每次增加 1%。原组合首次越线的倍数为 {crossing.iloc[0].scale:.2f}。' if len(crossing) else '本次扫描未检出越线点或超出了可定价范围。')
    objective={'baseline':'基准净收益最大化','es':'最小化尾部损失','expected':'期望收益最大化','utility':'风险调整收益最大化'}[p['objective']]
    q=new('PART 4    /    EXECUTION','当前调仓与对冲成本',f"步长 {p['grid']:.1%}   /   现货{objective}，叠加对冲时比较 ES   /   {unit}")
    q.para(f"约束包括 VaR 上限 {budget:.1%}、S1 和 S2 损失上限 {p['max_s1']:.1%} 和 {p['max_s2']:.1%}、可用现金下限 {p['min_cash']:.1%}、单边换手上限 {p['turnover']:.1%}。")
    q.para(f"共测算 {len(t['candidates'])} 个仓位与合约组合，满足全部约束的有 {m['feasible']} 个。先按目标选择现货，再在该配置上比较合规方案的 ES。现货无解时另查含对冲的联合可行解。")
    if sel:
        q.table(['资产','原权重','目标权重','买入为正','费用'],[[r.asset,fmt(r.initial),fmt(r.target),f'{r.trade_m:+.3f}',f'{r.fee_m:.4f}'] for r in t['trades'].itertuples()],[1.4,1,1,1,1])
        q.para(f"单边换手 {final.turnover:.1%}。现货买卖量按交易前资产净值计算。现金扣费（含权利金）共 {nav*final.fee:.4f}，保证金占款 {nav*final.margin:.4f}，可用现金 {nav*final.cash:.4f}。")
    else:
        other=t['candidates'].query("violations == 'var'")
        if len(other):
            best=other['var'].min()
            q.para(f"满足其他限制时，最低 VaR 为 {nav*best:.4f} {unit}，高出预算 {nav*(best-budget):.4f}。没有生成交易指令。")
        else:
            q.para('除 VaR 外仍有其他约束阻碍可行解。没有生成交易指令。')
        q.para('不合规原因及出现次数',True)
        counts=t['candidates'].violations.str.split(',').explode().value_counts()
        labels=dict(var='混合 VaR',turnover='单边换手',gap='权重差',s1='S1 损失',s2='S2 损失',cash='现金',mean='期望收益')
        q.para('，'.join(f'{labels[k]} {v} 次' for k,v in counts.items())+'。一组方案可能违反多项限制。')
    q.para('对冲假设与剩余风险',True)
    if not c['hedging']['contracts']:
        q.para('本案例仅纳入现货组合。')
    for i,h in enumerate(c['hedging']['contracts']):
        q.para(f"#{i+1} {h['kind']}   名义额 {cash(h['notional'])}，费率 {h['fee_bp']} bp，初始保证金比例 {h['margin']:.1%}。{h['source']}")
        if h['kind'] in ('NDF','FXForward'):
            q.para('固定本金远期只抵消部分汇率变化。资产本币价格变化、汇率交叉项和定盘基差仍然存在。路径以线性累积远期点近似盯市，未计逐日追加保证金。')
        else:
            q.para('采用情景近似估值。期权路径只按内在价值计量，利率和信用合约使用一阶敏感度，未建模跳跃违约、完整期限结构或提前平仓价差。')
    if sel:
        q.para('调仓与对冲分别贡献了多少',True)
        if 'spot' in df.index and final.contract:
            spot=df.loc['spot']
            q.para(f"S2 中，调整现货使净损益变化 {nav*(spot.s2-base.s2):+.4f} {unit}，再叠加合约使净损益变化 {nav*(final.s2-spot.s2):+.4f}。两步的贡献应分开衡量。")
        q.para(f"在所选假设下，最差 {100*(1-cfg['confidence']):g}% 路径的平均到期损失仍有 {cash(final.es)} {unit}。VaR 达标并不保证最大损失不超过限额。")
    q.para('交易假设仅供研究。实际合约价格、流动性与保证金条款均需单独核实。')

    q=new('APPENDIX    /    VALIDATION','复算与数据边界','来源、条件分布和逐笔交易明细随工作簿交付')
    audit=t['audit']
    q.para('数值审查',True)
    q.para(f"复算 {len(audit)} 项，最大绝对差 {audit.difference.abs().max():.2e}。逐资产用本币收益、汇率收益及其交叉项复算，再按路径权重独立累加尾部损失。")
    part=audit[audit.check.str.startswith('S2 ')]
    q.table(['项目','独立重算','主程序','差值'],[[r.check,cash(r.independent),cash(r.reported),f'{r.difference:.2e}'] for r in part.itertuples()],[1.5,1,1,1])
    q.para('结果如何复核',True)
    q.para('工作簿中 shocks 为情景冲击，asset_shocks 为各资产计价币收益，events 为损益贡献。除注明的金额和百分数外，组合风险表均以净值比例记录。')
    q.para('样本与资料',True)
    if 'research_sources' in t:
        from urllib.parse import urlparse
        for domain,group in t['research_sources'].groupby(t['research_sources'].url.map(lambda x:urlparse(x).netloc)):
                q.para(domain+'    /    '+', '.join(str(x) for x in group.reference))
    q.para('来源和取数日期见台账，unknown 表示资料缺失。数值复算仅验证计算，外部事实需另核。')
    groups={'Risk_Report':list(range(9)),'PM_Brief':[0,1,3,4,5,6,7],'Part1':[1],'Part2_3':[2,3],'Part4':[0,4,5,6,7,8]}
    for key,ids in groups.items():
        with PdfPages(out/(key+'.pdf')) as pdf:
            for i in ids:
                for fig in pages[i].figures:
                    pdf.savefig(fig)
        text=['# '+c['beliefs']['title']+' · '+date+' · '+status]
        for i in ids:
            for line in pages[i].md:
                if not line.startswith('|') or not text[-1].startswith('|'):
                    text.append('')
                text.append(line)
        (out/(key+'.md')).write_text('\n'.join(text)+'\n',encoding='utf8')
    plt.close('all')


def workbook(out,t):
    from openpyxl.styles import PatternFill,Font,Alignment
    from openpyxl.utils import get_column_letter
    with pd.ExcelWriter(out/'Research.xlsx',engine='openpyxl') as writer:
        for key in ['plans','trades','events']+[k for k in t if k not in ['plans','trades','events']]:
            df=t[key].copy()
            for col in df.select_dtypes('object'):
                df[col]=df[col].map(lambda x:"'"+x if isinstance(x,str) and x.startswith(('=','+','-','@')) else x)
            df.to_excel(writer,sheet_name=key,index=False)
            ws=writer.sheets[key]
            ws.freeze_panes='B2'
            ws.auto_filter.ref=ws.dimensions
            ws.sheet_view.showGridLines=False
            ws.row_dimensions[1].height=25
            for i,col in enumerate(ws.columns,1):
                ws.column_dimensions[get_column_letter(i)].width=min(55,max([16]+[len(str(cell.value))*1.25+3 for cell in col[:40]]))
                for j,cell in enumerate(col):
                    if not j:
                        cell.fill=PatternFill('solid',fgColor='102F44')
                        cell.font=Font(color='FFFFFF',bold=True)
                        cell.alignment=Alignment(vertical='center')
                    elif j%2:
                        cell.fill=PatternFill('solid',fgColor='EDF5F4')
                    if type(cell.value) is float:
                        cell.number_format='0.0000' if key not in ['audit','coefficients'] else '0.000000E+00'


def notebook(out,skill_dir):
    cells=[]
    def add(src):
        cells.append(dict(cell_type='code',metadata={},source=src.splitlines(keepends=True),outputs=[],execution_count=None))
    add("""from pathlib import Path
import os, sys, json
run = Path.cwd().parent
root = run.parents[3]
candidates = [Path(os.environ.get('RISK_SKILL_DIR', '__SKILL__')), root.parent/'risk-management', root.parent, Path.home()/'.agents/skills/risk-management', Path.home()/'.codex/skills/risk-management']
skill = next((p for p in candidates if (p/'scripts/workflow.py').is_file()),None)
assert skill, 'Set RISK_SKILL_DIR to the installed risk-management directory'
sys.path.insert(0, str(skill/'scripts'))
from workflow import verify_run, load, filesig
from analysis import analyze
manifest = verify_run(run)
source = root/'datasets'/manifest['identity']['data']
assert filesig(source)==manifest['data_files']
c = load(run/'inputs')
tables, result = analyze(run, c, fresh=True, data_root=source)
print(result)""".replace("'__SKILL__'",repr(os.path.relpath(skill_dir,out))))
    for k in ['diagnostics','coefficients','shocks','events','conditional','plans','trades','audit']:
        add("tables["+repr(k)+"]")
    (out/'Research.ipynb').write_text(json.dumps(dict(cells=cells,metadata={'kernelspec':dict(display_name='Python 3',language='python',name='python3')},nbformat=4,nbformat_minor=4),indent=1))
