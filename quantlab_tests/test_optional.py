"""Run automatically when reviewed optional engines are installed."""
import importlib.util, tempfile, unittest
from pathlib import Path
from quantlab.data import load,make_demo
from quantlab.strategy import Strategy,Risk,reference_signals,vectorbt_signals
from quantlab.research import tune
class TestOptional(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.ds=load(*make_demo(Path(t.name)/"fixture"))
    @unittest.skipUnless(importlib.util.find_spec("vectorbt"),"VectorBT not installed")
    def test_vectorbt_parity(self):
        self.assertEqual(reference_signals(self.ds.bars,Strategy()),vectorbt_signals(self.ds.bars,Strategy()))
    @unittest.skipUnless(importlib.util.find_spec("optuna"),"Optuna not installed")
    def test_optuna_candidate(self):
        a=tune(self.ds,Risk(),optimizer="optuna",trials=3)
        self.assertEqual(a["optimizer"],"optuna");self.assertEqual(a["trial_count"],3)
    @unittest.skipUnless(importlib.util.find_spec("nautilus_trader"),"NautilusTrader not installed")
    def test_native_replay(self):
        from quantlab.native_replay import audit
        self.assertEqual(audit(self.ds)["bar_count"],len(self.ds.bars))
