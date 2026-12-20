/* Pure contract guards: view only, never derive trading signals. */
(function(root){
"use strict";
const finite=v=>typeof v==="number"?Number.isFinite(v):typeof v==="string"&&v.trim()!==""&&Number.isFinite(Number(v));
function bars(rows,key="bar_end_utc"){
 if(!Array.isArray(rows))throw Error("K 棒格式不完整");
 let previous="";
 return rows.map(r=>{
  if(!r||typeof r!=="object"||!["open","high","low","close","volume"].every(k=>finite(r[k])))throw Error("K 棒存在無效 OHLCV");
  const out={...r}; for(const k of ["open","high","low","close","volume"])out[k]=Number(r[k]);
  if(out.low>Math.min(out.open,out.close)||out.high<Math.max(out.open,out.close)||out.low>out.high||out.low<=0||out.volume<0)throw Error("K 棒價格或成交量異常");
  let t;
  if(key==="trade_date"){if(!/^\d{4}-\d{2}-\d{2}$/.test(r[key]||"")||!Number.isFinite(Date.parse(r[key])))throw Error("交易日格式不正確");t=r[key]}
  else{if(typeof r[key]!=="string"||!/(Z|[+-]\d{2}:?\d{2})$/i.test(r[key])||!Number.isFinite(Date.parse(r[key])))throw Error("K 棒缺少可辨識時區");t=new Date(r[key]).toISOString()}
  if(previous&&t<=previous)throw Error("K 棒時間重複或未依序");previous=t;
  return out;
 });
}
function replay(r,previous=null){
 if(!r||typeof r.id!=="string"||!r.id||!Number.isInteger(r.cursor)||!Number.isInteger(r.total_bars)||r.cursor<0||r.cursor>r.total_bars||!["day","night"].includes(r.session)||!["observe","paper"].includes(r.mode)||typeof r.halted!=="boolean"||typeof r.night_observe_only!=="boolean"||!Array.isArray(r.events)||r.events.some(e=>!e||typeof e.event!=="string")||!Array.isArray(r.trades))throw Error("Replay 回應不符合契約");
 if(previous&&(r.id!==previous.id||r.cursor<previous.cursor||r.session!==previous.session))throw Error("Replay 狀態與目前演練不一致");
 if(r.session==="night"&&(!r.night_observe_only||r.mode==="paper"))throw Error("夜盤狀態異常");
 const visible=bars(r.bars);if(visible.length!==r.cursor)throw Error("Replay 可見 K 棒與游標不一致");
 return {...r,bars:visible};
}
function allowed(r,{auth=false,busy=false,uncertain=false}={}){
 const base=!!(auth&&r&&!busy&&!uncertain), control=base&&r.cursor>0&&!r.night_observe_only&&!r.halted&&r.session==="day";
 return {advance:base&&r.cursor<r.total_bars, resume:control&&r.mode==="observe",stop:control&&r.mode==="paper",halt:control,create:auth&&!busy&&!uncertain};
}
function dateRows(v){if(!Array.isArray(v))throw Error("日期格式不完整");return v.filter(x=>x&&/^\d{4}-\d{2}-\d{2}$/.test(x.trade_date)&&typeof x.contract==="string"&&x.contract.length>0&&!x.contract.includes("|")&&["day","night"].includes(x.session))}
function safeLink(v){try{const u=new URL(String(v));return ["https:","http:"].includes(u.protocol)&&!u.username&&!u.password?u.href:null}catch{return null}}
function protectedPath(p){return p==="/backtest"||p==="/replay"||p.startsWith("/replay/")}
// Only existing documented paper/research routes. Never act as a broker proxy.
function allowedApi(path,body){
 if(typeof path!=="string"||path.length>512||!path.startsWith("/")||path.startsWith("//")||/[#\\\x00-\x20]/.test(path))return false;
 const parts=path.split("?");if(parts.length>2)return false;
 const [route,qs]=parts, post=body!==undefined;
 const obj=(keys)=>body&&typeof body==="object"&&!Array.isArray(body)&&Object.keys(body).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(body,k));
 const day=v=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v));
 const contract=v=>typeof v==="string"&&/^[A-Za-z0-9._-]{1,48}$/.test(v);
 const session=v=>v==="day"||v==="night";
 if(post){
  if(qs!==undefined)return false;
  if(route==="/replay")return !!(obj(["trade_date","contract","session","auto_stop"])&&day(body.trade_date)&&contract(body.contract)&&session(body.session)&&typeof body.auto_stop==="boolean");
  if(route==="/backtest")return !!(obj(["date_from","date_to","split","auto_stop"])&&day(body.date_from)&&day(body.date_to)&&body.date_from<=body.date_to&&["tune","all","validate"].includes(body.split)&&typeof body.auto_stop==="boolean");
  if(/^\/replay\/[A-Za-z0-9_-]{1,128}\/advance$/.test(route))return !!(obj(["n"])&&Number.isSafeInteger(body.n)&&body.n>=1&&body.n<=1000);
  if(/^\/replay\/[A-Za-z0-9_-]{1,128}\/control$/.test(route))return !!(obj(["action"])&&["RESUME","STOP_NEW","FLATTEN_HALT"].includes(body.action));
  return false;
 }
 if(qs===undefined)return ["/dates","/health/data-quality"].includes(route)||/^\/replay\/[A-Za-z0-9_-]{1,128}$/.test(route);
 const q=new URLSearchParams(qs), keys=[...q.keys()], exact=(want)=>keys.length===want.length&&want.every(k=>q.has(k));
 if(route==="/latest")return exact(["session"])&&session(q.get("session"));
 if(route==="/daily")return exact(["days"])&&q.get("days")==="20";
 if(route==="/bars")return exact(["contract","trade_date","session"])&&contract(q.get("contract"))&&day(q.get("trade_date"))&&session(q.get("session"));
 return false;
}
function csvCell(v){let s=String(v??"");if(/^[\x00-\x20]*[=+@-]|^[\t\r\n]/.test(s)&&!/^[-+]?[0-9]+(?:\.[0-9]+)?$/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'}
const result={finite,bars,replay,allowed,dateRows,safeLink,protectedPath,allowedApi,csvCell};if(typeof module!=="undefined")module.exports=result;else root.TMFCore=result;
})(globalThis);
