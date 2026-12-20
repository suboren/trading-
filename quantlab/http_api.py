"""Fixed local research endpoints. Caller MUST enforce loopback host and same origin."""
import re, threading, sqlite3
from .store import Store,Conflict,Missing,ENGINE
from .data import strict_json
PREFIX="/api/quant/v1/"
LOCK=threading.Lock()
ID=r"[0-9a-f]{32}|[0-9a-f]{64}"
GET={"capabilities","datasets","history"}
POST={"datasets/import","datasets/demo","sessions","backtest","optimize","holdout","proposals","proposals/review","native-audit"}
def call(store,method,path,body=None):
    if not path.startswith(PREFIX):return 404,{"error":"unknown route"}
    route=path[len(PREFIX):]
    if method=="GET":
        if route=="capabilities":return 200,dict(version="7.1.0",engine=ENGINE,paper_only=True,scope="local-single-operator",nautilus="candidate_not_verified",vectorbt="candidate_not_verified",optuna="optional_not_verified",rd_agent="proposal_gate_only")
        if route=="datasets":return 200,store.list()
        if route=="history":return 200,store.history()
        m=re.fullmatch(r"(sessions|reports)/("+ID+r")",route)
        if m:return 200,(store.get(m[2]) if m[1]=="sessions" else store.get_report(m[2]))
        return 404,{"error":"unknown route"}
    if method!="POST":return 405,{"error":"unsupported method"}
    if not LOCK.acquire(blocking=False):return 429,{"error":"research busy; synchronize before retry"}
    try:
        if route=="datasets/demo":
            if body!={}:raise ValueError("demo expects empty body")
            return 200,store.demo()
        if route=="datasets/import":
            if not isinstance(body,dict) or set(body)!={"csv","manifest"}:raise ValueError("invalid import")
            return 200,store.ingest(body["csv"],body["manifest"])
        if route=="sessions":return 200,store.create(body)
        m=re.fullmatch(r"sessions/("+ID+r")/command",route)
        if m:return 200,store.command(m[1],body)
        f={"backtest":store.batch,"optimize":store.optimize,"holdout":store.unseal,"proposals":store.proposal,"proposals/review":store.review,"native-audit":store.native_audit}.get(route)
        if not f:return 404,{"error":"unknown route"}
        return 200,f(body)
    finally:LOCK.release()
def dispatch(store,method,path,body=None):
    try:return call(store,method,path,body)
    except Conflict as e:return 409,{"error":str(e)}
    except Missing as e:return 404,{"error":str(e)}
    except ImportError:return 503,{"error":"requested optional engine is unavailable"}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):return 400,{"error":"invalid research input or dataset"}
    except sqlite3.Error:return 503,{"error":"local storage unavailable"}
    except RuntimeError:return 500,{"error":"research engine stopped"}
