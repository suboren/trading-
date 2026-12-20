"""Strict 1-minute TMF input. Calendar windows MUST come from a reviewed manifest."""
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo
import csv, hashlib, io, json, math, re, random
TZ = ZoneInfo("Asia/Taipei")
MAX_BYTES = 32 * 1024 * 1024
FIELDS = ["timestamp","trade_date","session","contract","open","high","low","close","volume"]
def digest(b):
    return hashlib.sha256(b).hexdigest()
def strict_json(b):
    def pairs(items):
        out={}
        for k,v in items:
            if k in out: raise ValueError("duplicate JSON key")
            out[k]=v
        return out
    def bad(value): raise ValueError("non-finite JSON")
    return json.loads(b, object_pairs_hook=pairs, parse_constant=bad)
def exact(obj, keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys): raise ValueError("unexpected or missing fields")
def stamp(value):
    dt=datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.second or dt.microsecond: raise ValueError("timezone-aware minute-end timestamp required")
    return dt.astimezone(TZ)
def integer(value,lo,hi):
    if type(value) is not int or not lo<=value<=hi: raise ValueError("integer out of range")
    return value
@dataclass(frozen=True)
class Bar:
    end: datetime
    trade_date: str
    session: str
    contract: str
    o: int
    h: int
    l: int
    c: int
    v: int
    @property
    def group(self): return (self.trade_date,self.session,self.contract)
@dataclass(frozen=True)
class Dataset:
    bars: tuple
    sha256: str
    source_kind: str
    source: str
    contract: str
    activation: datetime
    expiry: datetime
    manifest_sha256: str
    bar_minutes: int=1
    @property
    def days(self): return sorted({b.trade_date for b in self.bars})
def read_limited(path):
    with Path(path).open("rb") as f: 
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError("file too large")
    return raw
def load(csv_path,manifest_path):
    raw=read_limited(csv_path); manifest_raw=read_limited(manifest_path)
    m=strict_json(manifest_raw)
    keys=["schema","source_kind","source","contract","activation","expiry","csv_sha256","windows"]
    exact(m,keys+["bar_minutes"] if isinstance(m,dict) and "bar_minutes" in m else keys)
    interval=integer(m.get("bar_minutes",1),1,5)
    if interval not in (1,5): raise ValueError("bar_minutes must be 1 or 5")
    if m["schema"]!="tmf-bars-v1" or m["source_kind"] not in ("synthetic","historical_unverified"):
        raise ValueError("unknown manifest schema or source")
    if not isinstance(m["source"],str) or not 1<=len(m["source"])<=300: raise ValueError("source required")
    if digest(raw)!=m["csv_sha256"]: raise ValueError("CSV hash mismatch")
    contract=m["contract"]
    if not isinstance(contract,str) or not re.fullmatch(r"TMF20[0-9]{2}(0[1-9]|1[0-2])",contract): raise ValueError("single dated TMF only")
    active,expiry=stamp(m["activation"]),stamp(m["expiry"])
    if active>=expiry or not isinstance(m["windows"],list) or not m["windows"]: raise ValueError("contract dates/windows")
    expected={}
    window_keys=set()
    for w in m["windows"]:
        exact(w,["trade_date","session","start","end"])
        d=date.fromisoformat(w["trade_date"])
        s=w["session"]; a,z=stamp(w["start"]),stamp(w["end"])
        key=(d.isoformat(),s)
        if key in window_keys: raise ValueError("duplicate session")
        window_keys.add(key)
        if s=="day":
            if a.date()!=d or z.date()!=d or a.hour!=8 or a.minute!=45 or (z.hour,z.minute) not in ((13,45),(13,30)):
                raise ValueError("day window outside documented schedule")
        elif s=="night":
            if (a.hour,a.minute)!=(15,0) or (z.hour,z.minute)!=(5,0) or z.date()!=a.date()+timedelta(days=1) or not d>a.date():
                raise ValueError("night window must map to explicitly supplied later trading date")
        else: raise ValueError("unknown session")
        if not active<=a<z<=expiry: raise ValueError("session outside contract lifespan")
        if int((z-a).total_seconds())%(interval*60): raise ValueError("window not divisible by bar interval")
        t=a+timedelta(minutes=interval)
        while t<=z:
            if t in expected: raise ValueError("overlapping windows")
            expected[t]=key
            if len(expected)>250000: raise ValueError("too many minutes")
            t+=timedelta(minutes=interval)
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    if reader.fieldnames!=FIELDS: raise ValueError("CSV header mismatch")
    bars=[]; last=None; last_trade_date=""
    for row in reader:
        if set(row)!=set(FIELDS) or None in row.values(): raise ValueError("CSV row shape")
        t=stamp(row["timestamp"])
        if last is not None and t<=last: raise ValueError("duplicate/out-of-order timestamp")
        last=t
        if row["trade_date"]<last_trade_date: raise ValueError("trading dates must be monotonic")
        last_trade_date=row["trade_date"]
        if expected.pop(t,None)!=(row["trade_date"],row["session"]) or row["contract"]!=contract:
            raise ValueError("bar outside declared calendar or contract")
        o,h,l,c,v=(integer(int(row[k]),1 if k!="volume" else 0,100000000) for k in ("open","high","low","close","volume"))
        if not l<=min(o,c)<=max(o,c)<=h or v<=0: raise ValueError("invalid OHLC or empty bar")
        bars.append(Bar(t,row["trade_date"],row["session"],contract,o,h,l,c,v))
    if expected or not bars: raise ValueError("missing bars; do not interpolate")
    return Dataset(tuple(bars),digest(raw),m["source_kind"],m["source"],contract,active,expiry,digest(manifest_raw),interval)
def make_demo(directory):
    path=Path(directory); path.mkdir(parents=True,exist_ok=False)
    rng=random.Random(42); price=23000; windows=[]; buf=io.StringIO(newline="")
    writer=csv.writer(buf); writer.writerow(FIELDS)
    day=date(2026,11,2); n=0
    while n<12:
        if day.weekday()<5:
            a=datetime(day.year,day.month,day.day,8,45,tzinfo=TZ); z=a+timedelta(hours=5)
            windows.append(dict(trade_date=day.isoformat(),session="day",start=a.isoformat(),end=z.isoformat()))
            for i in range(1,301):
                op=price
                price=max(100,op+rng.randint(-9,9)+(2 if (i//45+n)%2==0 else -2))
                writer.writerow([(a+timedelta(minutes=i)).isoformat(),day.isoformat(),"day","TMF202612",op,max(op,price)+rng.randint(0,3),min(op,price)-rng.randint(0,3),price,rng.randint(2,80)])
            n+=1
        day+=timedelta(days=1)
    raw=buf.getvalue().encode()
    m=dict(schema="tmf-bars-v1",source_kind="synthetic",source="Deterministic random fixture; NOT market data",contract="TMF202612",activation="2026-10-01T08:45:00+08:00",expiry="2026-12-16T13:30:00+08:00",csv_sha256=digest(raw),windows=windows)
    (path/"bars.csv").write_bytes(raw)
    (path/"manifest.json").write_text(json.dumps(m,indent=2),encoding="utf-8")
    return path/"bars.csv",path/"manifest.json"
