"""Bounded local source review for TMF. Offline, no probes, no external processes.

Evidence consists only of known filenames, line numbers and file digests.
Results are narrow static observations, not proof of production security.
"""
import argparse, ast, hashlib, json, pathlib, re, uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parent
FILES = ("index.html","ui.css","core.js","broker.js","app.js","config.js","config.example.js","bridge.py","collect_intel.py","security_audit.py","security.js","quant.html","quant-ui.js","quant.css","quantlab/http_api.py","quantlab/store.py","quantlab/paper.py")
MAX_FILE = 300_000
SCHEMA = "tmf-security-review-v1"
STATUSES = {"pass","fail","review","not_tested"}

class LinkAudit(HTMLParser):
    def __init__(self): super().__init__(); self.bad=[]; self.scripts=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=="script": self.scripts.append((self.getpos()[0],a.get("src")))
        if tag=="a" and a.get("target")=="_blank":
            if not {"noopener","noreferrer"}.issubset(set((a.get("rel") or "").split())): self.bad.append(self.getpos()[0])

def config_origins(config):
    """Only literal declared HTTPS origins; never evaluate config.js."""
    origins = {"https://tmf-api-awf53zwipa-de.a.run.app"}
    for field in ("API_BASE","SUPABASE_URL"):
        m=re.search(r'\b'+field+r'\s*:\s*["\']([^"\']*)["\']',config)
        if not m or not m.group(1):continue
        try:
            u=urlsplit(m.group(1)); port=u.port
            if (u.scheme=="https" and u.hostname and not u.username and not u.password and u.path in ("","/") and not u.query and not u.fragment
                and re.fullmatch(r"[a-zA-Z0-9.-]+",u.hostname)):
                origins.add("https://"+u.hostname+(f":{port}" if port else ""))
        except ValueError: pass
    return sorted(origins)

def csp(config):
    return "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' "+" ".join(config_origins(config))+"; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"

def audit(root=ROOT):
    started=datetime.now(timezone.utc).isoformat()
    root=pathlib.Path(root).resolve(); sources={}; manifest=[]; findings=[]
    def add(id,title,status,details,fix,evidence=()):
        assert status in STATUSES
        findings.append({"id":id,"title":title,"status":status,"details":details,"recommendation":fix,"evidence":[{"file":f,"line":n} for f,n in evidence]})
    for fn in FILES:
        p=root/fn
        try:
            if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_FILE: raise ValueError()
            data=p.read_bytes()
            if len(data)>MAX_FILE:raise ValueError()
            sources[fn]=data.decode("utf-8")
            manifest.append({"file":fn,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)})
        except (OSError,ValueError,UnicodeError): continue
    missing=[f for f in FILES if f not in sources]
    add("S01","固定檔案與版本證據","fail" if missing else "pass",f"已讀取 {len(sources)}/{len(FILES)} 個固定檔案。"+(" 缺少或不可讀："+", ".join(missing) if missing else ""),"缺檔時阻止宣稱審查完成；與版本管理比對 SHA-256。")
    def loc(fn, pattern):
        return [(fn,i) for i,line in enumerate(sources.get(fn,"").splitlines(),1) if re.search(pattern,line,re.I)]
    # Narrow candidate detector: no actual matched values included, public placeholder is allowed.
    candidates=[]
    pattern=r'(?:sk-[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{20,}|sb_secret_[A-Za-z0-9_-]{10,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?:api[_-]?secret|service[_-]?role|broker[_-]?password|private[_-]?key)\s*[:=]\s*["\'][^"\'\s]{12,}["\'])'
    for f in ("config.js","config.example.js","app.js","broker.js","core.js","index.html","bridge.py","collect_intel.py","security.js","quant-ui.js","quantlab/http_api.py","quantlab/store.py","quantlab/paper.py"):
        candidates+=loc(f,pattern)
    add("S02","疑似秘密資料","fail" if candidates else "review" if missing else "pass","候選命中僅回報檔名與行號；不是完整 secret scanner。","人工確認、撤銷及輪替真實洩漏的秘密；正式 CI 加專用 secret scanner。",candidates[:50])
    badscripts=[];badlinks=[]
    for file,allowed in (("index.html",{"config.js","core.js","broker.js","security.js","app.js"}),("quant.html",{"quant-ui.js"})):
        h=LinkAudit()
        if file in sources:h.feed(sources[file])
        badscripts.extend((file,n) for n,src in h.scripts if src not in allowed)
        badlinks.extend((file,n) for n in h.bad)
    add("S03","外部連結與靜態腳本","review" if any(x not in sources for x in ("index.html","quant.html")) else "fail" if badscripts or badlinks else "pass","檢查兩個 HTML 本機腳本清單、另開視窗 rel。","保持腳本來源及外連清單；動態連結需另做審查。",badscripts+badlinks)
    bridge=sources.get("bridge.py","")
    routes=set()
    try:
        tree=ast.parse(bridge)
        routes={n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith("/api/")}
    except SyntaxError: pass
    permitted={"/api/intel/health","/api/intel/search","/api/security/audit"}
    add("S04","本機 API 路由範圍","pass" if routes==permitted else "fail","靜態 AST 字串比對；不是完整路由分析。","本機固定情報/資安與獨立量化研究 route prefix；逐路由測試，禁止券商或實單路由。",loc("bridge.py",r'/api/(?:intel|security)/')[:12])
    guards=loc("app.js",r'CORE\.allowedApi\(path,body')
    add("S05","TMF API 路由閘門","review" if guards else "fail","存在前端 allowlist 呼叫，實際可用性需測試；後端權限仍待驗證。","確認每個路由、方法與帳戶歸屬；前端閘門不可代替後端授權。",guards)
    sinks=loc("app.js",r'\.innerHTML\b')
    add("S06","HTML 渲染審查","review" if sinks or "app.js" not in sources else "pass","列出直接 innerHTML sink 位置，需人工追蹤不可信資料。","以 textContent 為預設，既有模板確認所有動態值轉義；CSP 只是額外防禦。",sinks)
    token=loc("app.js",r'tmf-vnext-token')
    add("S07","登入憑證與會話","review","目前仍使用 sessionStorage；XSS 和同源腳本可讀取，未驗證真實登入。","後端評估 HttpOnly/Secure/SameSite cookie 或 BFF；保留 epoch 和 401 清理。",token[:10])
    headers=loc("bridge.py",r'Content-Security-Policy|Referrer-Policy|X-Content-Type-Options')
    add("S08","本機安全標頭","review" if headers else "fail","檢查標頭宣告位置；自動測試驗證實際本地回應。","正式 Pages／Cloud Run 需另行配置安全標頭與檢測。",headers)
    add("S09","正式後端與券商權限","not_tested","正式 API、資料庫、券商唯讀 scope、CORS、冪等及授權均未測試。","僅在明確授權的 staging 與測試帳號驗證。")
    add("S10","依賴漏洞與 Agent 隔離","not_tested","沒有連線漏洞資料庫、執行 Agent 或檢查上游第三方程序。","鎖版、SBOM、離線審核和 CI 依賴掃描；Agent 不可接觸真實帳戶。")
    counts={k:sum(f["status"]==k for f in findings) for k in ("pass","fail","review","not_tested")}
    return {"schema":SCHEMA,"run_id":str(uuid.uuid4()),"generated_at":started,"scope":"local_fixed_source_only","network_used":False,"counts":counts,"manifest":manifest,"findings":findings}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=pathlib.Path,default=None);a=p.parse_args()
    report=audit();text=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if a.out:a.out.write_text(text,encoding="utf-8")
    else:print(text,end="")
    return 2 if report["counts"]["fail"] else 0
if __name__=="__main__":raise SystemExit(main())

