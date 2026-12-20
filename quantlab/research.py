"""Chronological selection, frozen holdout, RD-Agent proposal gate."""
import hashlib,json, itertools, random
from dataclasses import asdict
from .data import exact, integer,strict_json
from .strategy import Strategy
from .paper import run,summary
def split(ds):
    days=ds.days
    if len(days)<8: raise ValueError("at least 8 trading dates")
    # Last quarter held out; neither tuning nor walk-forward candidates use it.
    n=max(2,len(days)//4); development=days[:-n]; holdout=days[-n:]
    def on(ds_days): return tuple(b for b in ds.bars if b.trade_date in ds_days)
    return development,holdout,on
def folds(ds):
    dev,test,on=split(ds)
    # Expanding training window with disjoint later validation segments.
    start=max(2,len(dev)//2)
    step=max(1,(len(dev)-start+2)//3)
    ranges=[]
    for i in range(start,len(dev),step):
        a=dev[:i]; v=dev[i:i+step]
        ranges.append((a,v,on(a),on(v)))
    return ranges,test,on
def score(report):
    # Research objective, not recommendation. Avoid ranking zero-trade strategies highly.
    if report["trade_count"]<3: return -1e12
    return report["net_twd"]-1.5*report["max_drawdown_twd"]
def objective(ds,strategy,risk,provider):
    ranges,_,_=folds(ds)
    vals=[]
    for train_dates,val_dates,train,val in ranges:
        # SMA is deterministic, no fitting; all indicators reset each session.
        report=run(val,strategy,risk,provider)
        vals.append(score(report))
    return sum(vals)/len(vals)
def tune(ds,risk,provider="reference",optimizer="grid",trials=24,seed=42):
    integer(trials,1,200)
    history=[]
    def check(s):
        result=objective(ds,s,risk,provider)
        history.append((result,asdict(s)))
        return result
    if optimizer=="optuna":
        import optuna
        def fn(trial):
            fast=trial.suggest_int("fast",2,12)
            gap=trial.suggest_int("gap",4,32)
            stop=trial.suggest_int("stop",15,45,step=5)
            return check(Strategy(fast,fast+gap,"both",stop,2*stop))
        study=optuna.create_study(direction="maximize",sampler=optuna.samplers.TPESampler(seed=seed))
        study.optimize(fn,n_trials=trials,n_jobs=1)
    elif optimizer=="grid":
        grid=list(itertools.product((3,5,8,12),(15,20,30,40),(15,25,40)))
        random.Random(seed).shuffle(grid)
        for f,l,stop in grid[:trials]: check(Strategy(f,l,"both",stop,2*stop))
    else: raise ValueError("unknown optimizer")
    best=max(history,key=lambda x:x[0])
    if best[0]<=-1e12: raise ValueError("no sufficiently active candidate")
    s=Strategy.parse(best[1]); ranges,test,on=folds(ds)
    validation=[dict(train_dates=a,validation_dates=v,metrics=summary(run(b,s,risk,provider))) for a,v,_,b in ranges]
    # Record the selected version BEFORE evaluating holdout separately.
    return dict(schema="tmf-selection-v1",data_sha256=ds.sha256,manifest_sha256=ds.manifest_sha256,provider=provider,optimizer=optimizer,seed=seed,trial_count=len(history),trials=[dict(score=x,strategy=y) for x,y in history],chosen=asdict(s),risk=asdict(risk),selection_score=best[0],validation=validation,holdout_dates=test)
def holdout(ds,selection,risk):
    if selection["schema"]!="tmf-selection-v1" or selection["data_sha256"]!=ds.sha256 or selection["manifest_sha256"]!=ds.manifest_sha256 or selection["risk"]!=asdict(risk): raise ValueError("selection/data/risk mismatch")
    _,test,on=split(ds)
    if selection["holdout_dates"]!=test: raise ValueError("holdout mismatch")
    return run(on(test),Strategy.parse(selection["chosen"]),risk,selection["provider"])
def proposal(path):
    with open(path,"rb") as f: raw=f.read(16385)
    if len(raw)>16384: raise ValueError("proposal too large")
    p=strict_json(raw)
    exact(p,["schema","origin","hypothesis","params"])
    if p["schema"]!="tmf-proposal-v1" or p["origin"] not in ("human","rd-agent-export"): raise ValueError("proposal schema")
    if not isinstance(p["hypothesis"],str) or not 1<=len(p["hypothesis"])<=800: raise ValueError("hypothesis length")
    s=Strategy.parse(p["params"])
    # Never execute hypothesis, model-generated code, command or URLs.
    return dict(status="pending_human_review",origin=p["origin"],hypothesis=p["hypothesis"],params=asdict(s),sha256=hashlib.sha256(raw).hexdigest())
