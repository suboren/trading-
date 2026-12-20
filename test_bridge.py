import json, pathlib, sys, tempfile, threading, unittest, urllib.request, urllib.error
from unittest.mock import patch
import bridge
from collect_intel import collect_one, merge_results, failure, now, query_checked, normalize

class CollectorTest(unittest.TestCase):
    def test_real_action_shape(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"fake-agent-reach"
            envelope={"schema_version":"1","ok":True,"channel":"web","action":"search","backend":"fixture","items":[{"title":"Fixture only","url":"https://example.org/a?utm_source=x","author":"A","published_at":"2026-12-15","text":"Example"}],"meta":{},"error":None}
            p.write_text("#!"+sys.executable+"\nimport json\nprint("+repr(json.dumps(envelope))+")\n");p.chmod(0o700)
            r=collect_one(str(p),"q","web",5,5)
            self.assertEqual(r["status"],"ok");self.assertEqual(r["items"][0]["url"],"https://example.org/a")
            envelope["result"]=envelope.pop("items");p.write_text("#!"+sys.executable+"\nprint("+repr(json.dumps(envelope))+")\n")
            self.assertEqual(collect_one(str(p),"q","web",5,5)["error_code"],"schema_mismatch")
    def test_merge_and_stale(self):
        item=normalize({"title":"Fixture","url":"https://example.org/a"},"web","q","fixture",now())
        good={"query":"q","channel":"web","status":"ok","checked_at":now(),"items":[item]}
        g2={**good,"channel":"github"}
        out=merge_results([good,g2]);self.assertEqual(len(out["items"]),1);self.assertEqual(len(out["items"][0]["evidence"]),2)
        partial=merge_results([failure("q","web","timeout",now(),"x"),g2],out)
        self.assertEqual(partial["state"],"partial")
        self.assertTrue(any(e["stale"] for e in partial["items"][0]["evidence"]))
        other=merge_results([failure("different","web","timeout",now(),"x")],out);self.assertEqual(other["items"],[])
    def test_input_and_link(self):
        for q in ("--help","", "x\ny"):
            with self.assertRaises(ValueError):query_checked(q)
        self.assertIsNone(normalize({"title":"x","url":"javascript:alert(1)"},"web","q",None,now()))

class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=bridge.ThreadingHTTPServer(("127.0.0.1",0),bridge.Handler)
        bridge.PORT=cls.server.server_port;cls.url=f"http://127.0.0.1:{bridge.PORT}"
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def http(self,path,body=None,origin=None,host=None):
        headers={}
        if origin:headers["Origin"]=origin
        if host:headers["Host"]=host
        if body is not None:headers["Content-Type"]="application/json"
        req=urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        try:
            with urllib.request.urlopen(req,timeout=4) as r:return r.status,r.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    def test_static_allowlist(self):
        for path in ("/","/ui.css","/core.js","/broker.js","/security.js","/app.js","/config.js"):
            self.assertEqual(self.http(path)[0],200)
        self.assertEqual(self.http("/collect_intel.py")[0],404)
        self.assertEqual(self.http("/",host="evil.example")[0],403)
    def test_search_policy(self):
        good={"query":"test","channels":["web"]}
        self.assertEqual(self.http("/api/intel/search",good)[0],403)
        self.assertEqual(self.http("/api/intel/search",good,"https://evil.example")[0],403)
        self.assertEqual(self.http("/api/intel/search",good,f"http://localhost:{bridge.PORT}")[0],403)
        self.assertEqual(self.http("/api/intel/search",{"query":"--help","channels":["web"]},self.url)[0],400)
        self.assertEqual(self.http("/api/intel/search",{"query":"q","channels":["x"]},self.url)[0],400)
    def test_no_broker_order_or_account_routes(self):
        for path in ("/api/broker/orders","/api/broker/account","/api/broker/connect"):
            self.assertEqual(self.http(path)[0],404)
            self.assertEqual(self.http(path,{"provider":"F002"},self.url)[0],404)
    def test_result_and_cache(self):
        q="fixture-query"
        item=normalize({"title":"Test","url":"https://example.org/a"},"web",q,None,now())
        result={"query":q,"channel":"web","status":"ok","checked_at":now(),"items":[item]}
        body={"query":q,"channels":["web"]}
        with patch.object(bridge,"search",return_value=result):
            code,data=self.http("/api/intel/search",body,self.url);self.assertEqual(code,200);self.assertEqual(json.loads(data)["state"],"complete")
        with patch.object(bridge,"search",return_value=failure(q,"web","timeout",now(),"x")):
            code,data=self.http("/api/intel/search",body,self.url);self.assertEqual(code,200);self.assertTrue(json.loads(data)["items"][0]["evidence"][0]["stale"])
    def test_missing_cli_health(self):
        with patch.object(bridge.shutil,"which",return_value=None):
            code,data=self.http("/api/intel/health");self.assertEqual(code,200);self.assertFalse(json.loads(data)["installed"])

if __name__=="__main__":unittest.main(verbosity=2)
