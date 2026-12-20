import unittest,tempfile,json,dataclasses
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
from quantlab.data import load,make_demo,Bar,digest,strict_json,TZ
from quantlab.strategy import Strategy,Risk,reference_signals
from quantlab.paper import run
from quantlab.research import tune,holdout,proposal,split,folds
from quantlab.cli import main
class TestData(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.csv,self.man=make_demo(Path(self.temp.name)/"demo")
    def alter(self,fn):
        raw=fn(self.csv.read_text()).encode()
        self.csv.write_bytes(raw); m=json.loads(self.man.read_text()); m["csv_sha256"]=digest(raw)
        self.man.write_text(json.dumps(m))
    def test_demo(self):
        d=load(self.csv,self.man); self.assertEqual(len(d.bars),3600); self.assertEqual(len(d.days),12); self.assertEqual(d.source_kind,"synthetic")
    def test_bad_hash(self):
        self.csv.write_bytes(self.csv.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError,"hash"): load(self.csv,self.man)
    def test_missing(self):
        self.alter(lambda s:"\n".join(s.splitlines()[:-1])+"\n")
        with self.assertRaisesRegex(ValueError,"missing"): load(self.csv,self.man)
    def test_duplicate(self):
        self.alter(lambda s:"\n".join(s.splitlines()[:2]+s.splitlines()[1:])+"\n")
        with self.assertRaisesRegex(ValueError,"duplicate"):load(self.csv,self.man)
    def test_wrong_contract(self):
        self.alter(lambda s:s.replace("TMF202612","TMF202701",1))
        with self.assertRaisesRegex(ValueError,"contract"):load(self.csv,self.man)
    def test_invalid_price(self):
        def f(s):
            lines=s.splitlines(); fields=lines[1].split(",");fields[5]="1"; lines[1]=",".join(fields)
            return "\n".join(lines)+"\n"
        self.alter(f)
        with self.assertRaisesRegex(ValueError,"OHLC"):load(self.csv,self.man)
    def test_no_silent_demo_overwrite(self):
        with self.assertRaises(FileExistsError):make_demo(self.csv.parent)
    def test_split_disjoint(self):
        d=load(self.csv,self.man); dev,test,_=split(d); self.assertLess(max(dev),min(test))
        ranges,_,_=folds(d)
        for a,b,_,_ in ranges:
            self.assertLess(max(a),min(b)); self.assertFalse(set(b)&set(test))
    def test_deterministic_tuning(self):
        d=load(self.csv,self.man);r=Risk()
        a=tune(d,r,trials=4);b=tune(d,r,trials=4)
        self.assertEqual(a,b); self.assertEqual(holdout(d,a,r),holdout(d,b,r))
    def test_tuning_never_uses_holdout(self):
        d=load(self.csv,self.man);r=Risk(); a=tune(d,r,trials=4)
        _,test,_=split(d)
        modified=dataclasses.replace(d,bars=tuple(dataclasses.replace(b,o=b.o+1000,h=b.h+1000,l=b.l+1000,c=b.c+1000) if b.trade_date in test else b for b in d.bars))
        b=tune(modified,r,trials=4)
        self.assertEqual(a["chosen"],b["chosen"]); self.assertEqual(a["trials"],b["trials"])
    def test_selection_data_binding(self):
        d=load(self.csv,self.man);r=Risk();a=tune(d,r,trials=4); a["manifest_sha256"]="bad"
        with self.assertRaises(ValueError):holdout(d,a,r)
    def test_selection_risk_binding(self):
        d=load(self.csv,self.man);r=Risk();a=tune(d,r,trials=4)
        with self.assertRaises(ValueError):holdout(d,a,Risk(fee_per_side=30))
    def test_cli(self):
        out=Path(self.temp.name)/"out.json"
        self.assertEqual(main(["backtest",str(self.csv),str(self.man),"--out",str(out)]),0)
        report=json.loads(out.read_text());self.assertEqual(report["mode"],"paper_only");self.assertEqual(report["source_kind"],"synthetic")
        self.assertEqual(main(["backtest",str(self.csv),str(self.man),"--out",str(out)]),2)
class TestResearch(unittest.TestCase):
    def bars(self):
        dt=datetime(2026,11,2,8,46,tzinfo=TZ)
        return tuple(Bar(dt+timedelta(minutes=i),"2026-11-02","day","TMF202612",o,h,l,c,10) for i,(o,h,l,c) in enumerate([(100,101,99,100),(100,102,99,101),(101,103,100,102),(105,120,90,110),(110,111,109,110),(110,112,109,111)]))
    def test_signal_causality(self):
        b=self.bars();s=Strategy(2,3)
        self.assertEqual(reference_signals(b,s)[:4],reference_signals(b[:4],s))
        self.assertEqual(reference_signals(b,s)[:2],[0,0])
    def test_stop_first_costs(self):
        b=self.bars(); r=Risk(fee_per_side=2,tax_per_side=1,slip_points=1)
        a=run(b,Strategy(2,3,"long",5,5),r)
        t=a["trades"][0];self.assertEqual(t["signal_bar_end"],b[2].end.isoformat());self.assertEqual(t["entry_bar_end"],b[3].end.isoformat())
        self.assertEqual(t["entry_price"],106);self.assertEqual(t["exit_price"],100);self.assertEqual(t["net_twd"],-66)
        self.assertEqual(t["reason"],"both_hit_stop_first")
    def test_margin_blocks(self):
        r=Risk(capital=1000,paper_margin=1000,max_session_loss=500); a=run(self.bars(),Strategy(2,3),r);self.assertEqual(a["trade_count"],0)
    def test_session_loss_blocks_reentry(self):
        r=Risk(max_session_loss=20); a=run(self.bars(),Strategy(2,3,"long",5,5),r);self.assertEqual(a["trade_count"],1)
    def test_no_overnight(self):
        b=self.bars(); b2=tuple(dataclasses.replace(x,end=x.end+timedelta(days=1),trade_date="2026-11-03") for x in b)
        a=run(b+b2,Strategy(2,3),Risk())
        for t in a["trades"]:self.assertEqual(t["entry_bar_end"][:10],t["exit_bar_end"][:10])
    def test_no_nan(self):
        with self.assertRaises(ValueError):strict_json('{"x":NaN}')
    def test_no_dup_json(self):
        with self.assertRaises(ValueError):strict_json('{"x":1,"x":2}')
    def test_bad_strategy(self):
        with self.assertRaises(ValueError):Strategy(20,10)
        with self.assertRaises(ValueError):Strategy(True,10)
    def test_proposal_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"proposal.json"
            x={"schema":"tmf-proposal-v1","origin":"rd-agent-export","hypothesis":"untrusted research","params":dataclasses.asdict(Strategy())}
            p.write_text(json.dumps(x)); self.assertEqual(proposal(p)["status"],"pending_human_review")
            x["command"]="arbitrary";p.write_text(json.dumps(x))
            with self.assertRaises(ValueError):proposal(p)
    def test_reject_live_engine(self):
        with self.assertRaises(ValueError):run(self.bars(),Strategy(),Risk(),"live")
if __name__=="__main__":unittest.main()
