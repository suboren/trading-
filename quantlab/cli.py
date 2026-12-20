"""CLI only: no HTTP service, broker adapter, or order routes."""
import argparse, json, sys
from pathlib import Path
from dataclasses import asdict
from .data import load,make_demo,strict_json,read_limited
from .strategy import Strategy,Risk
from .paper import run
from .research import tune,holdout,proposal
from . import __version__
def write(path,value):
    # Exclusive creation prevents accidentally overwriting an experiment.
    with Path(path).open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
def main(argv=None):
    p=argparse.ArgumentParser(description="TMF paper research only")
    sp=p.add_subparsers(dest="command",required=True)
    d=sp.add_parser("demo"); d.add_argument("directory")
    g=sp.add_parser("proposal"); g.add_argument("file"); g.add_argument("--out",required=True)
    for name in ("backtest","tune","holdout","native-audit"):
        q=sp.add_parser(name); q.add_argument("csv"); q.add_argument("manifest"); q.add_argument("--out",required=True)
        if name in ("backtest","tune"):
            q.add_argument("--provider",choices=["reference","vectorbt"],default="reference")
        if name=="backtest": q.add_argument("--strategy")
        if name=="tune":
            q.add_argument("--optimizer",choices=["grid","optuna"],default="grid"); q.add_argument("--trials",type=int,default=24)
        if name=="holdout": q.add_argument("--selection",required=True)
        if name!="native-audit": q.add_argument("--risk")
    a=p.parse_args(argv)
    try:
        if a.command=="demo": print(*(str(x) for x in make_demo(a.directory))); return 0
        if a.command=="proposal": write(a.out,proposal(a.file)); return 0
        ds=load(a.csv,a.manifest)
        risk=Risk(**strict_json(read_limited(a.risk))) if getattr(a,"risk",None) else Risk()
        base=dict(schema="tmf-report-v1",version=__version__,mode="paper_only",source_kind=ds.source_kind,source=ds.source,contract=ds.contract,data_sha256=ds.sha256,manifest_sha256=ds.manifest_sha256)
        if a.command=="tune": value=tune(ds,risk,a.provider,a.optimizer,a.trials)
        elif a.command=="holdout":
            selection=strict_json(read_limited(a.selection))
            value=base|dict(stage="holdout",strategy=selection["chosen"],risk=asdict(risk),result=holdout(ds,selection,risk))
        elif a.command=="native-audit":
            from .native_replay import audit
            value=base|dict(stage="native_audit",result=audit(ds))
        else:
            s=Strategy.parse(strict_json(read_limited(a.strategy))) if a.strategy else Strategy()
            value=base|dict(stage="exploratory_full_sample",strategy=asdict(s),risk=asdict(risk),result=run(ds.bars,s,risk,a.provider))
        write(a.out,value); print("saved",a.out); return 0
    except (ValueError,TypeError,KeyError,OSError,ImportError,RuntimeError) as e:
        print("Research stopped:",type(e).__name__,str(e),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
