import pathlib,tempfile,unittest,json
from security_audit import audit,csp,ROOT
import test_bridge

class AuditTest(unittest.TestCase):
    def test_real_local_review(self):
        r=audit();self.assertFalse(r["network_used"]);self.assertEqual(sum(r["counts"].values()),10);self.assertEqual(len(r["manifest"]),17)
        self.assertEqual(r["counts"]["fail"],0);self.assertGreater(r["counts"]["not_tested"],0)
    def test_missing_and_secret_redacted(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);candidate="ghp_"+"x"*30
            (p/"config.js").write_text('token="'+candidate+'"')
            r=audit(p);self.assertGreater(r["counts"]["fail"],0);self.assertNotIn(candidate,json.dumps(r));self.assertIn({"file":"config.js","line":1},r["findings"][1]["evidence"])
    def test_symlink_excluded(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);(p/"config.js").symlink_to(ROOT/"config.js");self.assertEqual(audit(p)["manifest"],[])
    def test_csp_origin_validation(self):
        good=csp('SUPABASE_URL:"https://sample.supabase.co"');self.assertIn("https://sample.supabase.co",good);self.assertIn("script-src 'self'",good);self.assertNotIn("unsafe-eval",good)
        for v in ["https://example.com/path","https://user:pw@example.com","https://example.com?x=1","http://example.com","https://example.com#x"]:
            self.assertNotIn("example.com",csp('SUPABASE_URL:"'+v+'"'))

class SecurityHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_bridge.HttpTest.setUpClass.__func__(cls)
    @classmethod
    def tearDownClass(cls):
        test_bridge.HttpTest.tearDownClass.__func__(cls)
    http=test_bridge.HttpTest.http
    def test_fixed_local_body(self):
        for body in [{"url":"https://example.com"},{"path":"../config.js"},{"command":"anything"}]:
            self.assertEqual(self.http("/api/security/audit",body,self.url)[0],400)
        self.assertEqual(self.http("/api/security/audit",{}, "https://external.example")[0],403)
        code,data=self.http("/api/security/audit",{},self.url)
        self.assertEqual(code,200);self.assertEqual(json.loads(data)["scope"],"local_fixed_source_only")
    def test_headers(self):
        from urllib.request import urlopen
        with urlopen(self.url+"/index.html",timeout=4) as r:
            self.assertIn("script-src 'self'",r.headers["Content-Security-Policy"])
            self.assertEqual(r.headers["X-Frame-Options"],"DENY")
            self.assertEqual(r.headers["Referrer-Policy"],"no-referrer")
            self.assertEqual(r.headers["Cache-Control"],"no-store")

