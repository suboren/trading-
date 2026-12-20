"""Declarative strategy contract; no eval, exec, dynamic imports or arbitrary user code."""
from dataclasses import dataclass, asdict
from collections import deque
from .data import exact, integer
@dataclass(frozen=True)
class Strategy:
    fast: int=5
    slow: int=20
    direction: str="both"
    stop_points: int=25
    target_points: int=50
    def __post_init__(self):
        integer(self.fast,2,40); integer(self.slow,3,120)
        if self.fast>=self.slow or self.direction not in ("long","short","both"): raise ValueError("strategy bounds")
        integer(self.stop_points,1,500); integer(self.target_points,1,1000)
    @classmethod
    def parse(cls,p):
        exact(p,["fast","slow","direction","stop_points","target_points"])
        return cls(**p)
@dataclass(frozen=True)
class Risk:
    capital: int=100000
    fee_per_side: int=20
    tax_per_side: int=10
    slip_points: int=1
    max_session_loss: int=1500
    paper_margin: int=25000
    def __post_init__(self):
        integer(self.capital,1000,100000000); integer(self.fee_per_side,0,10000)
        integer(self.tax_per_side,0,10000); integer(self.slip_points,0,100)
        integer(self.max_session_loss,1,self.capital); integer(self.paper_margin,1,self.capital)
        if self.fee_per_side+self.tax_per_side+self.slip_points*10>=self.capital: raise ValueError("costs exceed capital")
def reference_signals(bars,s):
    fast=deque(maxlen=s.fast); slow=deque(maxlen=s.slow); key=None; out=[]
    for b in bars:
        if b.group!=key: fast.clear(); slow.clear(); key=b.group
        fast.append(b.c); slow.append(b.c)
        if len(slow)<s.slow: out.append(0); continue
        diff=sum(fast)*s.slow-sum(slow)*s.fast
        out.append(direction(diff,s))
    return out
def direction(diff,s):
    return 1 if diff>0 and s.direction!="short" else -1 if diff<0 and s.direction!="long" else 0
def vectorbt_signals(bars,s):
    # VectorBT does indicator computation ONLY; common futures ledger handles costs/point value.
    import pandas as pd
    import vectorbt as vbt
    from itertools import groupby
    out=[]
    for _,it in groupby(bars,key=lambda b:b.group):
        xs=pd.Series([b.c for b in it],dtype="float64")
        a=vbt.MA.run(xs,window=s.fast,ewm=False).ma
        z=vbt.MA.run(xs,window=s.slow,ewm=False).ma
        for f,l in zip(a,z):
            out.append(0 if pd.isna(f) or pd.isna(l) or abs(f-l)<1e-8 else direction(f-l,s))
    # Fail closed if native indicators and canonical signal semantics differ.
    if out!=reference_signals(bars,s): raise RuntimeError("VectorBT signal parity failure")
    return out
