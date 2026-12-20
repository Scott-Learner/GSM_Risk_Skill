"""Exercise a fresh installation using throwaway synthetic monthly observations."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile
import numpy as np
import pandas as pd
import yaml


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--reports',action='store_true',help='Also render PDF, Excel and notebook outputs')
    args=cli.parse_args()
    script=Path(__file__).resolve().with_name('scale.py')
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
                                market=market,rate=rate,equity=equity,stress25=(market<-2).astype(int)))
        frame.to_csv(case/'data/panel.csv',index=False)
        (case/'data/sources.csv').write_text('series_id,provider\nall,synthetic\n',encoding='utf8')
        prefs=case/'preferences.yaml'
        config=yaml.safe_load(prefs.read_text(encoding='utf8'))
        config['simulation']['draws']=1000
        prefs.write_text(yaml.safe_dump(config),encoding='utf8')
        call('run',*(() if args.reports else ('--tables-only',)))
        call('whatif','--prob','0.6','0.25','0.15','--tables-only')
        call('verify')
        run=next((case/'runs').iterdir())
        trial=next((case/'trials').iterdir())
        assert pd.read_csv(run/'tables/audit.csv').difference.abs().max()<1e-8
        assert pd.read_csv(run/'tables/shocks.csv').equals(pd.read_csv(trial/'tables/shocks.csv'))
        if args.reports:
            for name in ['Risk_Report.pdf','Research.xlsx','Research.ipynb']:
                assert (run/'reports'/name).stat().st_size>0
    print('PASS: disposable synthetic portfolio, risk computation, probability change and integrity check.')


if __name__=='__main__':
    main()
