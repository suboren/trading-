const {test}=require("node:test"), a=require("node:assert/strict"), C=require("./core.js"), S=require("./security.js");
const snapshot=()=>({schema:"tmf-security-review-v1",run_id:"fixture",generated_at:"2026-12-20T06:00:00Z",scope:"local_fixed_source_only",network_used:false,counts:{pass:999},manifest:[{file:"app.js",sha256:"a".repeat(64),bytes:30}],findings:[{id:"S01",title:"Fixture",status:"review",details:"Fixture only",recommendation:"Review",evidence:[{file:"app.js",line:1}]}]});
test("legacy Replay/backtest retired; only public market read endpoints",()=>{
 for(const p of ["/latest?session=day","/daily?days=20","/dates","/bars?contract=TMF202612&trade_date=2026-12-15&session=day","/health/data-quality"])a.equal(C.allowedApi(p,undefined),true,p);
 for(const p of ["/replay/id_123","/replay","/backtest"])a.equal(C.allowedApi(p,undefined),false,p);
 for(const [p,b] of [["/replay",{contract:"TMF202612",trade_date:"2026-12-15",session:"day",auto_stop:true}],["/replay/id_123/advance",{n:5}],["/replay/id_123/control",{action:"STOP_NEW"}],["/backtest",{date_from:"2026-12-15",date_to:"2026-12-20",split:"validate",auto_stop:false}]])a.equal(C.allowedApi(p,b),false,p);
});
test("deny arbitrary paths, unknown methods, duplicate/query forwarding, extra fields",()=>{
 for(const p of ["//evil.example","/orders","/api/broker/account","/replay/../orders","/replay/%2F","/latest?session=day&session=night","/latest?session=day&url=evil","/dates?x=1","/dates#fragment"])a.equal(C.allowedApi(p,undefined),false,p);
 for(const [p,b] of [["/orders",{}],["/dates",{}],["/replay/x/advance",{n:0}],["/replay/x/advance",{n:1001}],["/replay/x/control",{action:"ORDER"}],["/replay/x/control",{action:"RESUME",token:"x"}],["/backtest",{}]])a.equal(C.allowedApi(p,b),false,p);
});
test("report counts recomputed rather than trust supplied claims",()=>{const r=S.validate(snapshot());a.equal(r.counts.pass,0);a.equal(r.counts.review,1);});
test("reject wrong scope/malformed report/path/duplicate finding",()=>{for(const r of [{...snapshot(),network_used:true},{...snapshot(),scope:"external"},{...snapshot(),findings:[{...snapshot().findings[0],evidence:[{file:"../config.js",line:1}]}]},{...snapshot(),findings:[snapshot().findings[0],snapshot().findings[0]]}])a.throws(()=>S.validate(r));});
test("report content text remains data; extra fields not returned",()=>{const r=snapshot();r.findings[0].title="<script>alert(1)</script>";r.findings[0].secret="fixture";const v=S.validate(r);a.equal(v.findings[0].title,r.findings[0].title);a.equal(v.findings[0].secret,undefined);});

