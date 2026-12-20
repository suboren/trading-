/* Local source review report guard; never scans a remote URL or executes instructions. */
(function(root){
"use strict";
const states=["pass","fail","review","not_tested"], files=new Set(["index.html","ui.css","core.js","broker.js","app.js","config.js","config.example.js","bridge.py","collect_intel.py","security_audit.py","security.js","quant.html","quant-ui.js","quant.css","quantlab/http_api.py","quantlab/store.py","quantlab/paper.py"]);
const str=(v,n)=>typeof v==="string"&&v.length<=n;
function validate(raw){
 if(!raw||raw.schema!=="tmf-security-review-v1"||raw.scope!=="local_fixed_source_only"||raw.network_used!==false||!str(raw.run_id,64)||!str(raw.generated_at,64)||!Number.isFinite(Date.parse(raw.generated_at))||!Array.isArray(raw.findings)||raw.findings.length>30||!Array.isArray(raw.manifest)||raw.manifest.length>files.size)throw Error("不支援的資安報告");
 const seen=new Set();
 const findings=raw.findings.map(f=>{
  if(!f||!/^S\d{2}$/.test(f.id)||seen.has(f.id)||!states.includes(f.status)||!str(f.title,160)||!str(f.details,600)||!str(f.recommendation,600)||!Array.isArray(f.evidence)||f.evidence.length>50)throw Error("資安項目格式異常");
  seen.add(f.id);
  const evidence=f.evidence.map(e=>{if(!e||!files.has(e.file)||!Number.isSafeInteger(e.line)||e.line<1||e.line>300000)throw Error("證據格式異常");return {file:e.file,line:e.line}});
  return {id:f.id,title:f.title,status:f.status,details:f.details,recommendation:f.recommendation,evidence};
 });
 const names=new Set();
 const manifest=raw.manifest.map(m=>{if(!m||!files.has(m.file)||names.has(m.file)||!/^[0-9a-f]{64}$/.test(m.sha256)||!Number.isSafeInteger(m.bytes)||m.bytes<0||m.bytes>300000)throw Error("資產清單異常");names.add(m.file);return {file:m.file,sha256:m.sha256,bytes:m.bytes}});
 const counts=Object.fromEntries(states.map(s=>[s,findings.filter(f=>f.status===s).length]));
 return {schema:raw.schema,run_id:raw.run_id,generated_at:raw.generated_at,scope:raw.scope,network_used:false,counts,manifest,findings};
}
const api=Object.freeze({validate});if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.TMFSecurity=api;
})(globalThis);

