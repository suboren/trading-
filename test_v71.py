import unittest,tempfile,json,uuid,sqlite3,threading,urllib.request,urllib.error
from pathlib import Path
from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor
from quantlab.store import Store,Conflict
from quantlab.strategy import Strategy,Risk
from quantlab.data import load,make_demo
from quantlab.http_api import dispatch
from import_tmf5 import convert
import bridge
def key():return uuid.uuid4().hex
class UnifiedTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.store=Store(self.root/"private"/"one.sqlite3");self.d=self.store.demo()
        self.p=dict(dataset_id=self.d["id"],trade_date=self.d["windows"][0]["trade_date"],session="day",strategy=asdict(Strategy()),risk=asdict(Risk()))
    def cmd(self,s,action="ADVANCE",n=1,k=None):
        return self.store.command(s["id"],dict(key=k or key(),expected_revision=s["revision"],action=action,n=n))
    def test_single_database_dedupe_restart(self):
        self.assertEqual(self.d,self.store.demo()); self.assertEqual(len(self.store.list()),1)
        s=self.store.create(self.p);s=self.cmd(s,n=20)
        reboot=Store(self.store.path);self.assertEqual(reboot.get(s["id"]),s)
        with reboot.db() as c: self.assertEqual(c.execute("SELECT count(*) FROM bars").fetchone()[0],3600)
    def test_replay_batch_parity(self):
        s=self.store.create(self.p)
        self.assertEqual(s["bars"],[]);self.assertEqual(s["result"]["trades"],[])
        for _ in range(3):s=self.cmd(s,n=100)
        b=self.store.batch(self.p)
        self.assertEqual(s["status"],"ENDED");self.assertEqual(s["result"],b["result"])
        self.assertEqual(s["engine"],b["engine"])
    def test_prefix_no_forced_session_end(self):
        s=self.cmd(self.store.create(self.p),n=50)
        self.assertEqual(len(s["bars"]),50)
        self.assertFalse(any(t["reason"]=="session_end_assumed" for t in s["result"]["trades"]))
        self.assertEqual(len(s["result"]["equity"]),50)
    def test_idempotency_and_conflict(self):
        s=self.store.create(self.p); k=key()
        a=self.cmd(s,n=5,k=k); self.assertEqual(a,self.cmd(s,n=5,k=k))
        b=self.cmd(a,n=4)
        self.assertEqual(a,self.cmd(s,n=5,k=k)) # old confirmed revision stays deterministic
        self.assertEqual(self.store.get(s["id"]),b)
        with self.assertRaises(Conflict):self.cmd(s,n=6,k=k)
        with self.assertRaises(Conflict):self.cmd(s,n=1)
    def test_concurrent_revision_atomic(self):
        s=self.store.create(self.p)
        def advance(i):
            try:self.cmd(s,n=1);return "ok"
            except Conflict:return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(advance,[1,2]))
        self.assertEqual(sorted(out),["conflict","ok"]);self.assertEqual(self.store.get(s["id"])["cursor"],1)
    def test_stop_resume_halt(self):
        s=self.store.create(self.p);s=self.cmd(s,"STOP_NEW",0);s=self.cmd(s,n=100)
        self.assertEqual(s["result"]["trade_count"],0);self.assertTrue(s["result"]["manual_stop"])
        s=self.cmd(s,"RESUME",0);s=self.cmd(s,n=25)
        self.assertFalse(s["result"]["manual_stop"])
        s=self.cmd(s,"FLATTEN_HALT",0);self.assertEqual(s["status"],"HALTED");self.assertEqual(s["result"]["open_position"],0)
        with self.assertRaises(Conflict):self.cmd(s)
    def test_holdout_once_across_selections(self):
        x=self.store.optimize(dict(dataset_id=self.d["id"],risk=asdict(Risk()),trials=3,optimizer="grid"))
        self.assertEqual(self.store.unseal({"selection_id":x["id"]})["stage"],"holdout")
        y=self.store.optimize(dict(dataset_id=self.d["id"],risk=asdict(Risk()),trials=4,optimizer="grid"))
        with self.assertRaises(Conflict):self.store.unseal({"selection_id":y["id"]})
    def test_agent_review_gate(self):
        p=self.store.proposal(dict(origin="rd-agent-export",hypothesis="candidate only",params=asdict(Strategy())))
        self.assertEqual(p["status"],"pending");self.assertEqual(self.store.review(dict(id=p["id"],decision="approved"))["status"],"approved")
        with self.assertRaises(ValueError):self.store.proposal(dict(origin="rd-agent-export",hypothesis="x",params=asdict(Strategy()),command="unsafe"))
        with self.assertRaises(Conflict):self.store.review(dict(id=p["id"],decision="rejected"))
    def test_legacy_and_live_denied(self):
        for route in ("/replay","/backtest","/api/quant/v1/orders","/api/quant/v1/broker"):
            self.assertEqual(dispatch(self.store,"POST",route,{})[0],404)
        self.assertEqual(dispatch(self.store,"POST","/api/quant/v1/sessions",self.p|{"extra":"x"})[0],400)
    def test_report_history_same_db(self):
        r=self.store.batch(self.p)
        self.assertEqual(self.store.get_report(r["id"]),r)
        self.assertEqual(self.store.history()["experiments"][0]["id"],r["id"])
    def test_five_minute_conversion(self):
        f=self.root/"legacy.csv";from datetime import datetime,timedelta
        a=datetime.fromisoformat("2026-11-02T08:45:00+08:00")
        f.write_text("time,open,high,low,close,volume\n"+"".join(f"{(a+timedelta(minutes=i*5)).isoformat()},23000,23002,22998,23001,5\n" for i in range(1,61)))
        out=self.root/"five"
        convert(f,out,"2026-11-02","day","TMF202612",a.isoformat(),(a+timedelta(hours=5)).isoformat(),"2026-10-01T08:45:00+08:00","2026-12-16T13:30:00+08:00")
        d=self.store.ingest((out/"bars.csv").read_bytes().decode(),json.loads((out/"manifest.json").read_text()))
        self.assertEqual(d["bar_minutes"],5);self.assertEqual(d["bar_count"],60)
        p=self.p|{"dataset_id":d["id"]};s=self.cmd(self.store.create(p),n=60)
        self.assertEqual(s["bar_minutes"],5);self.assertEqual(s["result"],self.store.batch(p)["result"])
class QuantHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.old_store=bridge.QUANT_STORE;cls.old_port=bridge.PORT
        bridge.QUANT_STORE=Store(Path(cls.temp.name)/"http.sqlite3")
        cls.server=bridge.ThreadingHTTPServer(("127.0.0.1",0),bridge.Handler);bridge.PORT=cls.server.server_port;cls.url=f"http://127.0.0.1:{bridge.PORT}"
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();bridge.QUANT_STORE=cls.old_store;bridge.PORT=cls.old_port;cls.temp.cleanup()
    def request(self,path,body=None,origin=None,header=True):
        h={"X-TMF-Research":"v71"} if header else {}
        if body is not None:h|={"Origin":origin or self.url,"Content-Type":"application/json"}
        r=urllib.request.Request(self.url+path,headers=h,data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(r,timeout=10) as rr:return rr.status,rr.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    def test_static_and_read_only(self):
        for p in ("/quant.html","/quant-ui.js","/quant.css"):self.assertEqual(self.request(p)[0],200)
        for p in ("/classic.html","/private/research.sqlite3","/quantlab/store.py","/api/broker/account","/api/quant/v1/orders"):self.assertEqual(self.request(p)[0],404)
    def test_origin_and_gate(self):
        path="/api/quant/v1/datasets/demo"
        self.assertEqual(self.request(path,{},origin="https://evil.example")[0],403)
        self.assertEqual(self.request(path,{},header=False)[0],403)
        self.assertEqual(self.request("/api/quant/v1/datasets",header=False)[0],403)
        self.assertEqual(self.request(path,{"command":"bad"})[0],400)
        self.assertEqual(self.request(path,{})[0],200)
        self.assertEqual(self.request("/api/quant/v1/capabilities")[0],200)
if __name__=="__main__":unittest.main()
