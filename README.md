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

## 自動部署與資安中心（2026-12-20）

- `.github/workflows/pages.yml`：每次推到 main 先跑全部測試與本機資安檢查，通過才用 `build_pages.py` 打包並部署 GitHub Pages。
- `build_pages.py` 只發布 index.html、ui.css、core.js、broker.js、security.js、app.js、classic.html，並用 Actions 變數重新產生 config.js。
- 生效前要在 repo Settings 設好：Pages 來源改成「GitHub Actions」；Actions 變數 `TMF_SUPABASE_URL`、`TMF_SUPABASE_PUBLIC_KEY`（公開 publishable key），`TMF_API_BASE` 可不設。
- 新增「資安中心」頁（security.js）與本機券商 JSON 快照匯入；兩者只在本機 `python bridge.py` 模式可用，公開網站上停用。仍然沒有券商連線或下單。
- 測試：`node --test test_core.cjs test_app.cjs test_broker.cjs test_security.cjs`、`python -m unittest -v test_bridge test_security test_pages`。

## V7.1（本地候選 release，尚未部署）
原 V7 四核心設計在 V7_ORIGINAL_ARCHITECTURE.md，變更與部署閘門在 V71_ARCHITECTURE.md。本節取代舊文中「使用舊 Replay/回測」的操作與發布白名單。舊版仍在 Git 歷史，不可將兩套引擎並存。只用紙上資金。
- 舊 Repo API /replay 和 /backtest 在新版前端停用；原市場 GET 與券商入口、資安/情報保留。
- Local：若不存在 config.js 則複製 config.example.js 為 config.js（不要覆寫原公開設定）；執行 python bridge.py，開 http://127.0.0.1:8765/quant.html。首次可建立合成資料；不是市場行情。
- 本機單一 SQLite 位置預設 ~/.tmf-v71/research.sqlite3。勿把資料庫、報告、秘密上傳 GitHub。
- 部署：本版 GitHub 讀取權限；尚無 hosted data/auth/backend 或 native/browser 驗收，CI 對正式 Pages cutover fail-closed。先按 V71_ARCHITECTURE.md 第 7 節完成授權、後端和安全驗收，再由原唯一 Pages workflow 自動發布。
- 測試：node --test test_core.cjs test_app.cjs test_broker.cjs test_security.cjs test_quant_ui.cjs；python -m unittest -v test_bridge test_security test_pages test_v71 test_browser_v71；python -m unittest discover -s quantlab_tests -v。
