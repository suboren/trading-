"""Build a public static Pages artifact from explicit files only.
Never package account data, reports, Python services, secrets or source history."""
import base64, html, json, os, pathlib, re, sys, tempfile
from urllib.parse import urlsplit
from security_audit import csp
ROOT=pathlib.Path(__file__).resolve().parent
PUBLIC_FILES=("index.html","ui.css","core.js","broker.js","security.js","app.js","quant.html","quant-ui.js","quant.css")
def origin(value):
    try:
        u=urlsplit(value);port=u.port
        if u.scheme=="https" and re.fullmatch(r"[A-Za-z0-9.-]+",u.hostname or "") and not u.username and not u.password and u.path in ("","/") and not u.query and not u.fragment and port in (None,443):
            return "https://"+u.hostname.lower()
    except ValueError:pass
    raise ValueError("Only exact HTTPS origins accepted")
def public_key(key):
    if re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]{12,200}",key): return key
    # Legacy anon JWT only; signature remains checked by Supabase itself.
    parts=key.split(".")
    try:
        if len(parts)==3 and len(key)<2048 and all(re.fullmatch(r"[A-Za-z0-9_-]+",p) for p in parts):
            raw=base64.urlsafe_b64decode(parts[1]+"="*((-len(parts[1]))%4))
            if json.loads(raw).get("role")=="anon":return key
    except (ValueError,TypeError,AttributeError):pass
    raise ValueError("Missing or not an approved public anon/publishable key")
def build(dest, env=os.environ):
    dest=pathlib.Path(dest)
    if dest.exists():raise ValueError("Output must be a new directory")
    api=origin(env.get("TMF_API_BASE") or "https://tmf-api-awf53zwipa-de.a.run.app")
    sb=origin(env.get("TMF_SUPABASE_URL",""))
    key=public_key(env.get("TMF_SUPABASE_PUBLIC_KEY",""))
    config="window.TMF_CONFIG = "+json.dumps({"API_BASE":api,"SUPABASE_URL":sb,"SUPABASE_ANON_KEY":key},ensure_ascii=True)+";\n"
    # The CSP parser expects unquoted property names; supply safely constructed literal text.
    policy=csp(f'API_BASE: "{api}", SUPABASE_URL: "{sb}"').replace("; frame-ancestors 'none'","")
    files={}
    for name in PUBLIC_FILES:
        src=ROOT/name
        if src.is_symlink() or not src.is_file() or src.stat().st_size>300000:raise ValueError("Public source missing or invalid")
        files[name]=src.read_text(encoding="utf-8")
    if '<head>' not in files["index.html"]:raise ValueError("Missing head")
    for name in ("index.html","quant.html"):
        if "<head>" not in files[name]:raise ValueError("Missing head")
        files[name]=files[name].replace("<head>",'<head>\n<meta http-equiv="Content-Security-Policy" content="'+html.escape(policy,quote=True)+'">\n<meta name="referrer" content="no-referrer">',1)
    dest.mkdir(parents=True)
    for name,content in files.items():(dest/name).write_text(content,encoding="utf-8")
    (dest/"config.js").write_text(config,encoding="utf-8")
    (dest/".nojekyll").touch()
if __name__=="__main__":
    try:build(pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "_site"))
    except (ValueError,OSError):print("Pages build refused: configure public origins/key and use a fresh output folder.",file=sys.stderr);sys.exit(2)

