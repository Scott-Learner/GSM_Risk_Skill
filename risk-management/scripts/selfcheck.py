"""Exercise a fresh installation using throwaway synthetic monthly observations."""
from pathlib import Path
from copy import deepcopy
import argparse
import os
import subprocess
import sys
import tempfile
import numpy as np
import pandas as pd
import yaml
from distribution import simulate
from transmission import transmit, read_monthly
from workflow import load, fingerprints, validate


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--reports',action='store_true',help='Also render PDF, Excel and notebook outputs')
    args=cli.parse_args()
    script=Path(__file__).resolve().with_name('risk_skill.py')
    with tempfile.TemporaryDirectory(prefix='risk-test-') as folder:
        workspace=Path(folder)/'workspace'
        env=dict(os.environ,RISK_WORKSPACE=str(workspace),PYTHONDONTWRITEBYTECODE='1')
        def call(*cmd):
            subprocess.run([sys.executable,str(script),*cmd,'--case','test'],env=env,cwd=folder,check=True)
        call('new')
        case=workspace/'cases/test'
        rng=np.random.default_rng(43)
        market=rng.normal(0.3,4,120)
        rate=rng.normal(0,17,120)
        equity=market*.85-rate*.01+rng.normal(0,1.5,120)
        frame=pd.DataFrame(dict(month_end=pd.date_range('2016-01-31',periods=120,freq='ME'),
                                market=market,rate=rate,equity=equity,stress=(market<-2).astype(int)))
        frame.to_csv(case/'data/panel.csv',index=False)
        pd.DataFrame(dict(series_id=['market','rate','equity'],unit=['percent','bp','percent'],
                          source_url='synthetic',retrieved_utc='2025-12-31',vintage='test')).to_csv(case/'data/sources.csv',index=False)
        prefs=case/'preferences.yaml'
        config=yaml.safe_load(prefs.read_text(encoding='utf8'))
        config['simulation']['draws']=1000
        prefs.write_text(yaml.safe_dump(config),encoding='utf8')
        c=load(case)
        base=fingerprints(case,c)
        short=deepcopy(c)
        short['preferences']['simulation']['months']=7
        altered=fingerprints(case,short)
        assert [k for k in base if base[k]!=altered[k]]==['3','4']
        del short['models']['equations'][0]['base']
        sc=transmit(short,{'equity':np.array([.5,1.,0.])})
        assert sc.equity.iloc[0]==8.5
        raw=simulate(short,frame,sc)[0]
        adj=simulate(short,frame,sc,arithmetic=True)[0]
        z=np.log1p(equity/100)
        ratio=np.mean(np.exp(z-z.mean()))**7
        assert np.allclose(100+raw['equity'][0,:,-1],(100+adj['equity'][0,:,-1])*ratio)
        assert np.array_equal(raw['rate'],adj['rate'])
        invalid=deepcopy(c)
        invalid['preferences']['pair']=[0,len(c['portfolio']['assets'])]
        future=case/'invalid.csv'
        frame.assign(market_release_date=frame.month_end+pd.Timedelta(days=1)).to_csv(future,index=False)
        for test in (lambda:validate(invalid),lambda:read_monthly(future,c['portfolio']['as_of'])):
            try:
                test()
            except ValueError:
                continue
            raise AssertionError('Invalid input accepted')
        call('run',*(() if args.reports else ('--tables-only',)))
        call('whatif','--prob','0.6','0.25','0.15','--tables-only')
        call('verify')
        run=next((case/'runs').iterdir())
        trial=next((case/'trials').iterdir())
        assert pd.read_csv(run/'tables/audit.csv').difference.abs().max()<1e-8
        methods=pd.read_csv(run/'tables/methods.csv').set_index('method')
        assert methods.loc['Jensen:initial','mean']<methods.loc['bootstrap','mean']
        assert pd.read_csv(run/'tables/shocks.csv').equals(pd.read_csv(trial/'tables/shocks.csv'))
        if args.reports:
            assert '未确认草稿' in (run/'reports/Risk_Report.md').read_text(encoding='utf8')
            for name in ['Risk_Report.pdf','Research.xlsx','Research.ipynb']:
                assert (run/'reports'/name).stat().st_size>0
    print('PASS: disposable synthetic portfolio, risk computation, probability change and integrity check.')


if __name__=='__main__':
    main()
