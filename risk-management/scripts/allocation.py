"""Constrained long-only grid, hedge payoffs, and exact mixture risk."""
from itertools import product
import numpy as np
import pandas as pd
from distribution import Tail
from transmission import priced

KINDS = {'EquityFuture','Put','PutSpread','FXForward','NDF','FXOption','TreasuryFuture','IRS',
         'VIXFuture','VIXCall','CDS','CDX','CommodityFuture','CommodityOption'}


def payoff(h,drivers,path=False):
    k=h['kind']
    move=drivers[h['factor']]/100
    side=h['side']
    if k in ('FXForward','NDF'):
        elapsed=np.arange(1,move.shape[-1]+1)/move.shape[-1] if path else 1.
        unit=move-(h['strike']-1)*elapsed
    elif k in ('Put','PutSpread','VIXCall','FXOption','CommodityOption'):
        sign=1 if k=='VIXCall' or (k in ('FXOption','CommodityOption') and h.get('call',False)) else -1
        unit=np.maximum(0,sign*(1+move-h['strike']))
        if k=='PutSpread':
            unit-=np.maximum(0,h['lower']-1-move)
    elif k in ('IRS','CDS','CDX'):
        unit=h['duration']*move/100
    elif k.endswith('Future'):
        unit=move
    else:
        raise ValueError(k)
    return h['notional']*side*unit


def grid(assets,step):
    units=round(1/step)
    if abs(units*step-1)>1e-8:
        raise ValueError('Step must divide 1')
    ranges=[range(int(np.ceil(a['bounds'][0]*units-1e-8)),int(np.floor(a['bounds'][1]*units+1e-8))+1) for a in assets]
    for x in product(*ranges[:-1]):
        last=units-sum(x)
        if last in ranges[-1]:
            yield np.array([*x,last])/units


def stats(gains,c):
    p=c['preferences']
    return Tail(gains,p['simulation']['confidence'],p['loss_limit'])


def choose(frame,p):
    good=frame[frame.feasible]
    if good.empty:
        return None
    key={'baseline':'s0','expected':'mean','es':'es','utility':'utility'}[p['objective']]
    return good.sort_values([key,'es' if key!='es' else 'fee'],ascending=[key=='es',True]).iloc[0]


def optimize(c,sc,path_factors):
    a=c['portfolio']['assets']
    p=c['preferences']
    probs=np.array(c['scenarios']['probabilities'])
    w0=np.array([s['weight'] for s in a])
    fees=np.array([s['fee_bp']*.0001 for s in a])
    matrix=priced(a,{k:sc[k].values for k in sc.columns[2:]})
    paths=priced(a,path_factors)
    contracts=c['hedging']['contracts']
    options=[(None,0.,0.,0.,0.)]
    for h in contracts:
        cost=h['notional']*(h['premium']+h['fee_bp']*.0001)
        options.append((h,cost,h['notional']*h['margin'],payoff(h,sc),payoff(h,path_factors,True)))
    def compute(w,i):
        h,cost,margin,extra,hpaths=options[i]
        turn=abs(w-w0).sum()/2
        fee=abs(w-w0)@fees+cost
        cash=w[-1]-fee-margin
        pnl=matrix@w-fee+extra
        g=paths@w-fee+hpaths
        metrics=stats(g,c).evaluate(probs).iloc[0].to_dict()
        gap=abs(w[p['pair'][0]]-w[p['pair'][1]]) if p['pair'] else 0.
        limits=dict(var=metrics['var']-p['max_var'],s1=-pnl[1]-p['max_s1'],s2=-pnl[2]-p['max_s2'],
                    turnover=turn-p['turnover'],cash=p['min_cash']-cash,gap=gap-p['gap'])
        if p['min_expected'] is not None:
            limits['mean']=p['min_expected']-metrics['mean']
        violations=[k for k,v in limits.items() if v>1e-10]
        row=dict(contract=i,hedge=h['kind'] if h else 'spot',fee=fee,margin=margin,cash=cash,turnover=turn,
                 s0=pnl[0],s1=pnl[1],s2=pnl[2],**metrics,utility=metrics['mean']-p['risk_aversion']*metrics['es'],
                 feasible=not violations,violations=','.join(violations),**{f'w{j}':v for j,v in enumerate(w)})
        return row,g,np.asarray(pnl)
    candidates=[]
    for w in grid(a,p['grid']):
        for i in range(len(options)):
            row,_,_=compute(w,i)
            candidates.append(row)
    if not candidates:
        raise ValueError('No grid point fits position bounds. Review bounds and grid step.')
    cand=pd.DataFrame(candidates)
    spot=choose(cand[cand.contract==0],p)
    records,series,events={},{},{}
    def add(name,w,index):
        records[name],series[name],events[name]=compute(w,index)
    add('initial',w0,0)
    keys=[f'w{j}' for j in range(len(a))]
    if spot is not None:
        w=spot[keys].to_numpy(float)
        add('spot',w,0)
        for i in range(1,len(options)):
            add('overlay'+str(i),w,i)
        eligible=[k for k,r in records.items() if k!='initial' and r['feasible']]
        selected=min(eligible,key=lambda k:records[k]['es'])
    else:
        both=choose(cand,p)
        selected=None
        if both is not None:
            selected='joint'
            add(selected,both[keys].to_numpy(float),int(both.contract))
    summary=pd.DataFrame.from_dict(records,orient='index').rename_axis('plan').reset_index()
    details=sc[['id','name']].copy()
    for j,asset in enumerate(a):
        details[asset['name']]=matrix[:,j]*w0[j]
    for k,e in events.items():
        details[k]=e
    trades=[]
    if selected:
        final=records[selected]
        for j,asset in enumerate(a):
            delta=final[keys[j]]-w0[j]
            trades.append(dict(asset=asset['name'],proxy=asset['proxy'],initial=w0[j],target=final[keys[j]],
                               trade_m=delta*c['portfolio']['nav_m'],fee_m=abs(delta)*fees[j]*c['portfolio']['nav_m']))
    return summary,cand,details,pd.DataFrame(trades,columns=['asset','proxy','initial','target','trade_m','fee_m']),series,selected,matrix


def sensitivity(c,series):
    weights=np.array([[i,j,20-i-j] for i in range(21) for j in range(21-i)])/20
    summary=[]
    conditional=[]
    fans=[]
    for k,g in series.items():
        calc=stats(g,c)
        table=calc.evaluate(weights)
        table[['p0','p1','p2']]=weights
        table['plan']=k
        summary.append(table)
        cond=calc.evaluate(np.eye(3))
        cond['plan']=k
        cond['id']=['S0','S1','S2']
        conditional.append(cond)
        for i in range(3):
            vals=np.column_stack([np.ones(g.shape[1]),1+g[i]])
            fan=pd.DataFrame(np.quantile(vals,[.05,.25,.5,.75,.95],axis=0).T,columns=['p05','p25','p50','p75','p95'])
            fan['month']=np.arange(len(fan))
            fan['plan']=k
            fan['id']='S'+str(i)
            fans.append(fan)
    return tuple(pd.concat(arr,ignore_index=True) for arr in (summary,conditional,fans))
