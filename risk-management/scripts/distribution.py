"""Conditional paths, historical blocks, Gaussian comparisons and fractional tails."""
import numpy as np
import pandas as pd


def simulate(c,df,sc,method=None):
    f = c['factors']
    cfg = c['preferences']['simulation']
    method = method or cfg['method']
    m,n = cfg['months'],cfg['draws']
    rng = np.random.default_rng(cfg['seed'])
    cols = list(f['history'])
    sample = df.copy()
    if f['eligible']:
        sample=sample[sample[f['eligible']]==1]
    sample=sample.dropna(subset=list(f['history'].values())+[f['stress']])
    bad=sample[f['stress']].to_numpy()==1
    a=sample[list(f['history'].values())].to_numpy(float)
    pc=np.array([k in f['percent'] for k in cols])
    if np.any(a[:,pc]<=-100) or bad.sum()<3 or not np.isfinite(a).all():
        raise ValueError('Invalid historical pool')
    a[:,pc]=100*np.log1p(a[:,pc]/100)
    dates=sample.month_end.dt.to_period('M').astype('int64').values
    paths=[]
    for i in range(3):
        center=sc.loc[i,cols].to_numpy(float)
        center[pc]=100*np.log1p(center[pc]/100)
        pool=a if not i else a[bad]
        if method=='bootstrap':
            noise=(pool-pool.mean(0))[rng.integers(0,len(pool),(n,m))]
        elif method=='normal':
            noise=rng.multivariate_normal(np.zeros(len(cols)),np.atleast_2d(np.cov(pool.T)),(n,m))
        elif method=='block':
            b=cfg['block']
            start=np.arange(len(a)-b+1)
            valid=dates[start+b-1]-dates[start]==b-1
            if i:
                valid &= bad[start]
            start=start[valid]
            if not len(start):
                raise ValueError('No consecutive blocks with eligible initial state')
            blocks=a[start[:,None]+np.arange(b)]
            centered=blocks-blocks.mean(0)
            noise=centered[rng.integers(0,len(start),(n,(m+b-1)//b))].reshape(n,-1,len(cols))[:,:m]
        else:
            raise ValueError(method)
        x=(noise+center/m).cumsum(axis=1)
        x[:,:,pc]=100*np.expm1(x[:,:,pc]/100)
        paths.append(x)
    return dict(zip(cols,np.stack(paths).transpose(3,0,1,2))),dict(months=len(a),stress=int(bad.sum()),end=str(sample.month_end.max().date()))


class Tail:
    def __init__(self,gains,conf,limit):
        self.tail=1-conf
        terminal=gains[:,:,-1]
        self.mean=terminal.mean(axis=1)
        self.touch=(gains.min(axis=2)<-limit).mean(axis=1)
        self.end=(terminal<-limit).mean(axis=1)
        self.n=terminal.shape[1]
        order=np.argsort(terminal.ravel())
        self.loss=-terminal.ravel()[order]
        self.group=order//self.n
        self.mass=np.column_stack([np.cumsum(self.group==i) for i in range(3)])
        self.sums=np.column_stack([np.cumsum(self.loss*(self.group==i)) for i in range(3)])

    def evaluate(self,ps):
        ps=np.atleast_2d(ps)
        target=self.tail*self.n
        lo=np.zeros(len(ps),int)
        hi=np.full(len(ps),len(self.loss)-1)
        while np.any(lo<hi):
            mid=(lo+hi)//2
            below=(self.mass[mid]*ps).sum(1)<target-1e-9
            lo=np.where(below,mid+1,lo)
            hi=np.where(below,hi,mid)
        var=self.loss[lo]
        excess=(self.mass[lo]*ps).sum(1)-target
        es=((self.sums[lo]*ps).sum(1)-excess*var)/target
        return pd.DataFrame(dict(var=var,es=es,breach=ps@self.touch,terminal_breach=ps@self.end,mean=ps@self.mean))
