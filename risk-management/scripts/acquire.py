"""Download declared public CSV series and assemble local month-end panels."""
from pathlib import Path
import argparse, io, json, hashlib, datetime
from urllib.request import urlopen, Request
import pandas as pd
import yaml


def fetch_panel(spec, dest, offline=False):
    base=Path(spec).parent
    cfg=yaml.safe_load(Path(spec).read_text())
    cutoff=pd.Timestamp(cfg['as_of'])
    dest=Path(dest)
    dest.mkdir(exist_ok=True,parents=True)
    cache=dest/'raw'
    cache.mkdir(exist_ok=True)
    cols={}
    logs=[]
    for name,params in cfg['series'].items():
        if not name.isidentifier() or name in cols or name=='month_end' or name.endswith(('_obs_date','_release_date')):
            raise ValueError(name)
        reasons=[]
        for source in params['sources']:
            try:
                url=source['url']
                if url.startswith('https://'):
                    path=cache/(hashlib.sha256(url.encode()).hexdigest()+'.csv')
                    if not path.exists() or (not offline and cfg.get('refresh',False)):
                        if offline:
                            raise ValueError('No cache')
                        with urlopen(Request(url,headers={'User-Agent':'risk_skill/1.0'}),timeout=20) as resp:
                            data=resp.read(20_000_001)
                            if len(data)>20_000_000:
                                raise ValueError('Oversize response')
                    else:
                        data=path.read_bytes()
                else:
                    path=base/url
                    data=path.read_bytes()
                raw=pd.read_csv(io.BytesIO(data),na_values=['.'])
                dates=pd.to_datetime(raw[source['date']])
                release=pd.to_datetime(raw[source['release']]) if source.get('release') else dates
                if dates.isna().any() or (release<dates).any() or release.isna().any():
                    raise ValueError('Invalid release dates')
                obs=pd.DataFrame(dict(value=pd.to_numeric(raw[source['column']],errors='coerce'),
                                      obs=dates,release=release)).dropna()
                obs=obs[obs.release<=cutoff].sort_values('release')
                if obs.empty or obs.release.duplicated().any():
                    raise ValueError('No observations or ambiguous vintage')
                monthly=obs.set_index('release',drop=False).resample('ME')
                avg=params.get('aggregation')=='mean'
                x=monthly.value.mean() if avg else monthly.value.last()
                stamp=monthly.max() if avg else monthly.last()
                op=params['transform']
                z={'level':lambda:x,'return_pct':lambda:100*x.pct_change(fill_method=None),
                   'fx_inverse_pct':lambda:100*(x.shift()/x-1),'diff_bp':lambda:100*x.diff(),
                   'diff':lambda:x.diff()}[op]()
                if z.dropna().empty:
                    raise ValueError('Insufficient data')
                if url.startswith('https://') and (not path.exists() or path.read_bytes()!=data):
                    path.write_bytes(data)
                cols[name]=z
                cols[name+'_obs_date']=stamp.obs.where(z.notna())
                cols[name+'_release_date']=stamp.release.where(z.notna())
                logs.append(dict(series_id=name,source_url=url,unit=params['unit'],transform=op,
                                 last_observation=str(obs.obs.iloc[-1].date()),release=source.get('release') or source['date'],
                                 retrieved_utc=datetime.datetime.fromtimestamp(path.stat().st_mtime,datetime.timezone.utc).isoformat(),
                                 sha256=hashlib.sha256(data).hexdigest(),warnings=' | '.join(reasons)))
                break
            except Exception as exc:
                reasons.append(str(exc))
        else:
            raise ValueError(f'No valid source for {name}: {reasons}')
    frame=pd.DataFrame(cols)
    frame=frame[frame.index<=cutoff]
    sources={r['series_id']:r for r in logs}
    for key,(a,b) in cfg.get('differences',{}).items():
        if key in frame or not key.isidentifier() or sources[a]['unit']!=sources[b]['unit']:
            raise ValueError('Invalid difference or inconsistent units: '+key)
        frame[key]=frame[a]-frame[b]
        for suffix in ('_obs_date','_release_date'):
            frame[key+suffix]=frame[[a+suffix,b+suffix]].max(axis=1).where(frame[key].notna())
        logs.append(dict(series_id=key,source_url=' | '.join(sources[j]['source_url'] for j in (a,b)),
                         unit=sources[a]['unit'],transform=f'{a}-{b}',release='derived',
                         retrieved_utc=max(sources[j]['retrieved_utc'] for j in (a,b)),
                         sha256=hashlib.sha256((sources[a]['sha256']+sources[b]['sha256']).encode()).hexdigest()))
        sources[key]=logs[-1]
    if 'stress' in cfg:
        rule=cfg['stress']
        x=frame[rule['series']]
        flag=rule.get('name','stress')
        if flag in frame or not flag.isidentifier():
            raise ValueError('Invalid or duplicate stress flag')
        frame[flag]=(x>=rule['threshold']).astype(float).where(x.notna())
    frame.index.name='month_end'
    frame.to_csv(dest/'panel.csv')
    pd.DataFrame(logs).to_csv(dest/'sources.csv',index=False)
    (dest/'sources.json').write_text(json.dumps(logs,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('spec')
    p.add_argument('output')
    p.add_argument('--offline',action='store_true')
    opts=p.parse_args()
    fetch_panel(opts.spec,opts.output,opts.offline)
