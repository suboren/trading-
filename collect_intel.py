"""Opt-in, read-only Agent Reach search to a static JSON artifact. No automatic deployment."""
from __future__ import annotations
import argparse, concurrent.futures, datetime as dt, hashlib, json, os, pathlib, re, shutil, subprocess, tempfile, unicodedata
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode

ALLOWED=("web","github","youtube","bilibili")
VERSION="1.0.0"
PROVIDER_SCHEMA="1"
MAX_OUTPUT=2_000_000
MAX_QUERIES=8
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def clean(x,n=600):
    if not isinstance(x,str):return None
    x=" ".join(x.split()).strip()
    return x[:n] or None
def safe_url(u):
    if not isinstance(u,str) or len(u)>2048:return None
    try:
        p=urlsplit(u)
        if p.scheme.lower() not in ("https","http") or not p.hostname or p.username or p.password:return None
        if any(ord(c)<32 for c in u):return None
        # Keep functional parameters, remove common tracking keys only.
        q=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid")]
        return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path or "/",urlencode(q),""))
    except ValueError:return None
def utc_iso(v):
    if not isinstance(v,str) or not v:return None
    # Date-only is preserved as date-only; do not invent timezone/time.
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):
        try:return dt.date.fromisoformat(v).isoformat()
        except ValueError:return None
    try:
        t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
        return t.astimezone(dt.timezone.utc).isoformat() if t.tzinfo else None
    except ValueError:return None
def query_checked(q):
    if not isinstance(q,str):raise ValueError("query must be text")
    q=unicodedata.normalize("NFKC",q).strip()
    if not 1<=len(q)<=150 or q.startswith("-") or any(ord(c)<32 for c in q):
        raise ValueError("query must be 1–150 printable characters, not start with '-'")
    return q
def normalize(item,channel,query,backend,retrieved):
    if not isinstance(item,dict):return None
    title=clean(item.get("title"),300);url=safe_url(item.get("url"))
    if not title or not url:return None
    return {"id":hashlib.sha256(url.encode()).hexdigest()[:24],"title":title,"url":url,
            "author":clean(item.get("author"),120),"published_at":utc_iso(item.get("published_at")),
            "retrieved_at":retrieved,"snippet":clean(item.get("text"),650),
            "source_type":"unverified_web_evidence","channels":[channel],"queries":[query],"backends":[backend] if backend else [],
            "verification":"unverified"}
def failure(q,c,code,started,detail):
    return {"query":q,"channel":c,"status":"error","error_code":code,"detail":detail,"checked_at":started,"items":[]}
def collect_one(exe,q,c,limit,timeout):
    started=now()
    # Fixed argv; never run shell, setup/add/login or arbitrary actions. Bound runtime and memory.
    argv=[exe,c,"search",q,"--limit",str(limit),"--timeout",str(timeout)]
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p=subprocess.Popen(argv,stdout=out,stderr=err,shell=False)
            deadline=__import__("time").monotonic()+timeout+6
            while p.poll() is None:
                if __import__("time").monotonic()>deadline or out.tell()>MAX_OUTPUT or err.tell()>MAX_OUTPUT:
                    p.kill();p.wait()
                    return failure(q,c,"limit_exceeded",started,"CLI exceeded runtime/output budget")
                __import__("time").sleep(.1)
            if out.tell()>MAX_OUTPUT or err.tell()>MAX_OUTPUT:return failure(q,c,"output_too_large",started,"CLI result too large")
            out.seek(0);payload=json.loads(out.read(MAX_OUTPUT+1).decode("utf-8"))
        if not isinstance(payload,dict):return failure(q,c,"schema_mismatch",started,"CLI did not return JSON object")
        if not payload.get("ok") or p.returncode!=0:
            e=payload.get("error");code=clean(e.get("code"),80) if isinstance(e,dict) else None
            return failure(q,c,code or "cli_error",started,"Source failed; inspect Agent Reach locally.")
        # Verified upstream action envelope: top-level items, not management result.
        if not isinstance(payload.get("items"),list) or payload.get("channel")!=c or payload.get("action")!="search" or "schema_version" not in payload:
            return failure(q,c,"schema_mismatch",started,"Expected action items/channel/action/schema_version")
        backend=clean(payload.get("backend"),60);ts=now()
        items=[n for i in payload["items"][:limit] if (n:=normalize(i,c,q,backend,ts))]
        if payload["items"] and not items:return failure(q,c,"unusable_results",started,"No usable title and HTTP(S) URL")
        return {"query":q,"channel":c,"status":"ok","backend":backend,"checked_at":ts,"items":items,"dropped":max(0,len(payload["items"][:limit])-len(items))}
    except (OSError,ValueError,UnicodeError):
        return failure(q,c,"cli_unavailable",started,"CLI missing, inaccessible, or invalid JSON")
def cache_key(x):return (x.get("query"),x.get("channel"))
def merge_results(results,previous=None):
    prev={cache_key(s):s for s in (previous or {}).get("sources",[]) if isinstance(s,dict)}
    # Historical cached results are stored only as normalized public items.
    prev_items={(q,c):[] for q,c in prev}
    for item in (previous or {}).get("items",[]):
        if not isinstance(item,dict):continue
        # exact provenance pairs avoid cross-product misattribution
        for pair in item.get("evidence",[]):
            k=(pair.get("query"),pair.get("channel"))
            if k in prev_items:prev_items[k].append((item,pair))
    merged={};sources=[]
    for r in results:
        key=cache_key(r);ok=r["status"]=="ok";source={k:v for k,v in r.items() if k!="items"}
        if ok:
            pairs=[(item,{"query":r["query"],"channel":r["channel"],"retrieved_at":item["retrieved_at"],"stale":False}) for item in r["items"]]
        else:
            pairs=[(item,{**pair,"stale":True}) for item,pair in prev_items.get(key,[])]
        source["result_count"]=len(pairs);source["cached"]=bool(pairs and not ok);sources.append(source)
        for item,pair in pairs:
            url=safe_url(item.get("url"))
            if not url:continue
            identity=hashlib.sha256(url.encode()).hexdigest()[:24]
            base=merged.setdefault(identity,{k:item.get(k) for k in ("title","url","author","published_at","retrieved_at","snippet","source_type","verification")}|{"id":identity,"evidence":[]})
            if not pair["stale"] and pair["retrieved_at"]>=(base.get("retrieved_at") or ""):
                for k in ("title","author","published_at","retrieved_at","snippet"):base[k]=item.get(k)
            base["evidence"].append(pair)
    items=sorted(merged.values(),key=lambda i:(any(not p["stale"] for p in i["evidence"]),i["published_at"] or "",i["retrieved_at"] or ""),reverse=True)
    statuses=[s["status"] for s in sources]
    state="complete" if all(s=="ok" for s in statuses) else "partial" if any(s=="ok" for s in statuses) else "failed"
    return {"schema_version":VERSION,"state":state,"generated_at":now(),"queries":list(dict.fromkeys(s["query"] for s in sources)),"sources":sources,"items":items}
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".intel-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--query",action="append",required=True)
    p.add_argument("--channel",action="append",choices=ALLOWED,default=None)
    p.add_argument("--out",required=True,type=pathlib.Path);p.add_argument("--limit",type=int,default=5);p.add_argument("--timeout",type=int,default=25)
    a=p.parse_args()
    try:qs=list(dict.fromkeys(query_checked(q) for q in a.query))
    except ValueError as e:p.error(str(e))
    if len(qs)>MAX_QUERIES or not 1<=a.limit<=10 or not 5<=a.timeout<=60:p.error("bounds: max 8 queries, limit 1–10, timeout 5–60")
    cs=list(dict.fromkeys(a.channel or ["web"]));exe=shutil.which("agent-reach")
    previous=None
    if a.out.exists():
        try:
            previous=json.loads(a.out.read_text(encoding="utf-8"))
            if not isinstance(previous,dict) or previous.get("schema_version")!=VERSION:raise ValueError()
        except (OSError,ValueError):p.error("existing snapshot invalid; preserve it and choose a new path")
    jobs=[(q,c) for q in qs for c in cs]
    if not exe:print("Agent Reach not installed; writing explicit unavailable status")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda job:collect_one(exe,*job,a.limit,a.timeout) if exe else failure(*job,"not_installed",now(),"Install official Agent Reach first."),jobs))
    snapshot=merge_results(results,previous)
    save(a.out,snapshot)
    print(json.dumps({"state":snapshot["state"],"source_count":len(snapshot["sources"]),"item_count":len(snapshot["items"]),"output":str(a.out)},ensure_ascii=False))
    return 0 if snapshot["state"]=="complete" else 2
if __name__=="__main__":raise SystemExit(main())
