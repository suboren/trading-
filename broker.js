/* TMF broker directory. No broker SDK, credentials, authentication, trading or fetch.
   Catalog links only. Read-only contract design lives in BROKER_READONLY_SPEC.md. */
(function(root){
"use strict";
const PROVIDERS=Object.freeze([
 Object.freeze({id:"F001",name:"國泰期貨",url:"https://www.cathayfut.com.tw/"}),
 Object.freeze({id:"F002",name:"永豐期貨",url:"https://www.spf.com.tw/"}),
 Object.freeze({id:"F004",name:"凱基期貨",url:"https://www.kgif.com.tw/zh-tw/"}),
 Object.freeze({id:"F020",name:"群益期貨",url:"https://www.capitalfutures.com.tw/"}),
 Object.freeze({id:"F021",name:"元大期貨",url:"https://www.yuantafutures.com.tw/"}),
 Object.freeze({id:"F026",name:"富邦期貨",url:"https://www.fubon.com/futures/home/index.htm"})
]);
const DIRECTORY="https://www.taifex.com.tw/cht/13/memberLink";
const get=id=>PROVIDERS.find(p=>p.id===id)||null;
/* Future response contract guard. Not connected to any service or UI.
   Return only minimal, anonymous data; refuse unexpected fields and timestamps.
   No credentials, account numbers, order data, or order operations are accepted. */
function validateReadOnlySnapshot(raw,provider,nowMs=Date.now()){
 const fail=()=>{throw Error("唯讀快照格式或來源不合法")};
 const exact=(obj,keys)=>obj&&typeof obj==="object"&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(obj,k));
 const value=x=>x===null||typeof x==="number"&&Number.isFinite(x);
 if(!get(provider)||!exact(raw,["schema","provider","as_of","currency","equity","available_margin","positions"])||raw.schema!=="tmf-broker-readonly-v1"||raw.provider!==provider||raw.currency!=="TWD"||!value(raw.equity)||!value(raw.available_margin))fail();
 const ts=typeof raw.as_of==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?(Z|[+-]\d{2}:\d{2})$/.test(raw.as_of)?Date.parse(raw.as_of):NaN;
 if(!Number.isFinite(ts)||!Number.isFinite(nowMs)||ts>nowMs+60000||!Array.isArray(raw.positions)||raw.positions.length>100)fail();
 const seen=new Set();
 const positions=raw.positions.map(p=>{
  if(!exact(p,["contract","side","quantity","average_price","unrealized_pnl"])||typeof p.contract!=="string"||!/^[A-Z0-9][A-Z0-9._-]{0,31}$/.test(p.contract)||!["LONG","SHORT"].includes(p.side)||!Number.isSafeInteger(p.quantity)||p.quantity<=0||!value(p.average_price)||p.average_price!==null&&p.average_price<=0||!value(p.unrealized_pnl))fail();
  const k=p.contract+"|"+p.side;if(seen.has(k))fail();seen.add(k);
  return Object.freeze({...p});
 });
 return Object.freeze({schema:raw.schema,provider:raw.provider,as_of:new Date(ts).toISOString(),currency:raw.currency,equity:raw.equity,available_margin:raw.available_margin,positions:Object.freeze(positions),stale:nowMs-ts>5*60*1000});
}
const api=Object.freeze({PROVIDERS,DIRECTORY,get,validateReadOnlySnapshot});
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.TMFBroker=api;
})(typeof globalThis!=="undefined"?globalThis:this);
