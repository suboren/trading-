"""Single, private SQLite database for research only. One operator, loopback service."""
import sqlite3, json, hashlib, tempfile, uuid, os
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import asdict
from contextlib import contextmanager
from .data import load, make_demo, Bar, Dataset, exact, strict_json, stamp, integer
from .strategy import Strategy, Risk
from .paper import run,summary
from .research import tune,holdout
from . import __version__
ENGINE="unified_reference_ohlc_v71"
def checked_risk(p):
    exact(p,asdict(Risk()).keys())
    return Risk(**p)
def now(): return datetime.now(timezone.utc).isoformat()
def canonical(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def sha(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
class Conflict(Exception): pass
class Missing(Exception): pass
class Store:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        if self.path.is_symlink(): raise ValueError("database symlink refused")
        if not self.path.exists():
            try:
                fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
            except FileExistsError:pass
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, metadata TEXT NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bars(dataset_id TEXT NOT NULL REFERENCES datasets(id),seq INTEGER NOT NULL,t TEXT NOT NULL,trade_date TEXT NOT NULL,session TEXT NOT NULL,contract TEXT NOT NULL,o INTEGER,h INTEGER,l INTEGER,c INTEGER,v INTEGER,PRIMARY KEY(dataset_id,seq),UNIQUE(dataset_id,t));
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets(id), day TEXT NOT NULL, session TEXT NOT NULL, strategy TEXT NOT NULL,risk TEXT NOT NULL,cursor INTEGER NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,controls TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS commands(session_id TEXT NOT NULL REFERENCES sessions(id),key TEXT NOT NULL,request_hash TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(session_id,key));
            CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,dataset_id TEXT NOT NULL REFERENCES datasets(id),stage TEXT NOT NULL,report TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY,body TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS selections(id TEXT PRIMARY KEY,dataset_id TEXT NOT NULL REFERENCES datasets(id),body TEXT NOT NULL,used INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT,action TEXT NOT NULL,object_id TEXT NOT NULL,at TEXT NOT NULL);
            """)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=8)
        c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON")
        try:
            with c: yield c
        finally:c.close()
    def event(self,c,action,id):
        c.execute("INSERT INTO audit(action,object_id,at) VALUES(?,?,?)",(action,id,now()))
    def insert(self,ds):
        id=sha([ds.sha256,ds.manifest_sha256])
        m=dict(id=id,source_kind=ds.source_kind,source=ds.source,contract=ds.contract,activation=ds.activation.isoformat(),expiry=ds.expiry.isoformat(),data_sha256=ds.sha256,manifest_sha256=ds.manifest_sha256,bar_minutes=ds.bar_minutes,bar_count=len(ds.bars),windows=[dict(trade_date=d,session=s) for d,s in sorted({(b.trade_date,b.session) for b in ds.bars})])
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM datasets WHERE id=?",(id,)).fetchone():return m
            c.execute("INSERT INTO datasets VALUES(?,?,?)",(id,canonical(m),now()))
            c.executemany("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?)",((id,i,b.end.isoformat(),b.trade_date,b.session,b.contract,b.o,b.h,b.l,b.c,b.v) for i,b in enumerate(ds.bars)))
            self.event(c,"dataset_import",id)
        return m
    def ingest(self,csv_text,manifest):
        if not isinstance(csv_text,str) or not isinstance(manifest,dict):raise ValueError("CSV and manifest required")
        # input CSV is encoded exactly UTF-8; no normalization, hash must match.
        raw=csv_text.encode("utf-8")
        if len(raw)>8*1024*1024:raise ValueError("CSV exceeds 8 MB")
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"bars.csv";b=Path(d)/"manifest.json";a.write_bytes(raw);b.write_text(canonical(manifest),encoding="utf-8")
            return self.insert(load(a,b))
    def demo(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=make_demo(Path(d)/"demo")
            return self.ingest(a.read_bytes().decode("utf-8"),json.loads(b.read_text()))
    def list(self):
        with self.db() as c:return [json.loads(r["metadata"]) for r in c.execute("SELECT metadata FROM datasets ORDER BY created DESC LIMIT 100")]
    def dataset(self,c,id,day=None,session=None):
        row=c.execute("SELECT metadata FROM datasets WHERE id=?",(id,)).fetchone()
        if not row:raise Missing("dataset not found")
        m=json.loads(row["metadata"])
        query="SELECT * FROM bars WHERE dataset_id=?";args=[id]
        if day is not None:query+=" AND trade_date=? AND session=?";args.extend([day,session])
        rows=c.execute(query+" ORDER BY seq",args)
        bars=tuple(Bar(stamp(r["t"]),r["trade_date"],r["session"],r["contract"],r["o"],r["h"],r["l"],r["c"],r["v"]) for r in rows)
        if not bars:raise Missing("no bars in requested session")
        return Dataset(bars,m["data_sha256"],m["source_kind"],m["source"],m["contract"],stamp(m["activation"]),stamp(m["expiry"]),m["manifest_sha256"],m.get("bar_minutes",1))
    def create(self,p):
        exact(p,["dataset_id","trade_date","session","strategy","risk"])
        s=Strategy.parse(p["strategy"]);r=checked_risk(p["risk"]);id=uuid.uuid4().hex
        if p["session"] not in ("day","night"):raise ValueError("session")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            self.dataset(c,p["dataset_id"],p["trade_date"],p["session"])
            c.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?,?,?,?,?)",(id,p["dataset_id"],p["trade_date"],p["session"],canonical(asdict(s)),canonical(asdict(r)),0,0,"READY","[]",now()))
            self.event(c,"replay_create",id)
            return self.snapshot(c,id)
    def snapshot(self,c,id,view=None):
        row=c.execute("SELECT * FROM sessions WHERE id=?",(id,)).fetchone()
        if not row:raise Missing("replay not found")
        ds=self.dataset(c,row["dataset_id"],row["day"],row["session"])
        s=Strategy.parse(json.loads(row["strategy"]));r=Risk(**json.loads(row["risk"]))
        state=dict(row) if view is None else view
        n=state["cursor"]
        p=run(ds.bars,s,r,cursor=n,controls=json.loads(state["controls"]))
        return dict(id=id,engine=ENGINE,paper_only=True,source_kind=ds.source_kind,source=ds.source,contract=ds.contract,bar_minutes=ds.bar_minutes,dataset_id=row["dataset_id"],trade_date=row["day"],session=row["session"],cursor=n,total_bars=len(ds.bars),revision=state["revision"],status=state["status"],strategy=asdict(s),risk=asdict(r),controls=json.loads(state["controls"]),bars=[dict(timestamp=b.end.isoformat(),open=b.o,high=b.h,low=b.l,close=b.c,volume=b.v) for b in ds.bars[:n]],result=p)
    def get(self,id):
        with self.db() as c:return self.snapshot(c,id)
    def command(self,id,p):
        exact(p,["key","expected_revision","action","n"])
        if not isinstance(p["key"],str) or len(p["key"])!=32 or any(x not in "0123456789abcdef" for x in p["key"]):raise ValueError("command key")
        rev=integer(p["expected_revision"],0,1000000); action=p["action"]
        if action not in ("ADVANCE","STOP_NEW","RESUME","FLATTEN_HALT"):raise ValueError("action")
        n=integer(p["n"],1,100) if action=="ADVANCE" else integer(p["n"],0,0)
        h=sha(p)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT request_hash,result FROM commands WHERE session_id=? AND key=?",(id,p["key"])).fetchone()
            if old:
                if old["request_hash"]!=h:raise Conflict("idempotency key reused with different payload")
                return self.snapshot(c,id,json.loads(old["result"]))
            snap=self.snapshot(c,id)
            if snap["revision"]!=rev:raise Conflict("revision mismatch; reload snapshot")
            if snap["status"] in ("ENDED","HALTED"):raise Conflict("session ended")
            cursor=snap["cursor"];controls=snap["controls"]
            if action=="ADVANCE":
                cursor=min(cursor+n,snap["total_bars"]);st="ENDED" if cursor==snap["total_bars"] else "PAUSED"
            else:
                controls.append([cursor,action]);st="HALTED" if action=="FLATTEN_HALT" else "PAUSED"
            c.execute("UPDATE sessions SET cursor=?,revision=?,status=?,controls=? WHERE id=?",(cursor,rev+1,st,canonical(controls),id))
            response=self.snapshot(c,id)
            c.execute("INSERT INTO commands VALUES(?,?,?,?)",(id,p["key"],h,canonical(dict(cursor=cursor,revision=rev+1,status=st,controls=canonical(controls)))))
            self.event(c,action,id)
            return response
    def batch(self,p):
        exact(p,["dataset_id","strategy","risk","trade_date","session"])
        s=Strategy.parse(p["strategy"]);r=checked_risk(p["risk"])
        # All-sample research, not holdout. Same strategy and exact same ledger as Replay.
        with self.db() as c:
            ds=self.dataset(c,p["dataset_id"],p["trade_date"],p["session"]) if p["trade_date"] is not None else self.dataset(c,p["dataset_id"])
            report=self.report(ds,p["dataset_id"],s,r,"exploratory",run(ds.bars,s,r))
            return self.save_report(c,report)
    def report(self,ds,id,s,r,stage,result):
        return dict(id=uuid.uuid4().hex,engine=ENGINE,paper_only=True,dataset_id=id,source_kind=ds.source_kind,source=ds.source,contract=ds.contract,bar_minutes=ds.bar_minutes,stage=stage,strategy=asdict(s),risk=asdict(r),result=result,created=now())
    def save_report(self,c,report):
        c.execute("INSERT INTO experiments VALUES(?,?,?,?,?)",(report["id"],report["dataset_id"],report["stage"],canonical(report),report["created"]))
        self.event(c,"experiment",report["id"]);return report
    def optimize(self,p):
        exact(p,["dataset_id","risk","trials","optimizer"]+["provider"] if isinstance(p,dict) and "provider" in p else ["dataset_id","risk","trials","optimizer"])
        provider=p.get("provider","reference")
        if provider not in ("reference","vectorbt"):raise ValueError("provider")
        r=checked_risk(p["risk"]);integer(p["trials"],1,24)
        if p["optimizer"] not in ("grid","optuna"):raise ValueError("optimizer")
        with self.db() as c:
            ds=self.dataset(c,p["dataset_id"])
            selection=tune(ds,r,provider=provider,optimizer=p["optimizer"],trials=p["trials"])
            id=sha([p["dataset_id"],selection])
            c.execute("INSERT OR IGNORE INTO selections VALUES(?,?,?,0,?)",(id,p["dataset_id"],canonical(selection),now()))
            self.event(c,"selection",id)
            used=bool(c.execute("SELECT used FROM selections WHERE id=?",(id,)).fetchone()[0])
            return dict(id=id,used=used,chosen=selection["chosen"],trial_count=selection["trial_count"],optimizer=selection["optimizer"],validation=selection["validation"],holdout_dates=selection["holdout_dates"])
    def unseal(self,p):
        exact(p,["selection_id"])
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM selections WHERE id=?",(p["selection_id"],)).fetchone()
            if not row:raise Missing("selection not found")
            # One holdout per DATASET, not per tuned configuration, including restarts.
            if c.execute("SELECT 1 FROM selections WHERE dataset_id=? AND used=1",(row["dataset_id"],)).fetchone():raise Conflict("dataset holdout already opened")
            selection=json.loads(row["body"]); ds=self.dataset(c,row["dataset_id"]);r=Risk(**selection["risk"]);s=Strategy.parse(selection["chosen"])
            result=holdout(ds,selection,r);c.execute("UPDATE selections SET used=1 WHERE id=?",(row["id"],))
            return self.save_report(c,self.report(ds,row["dataset_id"],s,r,"holdout",result))
    def proposal(self,p):
        exact(p,["hypothesis","params","origin"]);s=Strategy.parse(p["params"])
        if not isinstance(p["hypothesis"],str) or not 1<=len(p["hypothesis"])<=800 or p["origin"] not in ("human","rd-agent-export"):raise ValueError("proposal")
        id=sha(p)
        with self.db() as c:
            c.execute("INSERT OR IGNORE INTO proposals VALUES(?,?,?,?)",(id,canonical(p),"pending",now()))
            return dict(id=id,status=c.execute("SELECT status FROM proposals WHERE id=?",(id,)).fetchone()[0],params=asdict(s))
    def review(self,p):
        exact(p,["id","decision"])
        if p["decision"] not in ("approved","rejected"):raise ValueError("decision")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM proposals WHERE id=?",(p["id"],)).fetchone()
            if not row:raise Missing("proposal")
            if row["status"]!="pending":raise Conflict("already reviewed")
            c.execute("UPDATE proposals SET status=? WHERE id=?",(p["decision"],p["id"]))
            self.event(c,"review_"+p["decision"],p["id"])
            return dict(id=p["id"],status=p["decision"],params=json.loads(row["body"])["params"])
    def native_audit(self,p):
        exact(p,["dataset_id"])
        from .native_replay import audit
        with self.db() as c:
            ds=self.dataset(c,p["dataset_id"])
            result=audit(ds)
            report=dict(id=uuid.uuid4().hex,engine="nautilus_native_bar_observer",paper_only=True,dataset_id=p["dataset_id"],source_kind=ds.source_kind,source=ds.source,contract=ds.contract,bar_minutes=ds.bar_minutes,stage="native_audit",result=result,created=now())
            return self.save_report(c,report)
    def history(self):
        with self.db() as c:
            return dict(experiments=[dict(id=r["id"],dataset_id=r["dataset_id"],stage=r["stage"],created=r["created"]) for r in c.execute("SELECT id,dataset_id,stage,created FROM experiments ORDER BY created DESC LIMIT 100")],
              sessions=[dict(r) for r in c.execute("SELECT id,dataset_id,day,session,cursor,revision,status,created FROM sessions ORDER BY created DESC LIMIT 100")],
              proposals=[dict(id=r["id"],status=r["status"],body=json.loads(r["body"])) for r in c.execute("SELECT * FROM proposals ORDER BY created DESC LIMIT 100")])
    def get_report(self,id):
        with self.db() as c:
            r=c.execute("SELECT report FROM experiments WHERE id=?",(id,)).fetchone()
            if not r:raise Missing("report")
            return json.loads(r["report"])
