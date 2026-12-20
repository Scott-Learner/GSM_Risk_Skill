"""Versioned case inputs and a two-party revision protocol."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import os
import yaml
from allocation import KINDS

SKILL_DIR=Path(__file__).resolve().parents[1]
ROOT=Path(os.environ.get('RISK_WORKSPACE', Path.cwd()/'.risk-workspace')).expanduser().resolve()
NAMES=['portfolio','beliefs','factors','models','scenarios','preferences','hedging']
FIELDS={
'portfolio':'as_of nav_m currency assets',
'beliefs':'title horizon risks limitations',
'factors':'labels percent history pool_note regression pool stress eligible',
'models':'equations alternatives hac_lags train_fraction',
'scenarios':'probabilities reason stories cases',
'preferences':'objective risk_aversion max_var max_s1 max_s2 min_cash turnover pair gap grid loss_limit min_expected simulation',
'hedging':'allowed contracts'}


def check(ok,why):
    if not ok:
        raise ValueError(why)


def dump(path,obj):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    temp.replace(path)


def digest(x):
    raw=x if isinstance(x,bytes) else json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def filesig(folder):
    return {f.name:digest(f.read_bytes()) for f in sorted(folder.glob('*')) if f.is_file() and not f.name.startswith('.')}


def load(case):
    c={name:yaml.safe_load((case/(name+'.yaml')).read_text(encoding='utf8')) for name in NAMES}
    validate(c)
    return c


def validate(c):
    check(set(c)==set(NAMES),'Unknown section')
    for key,names in FIELDS.items():
        check(set(c[key])==set(names.split()),f'Unknown or missing input: {key}')
    digest(c)
    p=c['preferences']
    f=c['factors']
    port=c['portfolio']
    assets=port['assets']
    dt.date.fromisoformat(port['as_of'])
    check(port['nav_m']>0 and len(assets)>1 and assets[-1]['kind']=='cash','Use positive NAV and put base cash last')
    check(len(set(a['name'] for a in assets))==len(assets),'Duplicate asset name')
    for a in assets:
        check(set(a)==set('name proxy kind factor fx duration weight fee_bp bounds'.split()),'Asset inputs only')
        check(a['kind'] in ('cash','price','yield'),'Unknown asset kind')
        check(all(k in f['history'] for k in (a['factor'],a['fx']) if k is not None),'Missing asset history')
        check(0<=a['bounds'][0]<=a['bounds'][1]<=1 and a['weight']>=0 and a['fee_bp']>=0,'Invalid asset or bounds')
        if a['kind']=='cash':
            check(a['fx'] is None and a['factor'] is None,'Only base cash is supported')
        if a['kind']=='price':
            check(a['factor'] in f['percent'],'Price requires percent')
        if a['kind']=='yield':
            check(a['factor'] not in f['percent'] and a['duration']>0,'Yield requires bp and positive duration')
        if a['fx']:
            check(a['fx'] in f['percent'],'FX requires percent')
    check(abs(sum(a['weight'] for a in assets)-1)<1e-9,'Weights must sum to 1')
    for key in ['pool','regression']:
        check(Path(f[key]).name==f[key] and f[key].endswith('.csv'),'Use a local CSV basename')
    sc=c['scenarios']
    prob=sc['probabilities']
    check(len(prob)==3 and min(prob)>=0 and abs(sum(prob)-1)<1e-10,'Three probabilities must sum to 1')
    check(sc['reason'] and len(sc['stories'])==3,'Explain subjective weights and three narratives')
    ids=[r['id'] for r in sc['cases']]
    check(ids[:3]==['S0','S1','S2'] and len(set(ids))==len(ids),'S0, S1 and S2 must appear first')
    check(len({tuple(sorted(r['drivers'])) for r in sc['cases']})==1,'Inconsistent core drivers')
    check(not set(sc['cases'][0]['drivers']).intersection(x['target'] for x in c['models']['equations']),'No derived inputs')
    known=set(sc['cases'][0]['drivers'])
    for eq in c['models']['equations']:
        needs={k for term in eq['terms'] for k in term.replace('*','-').split('-')}
        check(needs<=known and eq['target'] not in known,'Check equation dependencies and order: '+eq['target'])
        known.add(eq['target'])
    check(set(f['history'])<=known,'Missing scenario shocks for simulated factors')
    check(0<c['models']['train_fraction']<1 and c['models']['hac_lags']>=0,'Invalid model settings')
    sim=p['simulation']
    check(set(sim)==set('method seed draws months confidence block'.split()),'Unknown simulation settings')
    check(all(type(sim[k]) is int for k in ('months','draws','block','seed')) and sim['seed']>=0,'Expected integer simulation settings')
    check(sim['method'] in ('bootstrap','normal','block'),'Unknown simulation method')
    check(0<sim['confidence']<1 and sim['draws']>=100 and sim['months']>=1 and sim['block']>=1,'Invalid simulation inputs')
    pair=p['pair']
    if pair is not None:
        check(isinstance(pair,list) and len(pair)==2 and pair[0]!=pair[1] and
              all(type(i) is int and 0<=i<len(assets) for i in pair),'Use two distinct zero-based asset indices')
    check(p['objective'] in ['baseline','expected','es','utility'] and p['risk_aversion']>=0 and 0<p['grid']<=1,'Invalid objective or grid')
    check(all(0<=p[k]<=1 for k in ['max_var','max_s1','max_s2','min_cash','turnover','gap','loss_limit']),'Use fractions of NAV')
    h=c['hedging']
    check(set(h['allowed'])<=KINDS,'Unsupported instrument')
    for item in h['contracts']:
        k=item['kind']
        check(k in h['allowed'] and item['side'] in (-1,1) and item['source'],'Check hedge authorisation, source and direction')
        check(item['tenor_months']==sim['months'],'Match contract and simulation horizons')
        check(0<item['notional']<=1 and min(item['fee_bp'],item['margin'],item['premium'])>=0,'Invalid hedge budget')
        check(item['factor'] in f['history'],'No joint history for hedge')
        check((item['factor'] in f['percent'])==(k not in ['IRS','CDS','CDX']),'Wrong hedge units')
        if k in ('NDF','FXForward'):
            strike=item.get('strike')
            check(type(strike) in (int,float) and strike>0,'Use a positive forward/spot ratio for strike')
        if 'call' in item:
            check(type(item['call']) is bool and (k in ('FXOption','CommodityOption') or
                  (k in ('Put','PutSpread') and not item['call']) or (k=='VIXCall' and item['call'])),
                  'Option direction conflicts with instrument')
        if k in ['VIXFuture','VIXCall','TreasuryFuture','EquityFuture','CommodityFuture']:
            check(item.get('reference')=='contract','Dedicated contract return series required')
        if k in ['Put','PutSpread','VIXCall','FXOption','CommodityOption']:
            check(item['premium']>0 and item['side']==1 and item['strike']>0,'Long options require a premium and strike')
            if k=='PutSpread':
                check(0<item['lower']<item['strike'],'Bad put strikes')
        if k in ['IRS','CDS','CDX']:
            check(item['duration']>0,'Specify swap or spread duration')


def identities(case,c):
    data=filesig(case/'data')
    code={k:v for k,v in filesig(Path(__file__).parent).items() if k.endswith('.py')}
    return dict(inputs=digest(c),data=digest(data),engine=digest(code))


def state(case):
    path=case/'state.json'
    return json.loads(path.read_text()) if path.exists() else dict(gates={},dispute=None,events=[])


def log(case,s,event,note):
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    s['events'].append(dict(time=now,event=event,note=note))
    dump(case/'state.json',s)
    with (case/'decisions.md').open('a',encoding='utf8') as f:
        f.write(f'\n- {now} · **{event}** {note}\n')


def fingerprints(case,c):
    sig=identities(case,c)
    first=digest(c['portfolio'])
    second=digest([first,c['beliefs'],c['models'],c['factors'],sig['data'],sig['engine']])
    third=digest([second,c['scenarios'],c['preferences']['simulation']])
    fourth=digest([third,c['preferences'],c['hedging']])
    return dict(zip('1234',[first,second,third,fourth]))


def technical(case,c):
    f=c['factors']
    computational={k:c[k] for k in ('models','preferences','hedging','portfolio')}
    computational['factors']={k:v for k,v in f.items() if k not in ('pool_note','labels')}
    computational['cases']=[r['drivers'] for r in c['scenarios']['cases']]
    computational['probabilities']=c['scenarios']['probabilities']
    computational['evidence']=[digest((case/'data'/f[k]).read_bytes()) for k in ('regression','pool')]
    computational['engine']=[digest(Path(__file__).with_name(k+'.py').read_bytes()) for k in ('transmission','analysis','allocation','distribution')]
    return digest(computational)


def act(case,c,event,note,gate=None):
    s=state(case)
    d=s['dispute']
    now=identities(case,c)
    check(note.strip(),'Document the reason')
    if event=='dispute':
        check(not d,'An inquiry is already open. Use discuss.')
        s['dispute']=dict(prior=now,prior_model=technical(case,c),reason=note,rounds=0,proposal=None)
        s.pop('trial',None)
        s['gates']={}
        s.pop('final',None)
    elif event=='discuss':
        check(d,'No open inquiry')
        s.pop('trial',None)
        d['rounds']+=1
        d['proposal']=None
        d['agreed']={}
    elif event=='propose':
        check(d and d['rounds']>0,'Discuss evidence and cause before proposing')
        check(technical(case,c)!=d['prior_model'],'Cosmetic changes do not resolve a numerical dispute')
        check(now!=d['prior'],'Revise upstream inputs, code or data and recompute. No direct edit.')
        trial=s.get('trial')
        check(trial and trial['identity']==now,'Recompute and inspect a matching trial first')
        folder=case/'trials'/trial['key']
        verify_run(folder)
        check(digest((folder/'manifest.json').read_bytes())==trial['receipt'],'Trial edited')
        d.update(proposal=now,trial=trial['key'],agreed={})
    elif event in ('accept-human','accept-ai'):
        check(d and d['proposal']==now,'Discuss and submit the exact revised specification first')
        recent=case/'trials'/d['trial']
        verify_run(recent)
        check(digest((recent/'manifest.json').read_bytes())==s['trial']['receipt'],'Trial receipt mismatch')
        d['agreed'][event]=note
        if len(d['agreed'])==2:
            s['dispute']=None
            s['must_recompute']=True
            s['agreed_identity']=now
    elif event=='confirm':
        check(not d,'Resolve inquiry first')
        fp=fingerprints(case,c)
        check(gate in fp and all(s['gates'].get(k)==fp[k] for k in fp if k<gate),'Confirm earlier gates first')
        if s['gates'].get(gate)!=fp[gate]:
            s['gates']={k:v for k,v in s['gates'].items() if k<gate}
            s.pop('review',None)
            s.pop('final',None)
            s['gates'][gate]=fp[gate]
    else:
        raise ValueError(event)
    log(case,s,event+(gate or ''),note)


def verify_run(folder):
    manifest=json.loads((folder/'manifest.json').read_text())
    check(manifest['tables']==filesig(folder/'tables'),'Edited outputs rejected. Recompute from agreed sources.')
    check(manifest['inputs']==filesig(folder/'inputs'),'Snapshot changed')
    check(manifest['documents']==filesig(folder/'reports'),'Report edits require regeneration')
    return manifest
