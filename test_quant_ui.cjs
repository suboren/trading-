const {test}=require("node:test"),a=require("node:assert/strict"),fs=require("node:fs");
const html=fs.readFileSync("quant.html","utf8"),js=fs.readFileSync("quant-ui.js","utf8");
test("quant UI DOM identifiers and non-network public default",()=>{
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]);a.equal(new Set(ids).size,ids.length);
 for(const match of js.matchAll(/\$\("([^"]+)"\)/g))a.ok(ids.includes(match[1]),match[1]);
 a.ok(js.includes('if(!local)'));a.ok(js.includes('credentials:"omit"'));
 a.ok(!js.includes("Authorization"));a.ok(!js.includes("innerHTML"));
});
test("unified navigation and classic absent from Pages artifact source",()=>{
 const index=fs.readFileSync("index.html","utf8"),build=fs.readFileSync("build_pages.py","utf8");
 a.ok(!index.includes('classic.html'));a.ok(!index.includes('id="replay"'));a.ok(!index.includes('id="backtest"'));
 a.ok(build.includes('"quant.html","quant-ui.js","quant.css"'));a.ok(!build.includes('"classic.html"'));
});
