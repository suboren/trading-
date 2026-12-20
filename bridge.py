"""Local-only Agent Reach bridge. Serves the UI and provides read-only search.
No trading API credentials, broker access, account login, or shell evaluation."""
import json
import pathlib
import shutil
import collections
import os
from quantlab.http_api import dispatch, PREFIX
from quantlab.store import Store
from quantlab.data import strict_json
from security_audit import audit, csp
from collect_intel import ALLOWED, query_checked, collect_one, merge_results, failure, now
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent
PORT = 8765
CHANNELS = frozenset(ALLOWED)
LOCK = threading.Lock()
AUDIT_LOCK = threading.Lock()

CACHE = collections.OrderedDict()
MAX_CACHE = 8
DB_INIT_LOCK = threading.Lock()
QUANT_STORE = None
def quant_store():
    global QUANT_STORE
    with DB_INIT_LOCK:
        if QUANT_STORE is None:
            QUANT_STORE = Store(pathlib.Path(os.environ.get("TMF_RESEARCH_DB", str(pathlib.Path.home()/".tmf-v71"/"research.sqlite3"))))
        return QUANT_STORE

def search(channel, query):
    executable = shutil.which("agent-reach")
    return collect_one(executable,query,channel,5,25) if executable else failure(query,channel,"not_installed",now(),"Install official Agent Reach CLI.")

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup(); self.connection.settimeout(10)

    def log_message(self, format, *args):
        pass

    def _safe_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{PORT}",f"localhost:{PORT}"}

    def _same_origin(self):
        origin = self.headers.get("Origin")
        return self._safe_host() and origin == "http://"+self.headers.get("Host","")

    def _security_headers(self):
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy",csp((ROOT/"config.js").read_text(encoding="utf-8") if (ROOT/"config.js").is_file() and not (ROOT/"config.js").is_symlink() and (ROOT/"config.js").stat().st_size<=300000 else ""))

    def _send(self, obj, status=200):
        data = json.dumps(obj,ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self._security_headers()
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._safe_host():
            return self._send({"error":"Host not allowed"},403)
        path = urlparse(self.path).path
        if path in ("/","/index.html","/ui.css","/core.js","/broker.js","/security.js","/app.js","/config.js","/quant.html","/quant-ui.js","/quant.css"):
            filename = "index.html" if path=="/" else path[1:]
            data = (ROOT/filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",("text/css" if filename.endswith(".css") else "application/javascript" if filename.endswith(".js") else "text/html")+"; charset=utf-8")
            self._security_headers()
            self.send_header("Content-Length",str(len(data)))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(data)
        elif path.startswith(PREFIX):
            if self.headers.get("X-TMF-Research")!="v71" or self.headers.get("Sec-Fetch-Site") not in (None,"same-origin","none") or urlparse(self.path).query:
                return self._send({"error":"local research UI only"},403)
            status,result=dispatch(quant_store(),"GET",path)
            return self._send(result,status)
        elif path=="/api/intel/health":
            installed=bool(shutil.which("agent-reach"))
            self._send({"service":"tmf-agent-reach-vnext","installed":installed,
                        "message":"CLI 已在 PATH；各渠道仍以搜尋結果為準。" if installed else "尚未找到 CLI。請按照 Agent Reach 官方 install.md 安裝。"})
        else:
            self._send({"error":"Not found"},404)

    def do_POST(self):
        if not self._same_origin():
            return self._send({"error":"僅接受本機同源 UI 的搜尋"},403)
        if self.path.startswith(PREFIX):
            if self.headers.get("X-TMF-Research")!="v71" or self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
                return self._send({"error":"local research JSON only"},403)
            try:
                size=int(self.headers.get("Content-Length",0))
                limit=12*1024*1024 if self.path==PREFIX+"datasets/import" else 32768
                if not 0<size<=limit:raise ValueError()
                body=strict_json(self.rfile.read(size))
            except (ValueError,TypeError,UnicodeError):
                return self._send({"error":"invalid research JSON"},400)
            status,result=dispatch(quant_store(),"POST",self.path,body)
            return self._send(result,status)
        if self.path=="/api/security/audit":
            # No target, URL, path, command or credentials accepted.
            if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
                return self._send({"error":"Expected JSON"},415)
            try:
                size=int(self.headers.get("Content-Length",0))
                if not 0<size<=32 or json.loads(self.rfile.read(size))!={}:
                    return self._send({"error":"Fixed local review accepts {} only"},400)
            except (ValueError,TypeError):
                return self._send({"error":"Invalid request"},400)
            if not AUDIT_LOCK.acquire(blocking=False):
                return self._send({"error":"Review already running"},429)
            try:
                return self._send(audit(ROOT))
            finally:
                AUDIT_LOCK.release()
        if self.path!="/api/intel/search":
            return self._send({"error":"Not found"},404)
        if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
            return self._send({"error":"Expected JSON"},415)
        try:
            size=int(self.headers.get("Content-Length",0))
            if not 0<size<=4096:
                return self._send({"error":"Invalid request size"},400)
            data=json.loads(self.rfile.read(size))
            q=query_checked(data["query"])
            channels=data["channels"]
            if not isinstance(q,str) or not 1<=len(q)<=150 or q.startswith("-") or any(ord(c)<32 for c in q):
                raise ValueError()
            if not isinstance(channels,list) or not 1<=len(channels)<=4 or any(not isinstance(c,str) or c not in CHANNELS for c in channels):
                raise ValueError()
            channels=list(dict.fromkeys(channels))
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._send({"error":"Invalid search request"},400)
        if not LOCK.acquire(blocking=False):
            return self._send({"error":"已有搜尋執行中，請稍候"},429)
        try:
            with ThreadPoolExecutor(max_workers=2) as workers:
                sources=list(workers.map(lambda c:search(c,q),channels))
            key=(q,tuple(sorted(channels)))
            previous=CACHE.get(key)
            snapshot=merge_results(sources,previous)
            CACHE[key]=snapshot;CACHE.move_to_end(key)
            while len(CACHE)>MAX_CACHE:CACHE.popitem(last=False)
            self._send(snapshot)
        finally:
            LOCK.release()

if __name__=="__main__":
    print(f"TMF Research Desk: http://127.0.0.1:{PORT}/")
    print("Local-only; Ctrl+C to stop. Agent Reach CLI must be installed separately.")
    ThreadingHTTPServer(("127.0.0.1",PORT),Handler).serve_forever()

