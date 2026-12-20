"use strict";
const cfg=window.TMF_CONFIG||{}, CORE=window.TMFCore;
const API=String(cfg.API_BASE||"https://tmf-api-awf53zwipa-de.a.run.app").replace(/\/$/,""), SB=String(cfg.SUPABASE_URL||"").replace(/\/$/,""), ANON=cfg.SUPABASE_ANON_KEY||"";
const validHTTPS=v=>{try{const u=new URL(v);return u.protocol==="https:"&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname==="/"}catch{return false}};
const AUTH_READY=validHTTPS(SB)&&typeof ANON==="string"&&ANON.length>0;
const $=id=>document.getElementById(id), all=s=>[...document.querySelectorAll(s)], esc=v=>String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num=v=>v==null||v===""||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString("zh-TW",{maximumFractionDigits:2});
const tm=v=>v?new Date(v).toLocaleTimeString("zh-TW",{hour12:false,hour:"2-digit",minute:"2-digit",timeZone:"Asia/Taipei"}):"—";
const pct=v=>v==null?"—":num(100*Number(v))+"%";
const text=(id,v)=>{$(id).textContent=v??"—"};
const put=(id,v)=>{$(id).innerHTML=v};
const get=(key,def="")=>{try{return sessionStorage.getItem(key)??def}catch{return def}};
const set=(key,v)=>{try{sessionStorage.setItem(key,v)}catch{}};
const pref=(key,def="")=>{try{return localStorage.getItem(key)??def}catch{return def}};
const save=(key,v)=>{try{localStorage.setItem(key,v)}catch{}};
let token=get("tmf-vnext-token"), session="day", marketSeq=0, dailySeq=0, marketBusy=false, dates=null, barData=[], barSeq=0, intelData=null, intelBusy=false, current="market";
let authEpoch=0, authVerified=false, healthSeq=0, quality="unknown";
const hash=new URLSearchParams(location.hash.slice(1));
if(hash.has("access_token")&&!AUTH_READY)history.replaceState(null,"",location.pathname+location.search);
if(hash.has("access_token")&&AUTH_READY){set("tmf-vnext-rep","");set("tmf-vnext-uncertain","");token=hash.get("access_token");set("tmf-vnext-token",token);history.replaceState(null,"",location.pathname+location.search)}
function loginUI(){text("login",token?"登出":AUTH_READY?"登入":"設定登入");text("loginStatus",token?"已取得登入憑證 · 研究服務獨立":AUTH_READY?"未登入":"登入尚未設定")}
function clearSession(){clearBrokerSnapshot();authEpoch++;authVerified=false;token="";set("tmf-vnext-token","");set("tmf-vnext-rep","");set("tmf-vnext-uncertain","");loginUI()}
function apiStatus(ok,msg){$("apiStatus").className=ok?"ok":"bad";put("apiStatus",'<span class="status-dot"></span>'+esc(msg))}
async function request(url,options={},timeout=25000){
 const ctrl=new AbortController(), clock=setTimeout(()=>ctrl.abort(),timeout);
 try{const r=await fetch(url,{...options,signal:ctrl.signal,cache:"no-store",credentials:"omit",redirect:"error",referrerPolicy:"no-referrer"});let d;try{d=await r.json()}catch{throw Error("非 JSON 回應（HTTP "+r.status+"）")};if(!r.ok)throw Error("HTTP "+r.status+" · "+(typeof d.detail==="string"?d.detail:typeof d.error==="string"?d.error:r.statusText));return d}
 catch(e){if(e.name==="AbortError")throw Error("連線逾時");throw e}finally{clearTimeout(clock)}
}
async function api(path,body){if(!CORE.allowedApi(path,body))throw Error("不允許的研究 API 路由或參數");if(!validHTTPS(API))throw Error("API_BASE 必須是 HTTPS origin");const isPrivate=CORE.protectedPath(path), epoch=authEpoch,headers={};if(isPrivate){if(!token)throw Error("需要登入");headers.Authorization="Bearer "+token}if(body!==undefined)headers["Content-Type"]="application/json";try{const d=await request(API+path,{method:body===undefined?"GET":"POST",headers,body:body===undefined?undefined:JSON.stringify(body)},body===undefined?20000:90000);if(isPrivate&&epoch!==authEpoch)throw Error("登入狀態已變更");if(isPrivate){authVerified=true;loginUI()}return d}catch(e){if(isPrivate&&epoch===authEpoch&&e.message.includes("HTTP 401"))clearSession();throw e}}
const query=(path,obj)=>path+"?"+new URLSearchParams(obj);
const metric=(name,v)=>'<div class="metric"><small>'+esc(name)+'</small><b>'+esc(v)+'</b></div>';
const kv=(name,v)=>'<div class="kv"><span>'+esc(name)+'</span><span>'+esc(v)+'</span></div>';
function showError(id,msg){const el=$(id);el.classList.add("notice","error");el.textContent=msg}
function clearError(id){$(id).classList.remove("error")}
function table(id,headers,rows){const el=$(id);el.classList.remove("empty");el.innerHTML="<table><thead><tr>"+headers.map(h=>"<th>"+esc(h)+"</th>").join("")+"</tr></thead><tbody>"+rows.map(row=>"<tr>"+row.map(c=>"<td>"+c+"</td>").join("")+"</tr>").join("")+"</tbody></table>";if(!rows.length){el.classList.add("empty");el.textContent="無資料"}}
function exportFile(name,content,kind="application/json"){const u=URL.createObjectURL(new Blob([content],{type:kind})),a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),5000)}
function csv(rows){return "\uFEFF"+rows.map(r=>r.map(CORE.csvCell).join(",")).join("\r\n")}
function setOptions(id,rows,value){const el=$(id),old=value??el.value;el.replaceChildren(...rows.map(([v,label])=>new Option(label,v)));if(rows.some(r=>r[0]===old))el.value=old}
function setTheme(theme){document.documentElement.dataset.theme=theme;save("tmf-theme",theme);text("theme",theme==="light"?"深色模式":"淺色模式");redraw()}
$("theme").onclick=()=>setTheme(document.documentElement.dataset.theme==="light"?"dark":"light");
$("login").onclick=()=>{if(token){if((repBusy||uncertain||btBusy)&&!confirm("仍有請求或結果不確定。登出只清除本機畫面，不能取消後端操作。確定？"))return;clearSession()}else{$("loginDialog").showModal();if(!AUTH_READY)text("loginMessage","請依 README 將原專案公開 Supabase 設定填入 config.js。")}};
$("closeLogin").onclick=()=>$("loginDialog").close();
$("loginForm").onsubmit=async e=>{e.preventDefault();$("sendLogin").disabled=true;text("loginMessage","寄送中…");try{if(!AUTH_READY)throw Error("尚未設定 Supabase 登入");if(location.protocol==="file:")throw Error("請使用 HTTP 伺服器部署，並設定 Supabase 允許的回呼網址");await request(SB+"/auth/v1/otp?redirect_to="+encodeURIComponent(location.origin+location.pathname),{method:"POST",headers:{"Content-Type":"application/json",apikey:ANON},body:JSON.stringify({email:$("email").value.trim(),create_user:false})});text("loginMessage","登入連結已寄出；請從信件開啟。")}catch(error){text("loginMessage",error.message)}finally{$("sendLogin").disabled=false}};
/* Canvas chart: frontend presentation only; no market data or MA synthesis. */
const chartState=new Map();
function cs(name){return getComputedStyle(document.documentElement).getPropertyValue(name).trim()}
function chart(id,items,mode="candles",marks=[],color="--accent"){const el=$(id);el.onmousemove=null;el.onmouseleave=null;const tip=el.parentElement.querySelector?.(".chart-tip");if(tip)tip.hidden=true;chartState.set(id,{items:items||[],mode,marks,color});paint(id)}
function redraw(){for(const id of chartState.keys())paint(id)}
function paint(id){
 const el=$(id),st=chartState.get(id);if(!st||!el.getClientRects().length)return;
 const w=Math.floor(el.clientWidth),h=Math.floor(el.clientHeight);if(!w||!h)return;const dpr=Math.min(2,devicePixelRatio||1);el.width=w*dpr;el.height=h*dpr;const x=el.getContext("2d");x.scale(dpr,dpr);x.clearRect(0,0,w,h);
 const data=st.items,ln=st.mode==="line",n=data.length;
 x.font="11px system-ui";x.fillStyle=cs("--muted");if(!n){x.fillText("尚無資料",14,25);return}
 const pad=64, W=w-pad-9, H=h-(ln?35:70), Y=16;
 let values=ln?data.filter(v=>v!=null).map(Number):data.flatMap(b=>[Number(b.high),Number(b.low),...(["ma5","ma10","ma20"].map(k=>b[k]).filter(v=>v!=null).map(Number))]);values=values.filter(Number.isFinite);if(!values.length)return;
 let hi=Math.max(...values),lo=Math.min(...values);if(ln){hi=Math.max(0,hi);lo=Math.min(0,lo)}let spread=hi-lo||1;hi+=spread*.04;lo-=spread*.04;const yy=v=>Y+(hi-v)/(hi-lo)*H, bw=W/n, xx=i=>ln?9+W*i/Math.max(n-1,1):9+bw*(i+.5);
 x.lineWidth=1;x.strokeStyle=cs("--line");x.fillStyle=cs("--muted");for(let j=0;j<=4;j++){const val=hi-(hi-lo)*j/4,py=yy(val);x.beginPath();x.moveTo(9,py);x.lineTo(W+9,py);x.stroke();x.fillText(num(val),W+13,py+3)}
 if(ln){x.strokeStyle=cs(st.color);x.lineWidth=2;x.beginPath();let start=true;data.forEach((v,i)=>{if(v==null||!Number.isFinite(Number(v))){start=true;return}if(start)x.moveTo(xx(i),yy(v));else x.lineTo(xx(i),yy(v));start=false});x.stroke();return}
 const maxV=Math.max(1,...data.map(b=>Number(b.volume)||0));
 data.forEach((b,i)=>{if(![b.open,b.high,b.low,b.close].every(v=>v!=null&&Number.isFinite(Number(v))))return;const px=xx(i), col=Number(b.close)>=Number(b.open)?cs("--up"):cs("--down");x.strokeStyle=col;x.fillStyle=col;x.beginPath();x.moveTo(px,yy(b.high));x.lineTo(px,yy(b.low));x.stroke();const top=yy(Math.max(b.open,b.close)),bottom=yy(Math.min(b.open,b.close));x.fillRect(px-Math.max(1,bw*.31),top,Math.max(1,bw*.62),Math.max(1,bottom-top));x.globalAlpha=.5;const vh=30*(Number(b.volume)||0)/maxV;x.fillRect(px-Math.max(1,bw*.31),h-26-vh,Math.max(1,bw*.62),vh);x.globalAlpha=1;if(i%Math.max(1,Math.ceil(n/Math.max(2,Math.floor(W/78))))===0){x.fillStyle=cs("--muted");x.fillText(b.label||tm(b.bar_end_utc),Math.max(9,px-15),h-8)}});
 [["ma5","#d4ac62"],["ma10","#80a9e6"],["ma20","#b098d8"]].forEach(([k,c])=>{x.strokeStyle=c;x.lineWidth=1.2;x.beginPath();let start=true;data.forEach((b,i)=>{if(!CORE.finite(b[k])){start=true;return}start?x.moveTo(xx(i),yy(b[k])):x.lineTo(xx(i),yy(b[k]));start=false});x.stroke()});
 for(const m of st.marks){const i=data.findIndex(b=>b.bar_end_utc===m.bar_end_utc);if(i<0)continue;const b=data[i],v=m.event==="ENTRY_FILL"||m.event==="EXIT_FILL"?"●":m.event==="SIGNAL_ACCEPTED"?(m.reason==="ENTER_SHORT"?"▼":"▲"):m.event.includes("RISK")?"!":"";if(v){x.fillStyle=cs("--warn");x.fillText(v,xx(i)-3,Math.max(10,yy(b.high)-8))}}
 el.onmousemove=e=>{const tip=el.parentElement.querySelector(".chart-tip");if(!tip)return;const idx=Math.min(n-1,Math.max(0,Math.floor((e.clientX-el.getBoundingClientRect().left-9)/bw))),b=data[idx];tip.textContent=(b.label||tm(b.bar_end_utc))+"  開 "+num(b.open)+"  高 "+num(b.high)+"\n低 "+num(b.low)+"  收 "+num(b.close)+"  量 "+num(b.volume);tip.hidden=false};el.onmouseleave=()=>{const tip=el.parentElement.querySelector(".chart-tip");if(tip)tip.hidden=true}
}
window.addEventListener("resize",redraw);
async function go(view){if(view==="replay"||view==="backtest"){window.location.assign("quant.html#"+view);return}if(!$(view))return;current=view;all(".view").forEach(el=>el.hidden=el.id!==view);all("[data-view]").forEach(b=>{b.classList.toggle("active",b.dataset.view===view);b.setAttribute("aria-current",b.dataset.view===view?"page":"false")});window.scrollTo({top:0});redraw();if(view==="bars")await initBars();if(view==="health")await refreshHealth();if(view==="intel")await checkBridge()}
all("[data-view]").forEach(b=>b.onclick=()=>go(b.dataset.view));
all("[data-goto]").forEach(b=>b.onclick=()=>go(b.dataset.goto));
function latestSource(d){return [d.data_as_of&&"資料截至 "+d.data_as_of,d.source_label,d.data_source,d.next_update_hint].filter(Boolean).join(" · ")}
function emptyMarket(){text("price","—");text("change","—");$("price").className="price mono";$("change").className="change";put("marketMetrics",["開盤","最高","最低","成交量","振幅","前盤收"].map(k=>metric(k,"—")).join(""));chart("marketChart",[])}
async function market(which=session){
 session=which;const seq=++marketSeq;$("marketDay").classList.toggle("active",which==="day");$("marketNight").classList.toggle("active",which==="night");text("latestStatus","載入中…");text("contractLabel","微台指期");text("marketDate","等候資料");emptyMarket();text("marketSource","查詢最新完整盤…");marketBusy=true;
 try{const d=await api(query("/latest",{session:which}));if(seq!==marketSeq)return;const s=d.summary;if(!s||!CORE.finite(s.close)||!Array.isArray(d.bars)||!d.bars.length)throw Error("行情回應格式不完整");d.bars=CORE.bars(d.bars);apiStatus(true,"行情 API 已連線");text("contractLabel",d.contract);text("marketDate",d.trade_date+" · "+(which==="day"?"日盤":"夜盤"));text("price",num(s.close));text("change",s.change==null?"—":(s.change>0?"+":"")+num(s.change)+" 點 · "+num(s.change_pct)+"%");$("price").className="price mono "+(s.change>0?"up":s.change<0?"down":"");$("change").className="change "+(s.change>0?"up":s.change<0?"down":"");put("marketMetrics",[["開盤",num(s.open)],["最高",num(s.high)],["最低",num(s.low)],["成交量",num(s.volume)],["振幅",s.amplitude_pct==null?"—":num(s.amplitude_pct)+"%"],["前盤收",num(s.prev_close)]].map(([k,v])=>metric(k,v)).join(""));text("latestStatus","K 棒 "+s.n_bars+"/"+s.expected_bars+(d.data_gaps?.length?" · 缺口 "+d.data_gaps.length+" 根":""));text("marketSource",latestSource(d)+(d.rollover?" · 換月 "+d.prev_contract+" → "+d.contract:""));chart("marketChart",d.bars)}
 catch(e){if(seq!==marketSeq)return;apiStatus(false,"行情 API 無法連線");text("latestStatus","無法取得行情");text("marketSource",e.message+"。不顯示任何價格，可按更新重試。");emptyMarket()}
 finally{if(seq===marketSeq)marketBusy=false}
}
async function daily(){const seq=++dailySeq;try{const d=await api("/daily?days=20");if(seq!==dailySeq)return;chart("dailyChart",CORE.bars(d.daily,"trade_date").map(b=>({...b,label:String(b.trade_date).slice(5)})));const rolls=(d.daily||[]).filter(b=>b.rollover_from).map(b=>b.trade_date+" "+b.rollover_from+"→"+b.contract);text("dailySource",latestSource(d)+(rolls.length?" · 換月 "+rolls.join("；"):""))}catch(e){if(seq!==dailySeq)return;chart("dailyChart",[]);text("dailySource","日 K 無法取得："+e.message)}}
$("marketDay").onclick=()=>market("day");$("marketNight").onclick=()=>market("night");$("marketRefresh").onclick=()=>{market();daily();refreshHealth()};
async function loadDates(force=false){if(!dates||force){const d=await api("/dates");dates=CORE.dateRows(d)}return dates}
function datesOpts(d){return [...new Map(d.map(v=>[v.trade_date+"|"+v.contract,[v.trade_date+"|"+v.contract,v.trade_date+" · "+v.contract]])).values()].sort((a,b)=>b[0].localeCompare(a[0]))}
async function initBars(){try{setOptions("barDate",datesOpts((await loadDates()).filter(x=>x.session===$("barSession").value)));if(!barData.length)await loadBars()}catch(e){showError("barInfo",e.message)}}
async function loadBars(){const sel=$("barDate").value;if(!sel)return;const seq=++barSeq,[trade_date,contract]=sel.split("|");barData=[];chart("barChart",[]);renderBars();clearError("barInfo");text("barInfo","載入中…");try{const d=await api(query("/bars",{contract,trade_date,session:$("barSession").value}));if(seq!==barSeq)return;barData=CORE.bars(d.bars);text("barTitle",trade_date+" · "+contract+" · "+($("barSession").value==="day"?"日盤":"夜盤"));text("barInfo",barData.length+"/"+d.expected_n+" 根 · "+(d.data_gaps?.length?"缺口 "+d.data_gaps.length+" 根":Array.isArray(d.data_gaps)?"無回報缺口":"缺口未確認")+" · "+latestSource(d));chart("barChart",barData);renderBars()}catch(e){if(seq===barSeq)showError("barInfo",e.message+"。不補造資料。")}}
function renderBars(){const f=$("barFilter").value;table("barTable",["時間","開","高","低","收","成交量"],barData.filter(b=>tm(b.bar_end_utc).includes(f)).map(b=>[tm(b.bar_end_utc),num(b.open),num(b.high),num(b.low),'<span class="'+(b.close>=b.open?"up":"down")+'">'+num(b.close)+'</span>',num(b.volume)]));$("barExport").disabled=!barData.length}
$("barDate").onchange=loadBars;$("barSession").onchange=()=>{if(dates)setOptions("barDate",datesOpts(dates.filter(x=>x.session===$("barSession").value)));if(!$("barDate").value){barSeq++;barData=[];chart("barChart",[]);renderBars();text("barInfo","此盤別無可用日期");return}loadBars()};$("barRefresh").onclick=loadBars;$("barFilter").oninput=renderBars;$("barExport").onclick=()=>exportFile("tmf-bars.csv",csv([["time","open","high","low","close","volume"],...barData.map(b=>[b.bar_end_utc,b.open,b.high,b.low,b.close,b.volume])]),"text/csv;charset=utf-8");
async function refreshHealth(){
 const seq=++healthSeq; text("healthStatus","檢查中…");try{const q=await api("/health/data-quality"),s=q.sessions||{},t=q.tests||{},e=q.engine_selfcheck||{},ing=q.ingest||{};if(seq!==healthSeq)return;if(!["red","yellow","green"].includes(q.status))throw Error("驗證回應狀態未確認");const checkArr=(v)=>Array.isArray(v)?v.length===0:null;
 const checks=[[checkArr(s.bad_count),"每盤根數（日60／結算57／夜168）",s.checked==null?"未回報":"檢查 "+s.checked+" 盤 · "+JSON.stringify(s.bad_count||[])],[checkArr(s.weekend_night),"週末夜盤",JSON.stringify(s.weekend_night??"未回報")],[checkArr(s.has_1500_bar),"夜盤首根 15:05",JSON.stringify(s.has_1500_bar??"未回報")],[checkArr(q.gaps),"資料缺口",JSON.stringify(q.gaps??"未回報")],[e.ok,"原行情服務引擎（非 V7.1）","預期 "+num(e.expected_net)+" · 實際 "+num(e.got)+" · "+(e.note||"")],[t.passed==null?null:t.passed===t.total,"自動測試",t.passed==null?t.note:(t.passed+"/"+t.total+" · "+(t.run_at||"")+" · "+(t.commit_sha||""))],...["day","night"].map(k=>{const v=ing[k]||{};return [v.stale?false:v.last_run?true:null,(k==="day"?"日盤":"夜盤")+"匯入排程",v.last_run?[v.trade_date,v.status,v.bars+" 根",v.last_run].join(" · "):v.note]})];quality=q.status;$("qualityBanner").hidden=q.status==="green";$("qualityBanner").classList.toggle("error",q.status==="red");text("qualityText",q.status==="red"?"資料品質異常；請先查核，不宜解讀策略表現。":"資料品質待確認。");text("healthStatus",q.status==="green"?"通過":q.status==="red"?"異常":"待確認");$("healthResults").classList.remove("empty");put("healthResults",'<p class="source">'+esc(latestSource(q)+" · 原始 "+num(q.raw_bars)+" 根 / 正規化 "+num(q.normalized_bars)+" 根")+'</p>'+checks.map(([ok,name,detail])=>'<div class="check-row '+(ok===true?"good":ok===false?"fail":"")+'"><div class="indicator"></div><div><strong>'+esc(name)+' · '+(ok===true?"通過":ok===false?"異常":"未確認")+'</strong><p>'+esc(detail)+'</p></div></div>').join(""));$("marketHealth").classList.remove("empty");put("marketHealth",kv("整體狀態",$("healthStatus").textContent)+kv("原始資料",num(q.raw_bars)+" 根")+kv("資料缺口",Array.isArray(q.gaps)?q.gaps.length:"—")+kv("引擎一致性",e.ok===true?"通過":e.ok===false?"異常":"未確認")+kv("測試",t.passed==null?"未回報":t.passed+"/"+t.total));}
 catch(e){if(seq!==healthSeq)return;quality="unknown";$("qualityBanner").hidden=false;$("qualityBanner").classList.remove("error");text("qualityText","資料品質無法確認；請重試，不視為通過。");text("healthStatus","無法確認");$("healthResults").classList.add("empty");text("healthResults","無法取得資料品質："+e.message);$("marketHealth").classList.add("empty");text("marketHealth","無法確認資料品質，請重試。")}}
$("healthRefresh").onclick=refreshHealth;
/* Agent Reach: normalized evidence only, no trading token or command path. */
let bridgeOnline=false;
async function checkBridge(){text("agentStatus","檢查中…");bridgeOnline=false;try{if(location.protocol!=="http:"||!["127.0.0.1","localhost"].includes(location.hostname))throw Error("靜態或非本機模式：可讀取快照");const d=await request("/api/intel/health",{},7000);if(d.service!=="tmf-agent-reach-vnext")throw Error("非新版 bridge");bridgeOnline=d.installed===true;text("agentStatus",bridgeOnline?"CLI 已找到":"CLI 尚未安裝");text("bridgeDetail",d.message);return bridgeOnline}catch(e){text("agentStatus","未連線");text("bridgeDetail",e.message);return false}}
$("intelHealth").onclick=checkBridge;
const sourceNames={web:"網頁",github:"GitHub",youtube:"YouTube",bilibili:"Bilibili"};
function checkSnapshot(d){if(!d||d.schema_version!=="1.0.0"||!["complete","partial","failed"].includes(d.state)||!Array.isArray(d.items)||d.items.length>320||!Array.isArray(d.sources)||!Array.isArray(d.queries))throw Error("不支援的情報格式");return d}
function renderIntel(){const el=$("intelResults");el.replaceChildren();if(!intelData){el.classList.add("empty");el.textContent="尚無情報";return}el.classList.remove("empty");const selected=$("intelFilter").value,fresh=$("intelFresh").checked,states={complete:"全部來源回應",partial:"部分來源失敗",failed:"所有來源失敗"};const heading=document.createElement("p");heading.className="notice";heading.textContent=states[intelData.state]+" · "+(intelData.generated_at||"時間未回報")+" · "+intelData.items.length+" 筆去重結果（未查證）";el.append(heading);
for(const source of intelData.sources){if(!source||typeof source!=="object")continue;const row=document.createElement("div");row.className="source result";row.textContent=(sourceNames[source.channel]||source.channel)+" · "+source.query+" · "+(source.status==="ok"?"已回應 "+source.result_count+" 筆":"失敗："+(source.error_code||"未知")+(source.cached?"；保留舊快照":""))+" · "+(source.checked_at||"時間未回報");el.append(row)}
let count=0;
for(const item of intelData.items){if(!item||typeof item.title!=="string"||!CORE.safeLink(item.url)||!Array.isArray(item.evidence))continue;const evidence=item.evidence.filter(e=>e&&(!selected||e.channel===selected)&&(!fresh||e.stale===false&&!intelData.imported));if(!evidence.length)continue;count++;const r=document.createElement("article");r.className="result"+(evidence.every(e=>e.stale)||intelData.imported?" stale":"");const h=document.createElement("h3"),a=document.createElement("a");a.textContent=item.title;a.href=CORE.safeLink(item.url);a.target="_blank";a.rel="noopener noreferrer";h.append(a);r.append(h);const m=document.createElement("div");m.className="source";m.textContent="發布："+(item.published_at||"未回報")+" · 取得："+(item.retrieved_at||"未回報")+" · "+(item.author||"作者未回報")+" · 未查證";r.append(m);for(const e of evidence){const tag=document.createElement("span");tag.className="evidence-tag";tag.textContent=(sourceNames[e.channel]||e.channel)+" · "+(e.stale?"舊快照":intelData.imported?"匯入快照":"本次取得")+" · "+e.query;r.append(tag)}const snippet=document.createElement("p");snippet.textContent=String(item.snippet||"").slice(0,650);r.append(snippet);el.append(r)}
if(!count){const p=document.createElement("p");p.className="empty";p.textContent="沒有符合條件的可用結果。";el.append(p)}$("intelExport").disabled=false;text("marketIntel",states[intelData.state]+" · "+intelData.items.length+" 筆 · "+(intelData.generated_at||"")+" · "+(intelData.imported?"匯入快照":"本機搜尋"))}
$("intelFilter").onchange=renderIntel;$("intelFresh").onchange=renderIntel;
$("intelSnapshot").onclick=()=>$("snapshotFile").click();
$("snapshotFile").onchange=async()=>{const file=$("snapshotFile").files[0];if(!file)return;try{if(file.size>2_000_000)throw Error("快照檔過大");if(intelBusy)throw Error("搜尋執行中");intelData={...checkSnapshot(JSON.parse(await file.text())),imported:true};renderIntel();text("intelMessage","已讀取本地快照；不代表即時或已查證。")}catch(e){text("intelMessage","匯入失敗："+e.message)}finally{$("snapshotFile").value=""}};
$("intelForm").onsubmit=async e=>{e.preventDefault();if(intelBusy)return;const channels=all(".channels input:checked").map(e=>e.value),q=$("intelQuery").value.trim();if(!q||!channels.length){text("intelMessage","請輸入關鍵字並選至少一個來源");return}intelBusy=true;$("intelSearch").disabled=true;text("intelMessage","搜尋中，最多四個來源…");try{if(!await checkBridge())throw Error("CLI 未連線");intelData=checkSnapshot(await request("/api/intel/search",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:q,channels})},100000));renderIntel();text("intelMessage","搜尋結束；失敗與快照已分開標示。")}catch(e){text("intelMessage","搜尋失敗："+e.message+"。保留先前結果（非本次）。");if(intelData){intelData={...intelData,imported:true};renderIntel()}}finally{intelBusy=false;$("intelSearch").disabled=false}};
$("intelExport").onclick=()=>intelData&&exportFile("tmf-intelligence.json",JSON.stringify(intelData,null,2));

/* Broker links: frozen official catalog, no fetch, no broker credentials, no execution. */
const BROKER=window.TMFBroker;
let selectedBroker=BROKER.get(pref("tmf-broker-provider"))?.id||"", brokerSnapshot=null, brokerEpoch=0;
const localBrokerMode=location.protocol==="file:"||location.protocol==="http:"&&["127.0.0.1","localhost"].includes(location.hostname);
function clearBrokerSnapshot(){
 brokerEpoch++;brokerSnapshot=null;
 text("brokerAccountStatus","未連線");text("brokerEquity","—");text("brokerMargin","—");text("brokerPositionsCount","—");text("brokerPositionTable","尚無持倉資料。");text("brokerAccountInfo","尚未取得券商資料；需指定期貨商與驗證唯讀權限。");
}
function displayBrokerSnapshot(raw){
 if(!localBrokerMode||!selectedBroker)throw Error("請在本機選擇期貨商，不可在公開網站匯入帳戶資料");
 const snap=BROKER.validateReadOnlySnapshot(raw,selectedBroker);brokerSnapshot=snap;
 text("brokerAccountStatus","本機快照 · 未連線");text("brokerEquity",num(snap.equity));text("brokerMargin",num(snap.available_margin));text("brokerPositionsCount",snap.positions.length);
 text("brokerAccountInfo",(snap.stale?"陳舊快照":"匯入快照")+" · "+snap.as_of+" · 非即時、來源未獨立驗證，不會送往交易引擎。");
 table("brokerPositionTable",["合約","方向","口數","平均成本","未實現損益"],snap.positions.map(p=>[esc(p.contract),esc(p.side),esc(p.quantity),esc(num(p.average_price)),esc(num(p.unrealized_pnl))]));
}
$("brokerSnapshot").disabled=!localBrokerMode;
$("brokerSnapshot").onclick=()=>{if(localBrokerMode)$("brokerSnapshotFile").click()};
$("brokerSnapshotClear").onclick=clearBrokerSnapshot;
$("brokerSnapshotFile").onchange=async()=>{const f=$("brokerSnapshotFile").files?.[0];if(!f)return;const epoch=++brokerEpoch;try{if(!localBrokerMode||f.size>100000)throw Error("僅允許本機小型快照");const raw=JSON.parse(await f.text());if(epoch===brokerEpoch)displayBrokerSnapshot(raw)}catch(e){if(epoch===brokerEpoch){clearBrokerSnapshot();text("brokerAccountInfo","匯入拒絕：格式、來源或範圍不符。")}}finally{$("brokerSnapshotFile").value=""}};
function renderBrokerPreference(id){
 const provider=BROKER.get(id);if(selectedBroker!==(provider?.id||""))clearBrokerSnapshot();selectedBroker=provider?.id||"";
 $("brokerSelect").value=selectedBroker;
 const link=$("brokerPreferredLink");link.hidden=!provider;
 if(provider)link.setAttribute("href",provider.url);else link.removeAttribute?.("href");
 text("brokerPreference",provider?"常用期貨商："+provider.name+" · 僅捷徑，帳戶未連線。":"尚未選擇；僅儲存期貨商代號，不代表帳戶連線。");
}
function initBroker(){
 setOptions("brokerSelect",[["","未選擇"],...BROKER.PROVIDERS.map(p=>[p.id,p.name])],selectedBroker);
 // All content is immutable allowlisted directory and escaped. No user-supplied URLs.
 put("brokerDirectory",BROKER.PROVIDERS.map(p=>'<a class="broker-link" href="'+esc(p.url)+'" target="_blank" rel="noopener noreferrer"><span><strong>'+esc(p.name)+'</strong><small>'+esc(new URL(p.url).hostname)+'</small></span><span aria-hidden="true">↗</span></a>').join(""));
 $("brokerSelect").onchange=()=>{const id=$("brokerSelect").value;renderBrokerPreference(id);save("tmf-broker-provider",selectedBroker)};
 renderBrokerPreference(selectedBroker);
}
initBroker();

/* Local-only security task history. Never send trading token or external target. */
const SECURITY=window.TMFSecurity;
let secReports=[],secCurrent=null,secBusy=false,secEpoch=0;
const secLabels={pass:"通過狹義檢查",fail:"未通過",review:"需人工審閱",not_tested:"未測試"};
function renderSecurity(){
 const report=secCurrent?.report;
 $("secExport").disabled=!report;
 put("secMetrics",Object.entries(secLabels).map(([k,v])=>metric(v,report?report.counts[k]:"—")).join(""));
 if(!report){text("secFindings","尚無報告。");text("secManifest","尚無報告。");text("secHistory","尚無紀錄");return}
 text("secStatus",(secCurrent.imported?"匯入報告（來源未獨立驗證）":"本機固定檔案審查已完成")+" · "+report.generated_at+" · "+report.run_id+"。不代表正式服務安全。");
 const filter=$("secFilter").value;
 const displayed=report.findings.filter(f=>!filter||f.status===filter);
 put("secFindings",displayed.length?displayed.map(f=>'<article class="sec-finding"><div class="rowline"><span class="sec-status '+esc(f.status)+'">'+esc(secLabels[f.status])+'</span><strong>'+esc(f.id+" · "+f.title)+'</strong></div><p>'+esc(f.details)+'</p><p class="muted">修復：'+esc(f.recommendation)+'</p>'+(f.evidence.length?'<details><summary>證據位置（'+f.evidence.length+'）</summary><ul>'+f.evidence.map(e=>'<li>'+esc(e.file+":"+e.line)+'</li>').join("")+'</ul></details>':"")+'</article>').join(""):"沒有符合篩選條件的項目。");
 $("secFindings").classList.remove("empty");
 table("secManifest",["檔案","bytes","SHA-256"],report.manifest.map(m=>[esc(m.file),esc(m.bytes),'<code class="digest">'+esc(m.sha256)+'</code>']));
 put("secHistory",secReports.map((r,i)=>'<button class="sec-history" data-sec-run="'+i+'">'+esc(r.report.generated_at)+'<small>'+esc((r.imported?"匯入":"本機")+" · 未通過 "+r.report.counts.fail+" · 待審 "+r.report.counts.review)+'</small></button>').join(""));
 $("secHistory").classList.remove("empty");all("[data-sec-run]").forEach(b=>b.onclick=()=>{const r=secReports[Number(b.dataset.secRun)];if(r){secCurrent=r;renderSecurity()}});
}
function acceptSec(raw,imported){const report=SECURITY.validate(raw);secCurrent={report,imported};secReports=[secCurrent,...secReports].slice(0,5);renderSecurity()}
$("secRun").onclick=async()=>{if(secBusy)return;if(location.protocol!=="http:"||!["127.0.0.1","localhost"].includes(location.hostname)){text("secStatus","請啟動本機 bridge.py 或匯入 CLI 報告。靜態預覽不執行掃描。");return}
 secBusy=true;const epoch=++secEpoch;$("secRun").disabled=true;text("secStatus","檢查固定原始碼檔案中…");try{const raw=await request("/api/security/audit",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"},12000);if(epoch===secEpoch)acceptSec(raw,false)}catch(e){if(epoch===secEpoch)text("secStatus","審查失敗，未取得新報告："+e.message)}finally{secBusy=false;$("secRun").disabled=false}};
$("secImport").onclick=()=>$("secFile").click();
$("secFile").onchange=async()=>{const f=$("secFile").files?.[0];if(!f)return;const epoch=++secEpoch;try{if(f.size>200000)throw Error("報告過大");const raw=JSON.parse(await f.text());if(epoch===secEpoch)acceptSec(raw,true)}catch(e){if(epoch===secEpoch)text("secStatus","匯入失敗："+e.message)}finally{$("secFile").value=""}};
$("secFilter").onchange=renderSecurity;
$("secClear").onclick=()=>{secEpoch++;secReports=[];secCurrent=null;renderSecurity();text("secStatus","已清除本機工作階段紀錄。")};
$("secExport").onclick=()=>{if(secCurrent)exportFile("tmf-security-report.json",JSON.stringify(secCurrent.report,null,2))};

setTheme(pref("tmf-theme","dark"));loginUI();emptyMarket();renderBars();$("intelExport").disabled=true;market();daily();refreshHealth();
setInterval(()=>{if(current==="market"&&!marketBusy){market();daily()}},300000);

