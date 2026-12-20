"""Run from any directory with Python 3.12. No order execution."""
from pathlib import Path
import argparse
import datetime
import json
import shutil
import tempfile
import sys
import yaml
from workflow import (ROOT, SKILL_DIR, NAMES, state, check, load, validate, dump, digest, filesig,
                      identities, fingerprints, act, log, verify_run)
from analysis import analyze


def run(case,c,mode,fresh=False,brief=False):
    st=state(case)
    check(not st['dispute'] or mode=='trial','Unresolved inquiry. Only a labelled trial may run.')
    identity=identities(case,c)
    confirmed=st['gates']==fingerprints(case,c)
    if mode=='run' and st.get('must_recompute'):
        check(identity==st.get('agreed_identity'),'Agreed inputs changed. Reopen inquiry for a new proposal.')
    dest=case/('trials' if mode in ['trial','whatif'] else 'runs')
    dest.mkdir(exist_ok=True)
    key=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dataset=ROOT/'datasets'/identity['data']
    if not dataset.exists():
        dataset.parent.mkdir(exist_ok=True)
        shutil.copytree(case/'data',dataset,ignore=shutil.ignore_patterns('.*'))
    check(digest(filesig(dataset))==identity['data'],'Changed data snapshot')
    tables,meta=analyze(case,c,fresh or st.get('must_recompute',False),dataset)
    print(tables['plans'][['plan','s0','s1','s2','var','es','breach','feasible']].to_string(index=False))
    if meta['selected'] is None:
        print('INFEASIBLE: check constraints and grid. No trades proposed.')
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        root=Path(temp)
        inputs=root/'inputs'
        output=root/'tables'
        reports=root/'reports'
        for d in (inputs,output,reports):
            d.mkdir()
        for k,v in c.items():
            (inputs/(k+'.yaml')).write_text(yaml.safe_dump(v,sort_keys=False,allow_unicode=True),encoding='utf8')
        for k,df in tables.items():
            df.to_csv(output/(k+'.csv'),index=False,encoding='utf-8-sig')
        if not brief:
            from report import render,workbook,notebook
            label={'trial':'异议试算' if st['dispute'] else '研究试算','whatif':'假设试算',
                   'run':'研究稿' if confirmed else '未确认草稿'}[mode]
            render(reports,c,tables,meta,label)
            workbook(reports,tables)
            notebook(reports,SKILL_DIR)
        dump(root/'manifest.json',dict(mode=mode,confirmed=confirmed,identity=identity,info=meta,tables=filesig(output),
             documents=filesig(reports),inputs=filesig(inputs),data_files=filesig(dataset),snapshot=key))
        final=dest/key
        root.rename(final)
    if mode=='trial' and st['dispute']:
        st['trial']=dict(key=key,identity=identity,receipt=digest((final/'manifest.json').read_bytes()))
        log(case,st,'trial',key)
    if mode=='run':
        st.update(last=key,must_recompute=False)
        st.pop('agreed_identity',None)
        st.pop('final',None)
        st.pop('review',None)
        st['receipt']=digest((final/'manifest.json').read_bytes())
        log(case,st,'run',key+' · draft')
    print(final,'| selected',meta['selected'],'| cache',meta['cache'])
    return final


def approve(case,c,cmd,note):
    s=state(case)
    check(not s['dispute'] and not s.get('must_recompute') and s.get('last'),'Resolve and recompute first')
    folder=case/'runs'/s['last']
    mf=verify_run(folder)
    check(digest((folder/'manifest.json').read_bytes())==s['receipt'],'Manifest changed')
    check(mf['identity']==identities(case,c) and mf['documents'],'Run full analysis for current inputs first')
    check(mf.get('confirmed') and s['gates']==fingerprints(case,c),'Confirm gates 1–4 then rerun before review')
    template=yaml.safe_load((SKILL_DIR/'assets/template.yaml').read_text(encoding='utf8'))
    check(all(c['beliefs'][k]!=template['beliefs'][k] for k in ('title','limitations')) and
          c['scenarios']['reason']!=template['scenarios']['reason'],'Replace template assumptions before review')
    check(note.strip(),'Record independent review or user acceptance')
    if cmd=='review':
        s['review']=s['receipt']
    else:
        check(s.get('review')==s['receipt'],'Independent review required')
        s['final']=s['last']
    log(case,s,cmd,note)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices='new status run trial whatif verify confirm dispute discuss propose accept-human accept-ai review finalize'.split())
    parser.add_argument('--case',required=True)
    parser.add_argument('--gate',choices=list('1234'))
    parser.add_argument('--note',default='')
    parser.add_argument('--fresh',action='store_true')
    parser.add_argument('--tables-only',action='store_true')
    parser.add_argument('--prob',nargs=3,type=float)
    args=parser.parse_args()
    check(args.case and args.case not in ['.','..'] and Path(args.case).name==args.case,'Case name only')
    case=ROOT/'cases'/args.case
    cmd=args.action
    if cmd=='new':
        case.mkdir(parents=True,exist_ok=False)
        template=yaml.safe_load((SKILL_DIR/'assets/template.yaml').read_text(encoding='utf8'))
        for name in NAMES:
            (case/(name+'.yaml')).write_text(yaml.safe_dump(template[name],sort_keys=False,allow_unicode=True),encoding='utf8')
        print('Configuration templates:',case)
        (case/'data').mkdir()
        log(case,state(case),'new','Template settings are unconfirmed examples. Replace assumptions and supply a dated dataset.')
        return
    check(case.is_dir(), 'Case not found. Create it with new --case NAME.')
    c=load(case)
    if args.prob is not None:
        check(cmd=='whatif','Probability switch is restricted to whatif')
        c['scenarios']['probabilities']=args.prob
        c['scenarios']['reason']=args.note or '临时敏感性分析，保持原情景与风险约束。'
        validate(c)
    s=state(case)
    if cmd in ['run','trial','whatif']:
        run(case,c,cmd,args.fresh,args.tables_only)
    elif cmd=='status':
        current=fingerprints(case,c)
        valid=[k for k,v in current.items() if s['gates'].get(k)==v]
        print(json.dumps(dict(confirmed=valid,inquiry=s['dispute'],last=s.get('last'),
              approved=s.get('final') if len(valid)==4 else None,recent=s['events'][-4:]),ensure_ascii=False,indent=2))
    elif cmd=='verify':
        check(s.get('last'),'No recorded run to verify')
        folder=case/'runs'/s['last']
        mf=verify_run(folder)
        check(s['receipt']==digest((folder/'manifest.json').read_bytes()),'Receipt mismatch')
        check(filesig(ROOT/'datasets'/mf['identity']['data'])==mf['data_files'],'Data mismatch')
        print('Verified snapshot',s['last'],'| matches current setup:',mf['identity']==identities(case,c))
    elif cmd in ['review','finalize']:
        approve(case,c,cmd,args.note)
    else:
        act(case,c,cmd,args.note,args.gate)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,FileNotFoundError) as exc:
        sys.exit('STOP: '+str(exc))
