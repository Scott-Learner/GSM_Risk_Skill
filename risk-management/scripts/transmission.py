"""Estimate conditional sensitivities and reprice from primary drivers only."""
import numpy as np
import pandas as pd
from scipy.stats import t, chi2


def read_monthly(path, cutoff):
    df = pd.read_csv(path, parse_dates=['month_end'])
    if df.month_end.isna().any() or df.month_end.duplicated().any():
        raise ValueError("Missing or duplicate date")
    df = df[df.month_end <= pd.Timestamp(cutoff)].sort_values('month_end').copy()
    for col in df.columns:
        if col.endswith(('_release_date', '_obs_date')):
            if (pd.to_datetime(df[col]) > df.month_end).any():
                raise ValueError(f"Future observation: {col}")
    for key in ('h','r'):
        if key+'_release_date' in df and (df[key].notna() & df[key+'_release_date'].isna()).any():
            raise ValueError('Missing release date: '+key)
    return df


def feature(row, key):
    if '-' in key:
        a,b = key.split('-')
        return row[a]-row[b]
    if '*' in key:
        a,b = key.split('*')
        return row[a]*row[b]
    return row[key]


def regress(df, spec, cfg, stress, tag):
    y, terms = spec['target'],spec['terms']
    z = pd.DataFrame({term:feature(df,term) for term in terms})
    z.insert(0,'const',1.)
    idx = z.dropna().index.intersection(df[y].dropna().index)
    x, v = z.loc[idx].to_numpy(float),df.loc[idx,y].to_numpy(float)
    n,k = x.shape
    if n < max(k+6,12) or np.linalg.matrix_rank(x) < k or not np.isfinite(v).all():
        raise ValueError(f"Insufficient or singular sample: {y}")
    beta = np.linalg.lstsq(x,v,rcond=None)[0]
    u = v-x@beta
    g = x*u[:,None]
    bread = np.linalg.inv(x.T@x)
    meat = g.T@g
    lag = min(n-1,cfg['hac_lags'])
    for j in range(1,lag+1):
        cross = g[j:].T@g[:-j]
        meat += (1-j/(lag+1))*(cross+cross.T)
    se = np.sqrt(np.maximum(0,np.diag(bread@meat@bread)*n/(n-k)))
    p = 2*t.sf(abs(beta)/np.maximum(se,1e-14), n-k)
    start = max(k+3,int(n*cfg['train_fraction']))
    if start>=n:
        raise ValueError("No validation sample")
    errors = []
    for i in range(start,n):
        if np.linalg.matrix_rank(x[:i])<k:
            raise ValueError(f"Singular training window: {y}")
        errors.append(v[i]-x[i]@np.linalg.lstsq(x[:i],v[:i],rcond=None)[0])
    e = np.asarray(errors)
    bad = df.loc[idx[start:],stress].to_numpy()==1
    rsq = lambda a,b: 1-np.sum(b**2)/max(np.sum((a-a.mean())**2),1e-18)
    bp = n*rsq(u**2,u**2-x@np.linalg.lstsq(x,u**2,rcond=None)[0])
    corr = np.atleast_2d(np.corrcoef(x[:,1:],rowvar=False))
    out = dict(model=tag,target=y,n=n,r2=rsq(v,u),mae=abs(e).mean(),rmse=np.sqrt((e**2).mean()),
               stress_mae=abs(e[bad]).mean() if bad.any() else None,oos=len(e),bp_p=chi2.sf(bp,k-1),
               dw=(np.diff(u)**2).sum()/max(u@u,1e-18),max_vif=np.diag(np.linalg.inv(corr)).max(),
               slope_drift=np.linalg.norm(beta[1:]-np.linalg.lstsq(x[:start],v[:start],rcond=None)[0][1:]),
               first=str(df.loc[idx[0],'month_end'].date()),last=str(df.loc[idx[-1],'month_end'].date()))
    coef = [dict(model=tag,target=y,term=a,beta=b,hac_se=s,hac_p=pv) for a,b,s,pv in zip(z,beta,se,p)]
    return beta,coef,out


def fit(df,c):
    cfg = c['models']
    main,coefs,checks = {},[],[]
    for i,spec in enumerate(cfg['equations']+cfg['alternatives']):
        use = i<len(cfg['equations'])
        tag = 'main' if use else 'alt'+str(i-len(cfg['equations'])+1)
        if set(spec)-{'target','terms','base'} or (not use and 'base' in spec):
            raise ValueError('Only equation terms and structural anchors allowed')
        y = spec['target']
        try:
            b,rows,diag = regress(df,spec,cfg,c['factors']['stress'],tag)
        except (ValueError,KeyError,np.linalg.LinAlgError) as exc:
            if use:
                raise
            checks.append(dict(model=tag,target=y,error=str(exc)))
            continue
        if use:
            if y in main:
                raise ValueError('Duplicate target')
            main[y]=b
        coefs.extend(rows)
        checks.append(diag)
    return main,pd.DataFrame(coefs),pd.DataFrame(checks)


def transmit(c,betas,cases=None):
    specs = c['models']['equations']
    outputs = set(betas)
    raw = c['scenarios']['cases']
    expected = set(raw[0]['drivers'])
    if outputs & expected:
        raise ValueError('Computed values cannot be scenario inputs')
    result = []
    for item in (cases or raw):
        if set(item)!={'id','name','drivers'} or set(item['drivers'])!=expected:
            raise ValueError('Only declared external shocks are accepted')
        row = dict(item['drivers'])
        if not np.isfinite(list(row.values())).all():
            raise ValueError('Invalid shock')
        for spec in specs:
            y = spec['target']
            b = betas[y]
            x = np.array([feature(row,k) for k in spec['terms']])
            if 'base' in spec:
                base = result[0] if result else row
                ref = np.array([feature(base,k) for k in spec['terms']])
                row[y] = spec['base'] + (x-ref)@b[1:]
            else:
                row[y] = b[0]+x@b[1:]
        if any(row[k]<=-100 for k in c['factors']['percent'] if k in row):
            raise ValueError('Price must remain positive')
        result.append(dict(id=item['id'],name=item['name'],**row))
    return pd.DataFrame(result)


def priced(assets, factors):
    values = []
    for asset in assets:
        k = asset['factor']
        if asset['kind']=='cash':
            g = np.ones_like(next(iter(factors.values())),dtype=float)
        elif asset['kind']=='price':
            g = 1+factors[k]/100
        elif asset['kind']=='yield':
            g = 1-asset['duration']*factors[k]/10000
        else:
            raise ValueError('Unsupported asset')
        if asset['fx']:
            g = g*(1+factors[asset['fx']]/100)
        values.append(g-1)
    return np.stack(values,axis=-1)


def range_check(c,df,betas):
    import copy
    cases = copy.deepcopy(c['scenarios']['cases'])
    logs=[]
    for k in cases[0]['drivers']:
        vals = df[k]
        observed = ((1+vals/100).rolling(12).apply(np.prod,raw=True)-1)*100 if k in c['factors']['percent'] else vals.rolling(12).sum()
        obs=observed.dropna()
        if obs.empty:
            raise ValueError("No rolling annual history for "+k)
        for item in cases:
            a = item['drivers'][k]
            b = float(np.clip(a,obs.min(),obs.max()))
            logs.append(dict(id=item['id'],factor=k,shock=a,low=obs.min(),high=obs.max(),
                             percentile=100*(obs<=a).mean(),outside=abs(a-b)>1e-7))
            item['drivers'][k] = b
    return pd.DataFrame(logs),transmit(c,betas,cases)
