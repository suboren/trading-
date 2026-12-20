# trading-
TMF 微台指工作台（GitHub Pages：https://suboren.github.io/trading-/）

## VNext 研究工作台（2026-12-20）

- `index.html` + `ui.css` + `core.js` + `app.js`：新版六頁介面（市場總覽、盤勢 Replay、K 棒資料、回測與驗證、市場情報、資料品質）。
- `classic.html`：原本的工作台，原封不動保留，可從新版左下角「開啟舊版工作台」進入。
- `config.js`：沿用原本的公開設定（API 與 Supabase 登入），新版和舊版共用。
- 進入 Replay 頁不再自動建立 Replay；回測明細點一筆只帶入日期，不自動推進或 RESUME。
- 登入憑證改存 sessionStorage，關掉分頁後要重新登入；舊版 classic.html 仍用原本的 localStorage。
- 市場情報需在本機執行 `python bridge.py`（http://127.0.0.1:8765/）並自行安裝 Agent Reach；GitHub Pages 上只能匯入 JSON 快照。
- 測試：`node --test test_core.cjs test_app.cjs`、`python -m unittest -v test_bridge`。
- 設計與限制詳見 ARCHITECTURE.md、TEST_REPORT.md。

## 券商／期貨商入口（2026-12-20）

- 新增「券商入口」頁：六家期貨商官方網站連結（網址已和期交所「期貨商網站」名單核對一致），另開新分頁、不帶任何參數。
- 只在瀏覽器記住常用期貨商代號（localStorage `tmf-broker-provider`）；沒有券商登入、帳戶查詢或下單。
- `broker.js` 內的唯讀快照檢查函式尚未接上任何服務；規格見 BROKER_READONLY_SPEC.md。
- 測試：`node --test test_core.cjs test_app.cjs test_broker.cjs`。
