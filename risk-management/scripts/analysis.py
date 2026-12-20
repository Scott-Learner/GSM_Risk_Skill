"""Pure analysis steps. Cache keys omit probabilities, holdings and limits for path reuse."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from workflow import check,digest
from transmission import read_monthly,fit,transmit,range_check,priced
from distribution import simulate
from allocation import optimize,sensitivity,stats,payoff


def audit(c,sc,summary,trades,series,selected,events):
    a=c['portfolio']['assets']
    nav=c['portfolio']['nav_m']
    checks=[]
    for i,r in sc.iterrows():
        total=0.
        for item in a:
            val=r[item['factor']] if item['factor'] else 0.
            local=-item['duration']*val*.0001 if item['kind']=='yield' else val*.01
            fx=r[item['fx']]*.01 if item['fx'] else 0.
            amount=item['weight']*(local+fx+fx*local)
            total+=amount
            checks.append((r.id+' / '+item['name'],amount,events.loc[i,item['name']]))
        checks.append((r.id+' total',total,events.loc[i,'initial']))
    ps=c['scenarios']['probabilities']
    alpha=1-c['preferences']['simulation']['confidence']
    for j,row in summary.iterrows():
        x=-series[row.plan][:,:,-1]
        ix=np.argsort(-x.ravel())
        loss=x.ravel()[ix]
        w=np.array(ps)[ix//x.shape[1]]/x.shape[1]
        mass=w.cumsum()
        used=np.clip(alpha-(mass-w),0,w)
        checks.append((row.plan+' ES',float(loss@used/alpha),row.es))
        checks.append((row.plan+' VaR',loss[np.searchsorted(mass,alpha-1e-12)],row['var']))
    if selected:
        row=summary.set_index('plan').loc[selected]
        checks.extend([('weights',trades.target.sum(),1),('net trades',trades.trade_m.sum()/nav,0)])
        cost=trades.fee_m.sum()/nav
        if row.contract:
            h=c['hedging']['contracts'][int(row.contract)-1]
            cost+=h['notional']*(h['fee_bp']/10000+h['premium'])
        checks.extend([('cost',cost,row.fee),('cash',trades.target.iloc[-1]-cost-row.margin,row.cash)])
        check(row.feasible,'Infeasible plan cannot be recommended')
    audit_df=pd.DataFrame(checks,columns=['check','independent','reported'])
    audit_df['difference']=audit_df.independent-audit_df.reported
    check(np.isfinite(audit_df.difference).all() and audit_df.difference.abs().max()<1e-8,'Independent audit failed')
    return audit_df


def analyze(case,c,fresh=False,data_root=None):
    data_root=data_root or case/"data"
    f=c['factors']
    cfg=c['preferences']['simulation']
    files=[data_root/f[k] for k in ('regression','pool')]
    sources=pd.read_csv(data_root/'sources.csv',dtype=str).apply(lambda col:col.str.strip())
    sources=sources.mask(sources.eq(''))
    required={'series_id','source_url','unit','retrieved_utc'}
    for field in sorted(required):
        check(field in sources and sources[field].notna().all(),'Missing sources.csv field: '+field)
    dates=sources.retrieved_utc
    check(pd.to_datetime(dates[dates!='unknown'],format='mixed',utc=True,errors='coerce').notna().all(),
          'Use dated retrieved_utc or explicitly mark unknown')
    check(sources.reindex(columns=['vintage','sha256']).notna().any(axis=1).all(),
          'Each source requires a vintage or sha256')
    releases=set(sources.loc[sources.release.notna(),'series_id']) if 'release' in sources else set()
    df,pool=[read_monthly(file,c['portfolio']['as_of'],releases) for file in files]
    for frame in (df,pool):
        fields={k for k in frame if not k.endswith(('_release_date','_obs_date'))}
        missing=fields-{'month_end',f['stress'],f['eligible']}-set(sources.series_id)
        check(not missing,'Missing sources for '+', '.join(sorted(missing)))
        check(frame[f['stress']].dropna().isin([0,1]).all(),'Stress flags must be binary')
    rates={a['factor'] for a in c['portfolio']['assets'] if a['kind']=='yield'}
    rates.update(h['factor'] for h in c['hedging']['contracts'] if h['kind'] in ('IRS','CDS','CDX'))
    for key,col in f['history'].items():
        check(col in pool,'Missing historical column: '+col)
        if key in f['percent'] or key in rates:
            units=sources.loc[sources.series_id==col,'unit'].str.lower()
            allowed={'percent','%','pct'} if key in f['percent'] else {'bp','bps'}
            check(len(units) and units.isin(allowed).all(),'Check simulation units for '+col)
    cache=case/'.cache'
    cache.mkdir(exist_ok=True)
    code=[digest(Path(__file__).with_name(name+'.py').read_bytes()) for name in ('transmission','distribution','analysis')]
    model_key=digest([digest(files[0].read_bytes()),c['models'],f['stress'],c['portfolio']['as_of'],code])
    mfile=cache/(model_key+'.json')
    tables={}
    used=[]
    if mfile.exists() and (cache/(model_key+".ok")).exists() and not fresh and (cache/(model_key+'.ok')).read_text()==digest(mfile.read_bytes()):
        data=json.loads(mfile.read_text())
        betas={y:np.array(v) for y,v in data['betas'].items()}
        coef,diag=[pd.DataFrame(data[k]) for k in ('coef','diag')]
        used.append('regression')
    else:
        betas,coef,diag=fit(df,c)
        mfile.write_text(json.dumps(dict(betas={k:v.tolist() for k,v in betas.items()},coef=coef.to_dict('records'),diag=diag.to_dict('records'))))
        (cache/(model_key+'.ok')).write_text(digest(mfile.read_bytes()))
    tables.update(coefficients=coef,diagnostics=diag)
    sc=transmit(c,betas)
    tables['shocks']=sc
    tables['historical_ranges'],control=range_check(c,df,betas)
    a=c['portfolio']['assets']
    w=np.array([s['weight'] for s in a])
    control['initial']=priced(a,{k:control[k].values for k in control.columns[2:]})@w
    tables['range_control']=control
    key=digest([code,digest(files[1].read_bytes()),c['portfolio']['as_of'],f,list(f['history']),cfg,sc.iloc[:3].to_dict('records')])
    path=cache/(key+'.npz')
    side=cache/(key+'.meta')
    if not fresh and path.exists() and side.exists() and digest(path.read_bytes())==json.loads(side.read_text())['check']:
        with np.load(path,allow_pickle=False) as z:
            paths={k:z[k] for k in z.files}
        meta=json.loads(side.read_text())['pool']
        used.append('paths')
    else:
        paths,meta=simulate(c,pool,sc)
        np.savez(path,**paths)
        side.write_text(json.dumps(dict(check=digest(path.read_bytes()),pool=meta)))
    summary,candidates,events,trades,series,selected,matrix=optimize(c,sc,paths)
    tables.update(plans=summary,candidates=candidates,events=events,trades=trades)
    tables['asset_shocks']=pd.DataFrame(matrix,columns=[x['name'] for x in a])
    tables['asset_shocks'].insert(0,'id',sc.id)
    tables['sensitivity'],tables['conditional'],tables['fans']=sensitivity(c,series)
    tables['audit']=audit(c,sc,summary,trades,series,selected,events)
    reports=[]
    for method in [cfg['method']]+[m for m in ('bootstrap','block','normal') if m!=cfg['method']]:
        try:
            alt=paths if method==cfg['method'] else simulate(c,pool,sc,method)[0]
            g=priced(a,alt)@w
            row=stats(g,c).evaluate(c['scenarios']['probabilities']).iloc[0].to_dict()
            reports.append(dict(method=method,**row))
        except ValueError as exc:
            if method==cfg['method']:
                raise
            reports.append(dict(method=method,error=str(exc)))
    adjusted=simulate(c,pool,sc,arithmetic=True)[0]
    assets_adj=priced(a,adjusted)
    for plan in ('initial',selected):
        if plan is None:
            continue
        r=summary.set_index('plan').loc[plan]
        weights=np.array([r[f'w{j}'] for j in range(len(a))])
        g=assets_adj@weights-r.fee
        if r.contract:
            g+=payoff(c['hedging']['contracts'][int(r.contract)-1],adjusted,True)
        metrics=stats(g,c).evaluate(c['scenarios']['probabilities']).iloc[0].to_dict()
        reports.append(dict(method='Jensen:'+plan,**metrics))
    tables['methods']=pd.DataFrame(reports)
    # Sweep the same S0-to-S2 stress direction without editing computed returns.
    raw=c['scenarios']['cases']
    steps=np.arange(0,2.001,.01)
    trial=[dict(id=str(i),name='reverse',drivers={k:v+t*(raw[2]['drivers'][k]-v) for k,v in raw[0]['drivers'].items()}) for i,t in enumerate(steps)]
    trial=[r for r in trial if all(r['drivers'].get(k,0)>-100 for k in f['percent'])]
    try:
        reverse=transmit(c,betas,trial)
        tables['reverse']=pd.DataFrame(dict(scale=[steps[int(i)] for i in reverse.id],initial=priced(a,{k:reverse[k].values for k in reverse.columns[2:]})@w))
    except ValueError:
        tables['reverse']=pd.DataFrame(columns=['scale','initial'])
    tables['sources']=sources
    if (data_root/'research_sources.csv').exists():
        tables['research_sources']=pd.read_csv(data_root/'research_sources.csv')
    return tables,dict(selected=selected,pool=meta,cache=used,path_key=key,feasible=int(candidates.feasible.sum()))
