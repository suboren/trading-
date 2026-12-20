# TMF Research Desk — trading- × Agent Reach × Agent Trade × Unslop
**VNext Broker Review｜2026-12-20（Asia/Taipei）｜架構設計、實作審查包、驗收規格**

**本文件與程式碼均為獨立草稿。禁止自動更新、commit、push、部署 GitHub Pages／Cloud Run 或修改現有資料庫。**
本案為微台指期貨（TMF）研究與紙上演練工作台，並非即時報價終端或券商下單系統。保留現有後端作為唯一的價格、策略、成交與風控權威。網路情報不直接進入交易決策。

> **本次增修：** 使用者指定券商入口＋唯讀帳戶 API 規劃，本版新增官網連結；不串接實際券商帳戶、不部署、不提供下單功能。第 12 節為本次增補規格。

## 1. 審查基準與可信範圍

| 專案 | 用途 | 審查依據 |
|---|---|---|
| [suboren/trading-](https://github.com/suboren/trading-) | 改造主體 | main 的前端實際檔案；公開 repo |
| [正式頁面](https://suboren.github.io/trading-/) | 原始介面 | 最新完整盤、Replay、K 棒、回測與驗證四個頁面 |
| [Agent Reach](https://github.com/Panniantong/Agent-Reach) | 只讀情報搜尋 | CLI 與 action envelope；本稿不安裝／不執行真實搜尋 |
| [Unslop](https://github.com/heydamir/unslop) | 前端資訊層級、密度、一致性 | 參考設計原則，不套用原專案 UI 或執行其工具 |
| [Agent Trade](https://suboren.github.io/agent-trade/) | 與先前 Agent Trade 升級方案共用 evidence schema | 共用 collector 和可攜式 JSON；不共享帳號、交易狀態或行情 |

原始 `index.html` blob SHA `1861bccbfd516a13d0c023402caec8df96edc7e9`（29,018 bytes）；`config.js` blob SHA `3ea31262e29b97112915520707b68e92adc0bfbe`；README.md 10 bytes。公開 repo 未提供 Cloud Run API 後端引擎、資料庫 migration、實際策略程式或完整自動測試。不得根據前端推測後端驗證、權限或獲利正確性；以下「現況問題」均限前端可證實的行為，「建議」不是已存在的功能。實作包未讀取登入憑證、未呼叫 production POST、未發起實際回測或建立真實 Replay。

## 2. 原始專案診斷

| 觀察（原始 index.html 約略行） | 影響 | VNext 修正 |
|---|---|---|
| 93–124：access token、Replay ID 存在 localStorage；登出只刪 token | 多人同瀏覽器殘留舊演練及回測；憑證存在不等於登入已驗證 | 新命名 sessionStorage、登出清空圖／表／狀態、停止播放、auth epoch 防晚到回應；顯示「待 API 驗證」 |
| 114–123：所有 API 請求帶 auth，無 timeout | 公開讀取不必要攜帶 token；等待未終止 | 公私 API 路由區分、GET 20s／POST 90s、自動 abort、不轉發 header；拒絕重導向 |
| 125–130、228–244：初次進頁標記已載入後才取得資料，並自動建立 Replay | 失敗難重試、瀏覽即有 server-side 副作用 | 每次進頁可重試日期，不自動建立；建立按鈕由用戶確認 |
| 170–210：日夜盤並發、日 K 同一 try/catch、輪詢二次請求 | 舊回應蓋新選擇；日 K 錯誤清掉分 K；延遲失去可見性 | 分開請求與狀態、序號丟棄舊回應、每五分鐘只在市場頁更新 |
| 240–261：部分操作未共用鎖、play 失敗後可能續送 | 重送 Replay 請求可能多推進或重置 | 同一進程單一 pending、停止播放、建立／推進／控制統一鎖；模糊成功需同步確認 |
| 283–291：事件／錯誤文字、305–315：K 棒、345–370：回測表格以 innerHTML 插入 API 字串 | 不可信欄位可能成為 HTML；onclick 字串包含資料 | 文字轉義、按鈕事件綁定、外部 URL 限 http(s)、JSON 限制；仍需 CSP 與安全測試 |
| 292–300：點回測交易列自動新增 Replay、推進、RESUME、推進1000 | 只想看細節卻觸發多個後端操作；難確認中間結果 | 回測列改為選取合約、日期與盤別，顯示「尚未建立」；不再自動 RESUME |
| 375–419：資料品質 API 失敗只改內容，不管理上一個綠燈/紅燈 | 未知狀態可能被誤當正常 | 綠／黃／紅／未知；失敗即未知提示；歷史與最新異常皆標實際資料時間 |
| 原始無情報搜尋、可攜證據、匯出、手機研究動線 | 事件研究需切換外部網站；比對來源困難 | 七頁研究導覽、可選來源、去重與 provenance、JSON/CSV 匯出、響應式與深淺模式 |

## 3. 本次產品設計

**目標：** 打開先看最新完整盤、資料時間與缺口；需要解釋事件時跳情報中心；要驗證策略再進 Replay 或回測。資訊保持密度、分工清楚、避免重複 KPI 或裝飾性卡片。台灣慣用紅漲綠跌，同時用文字／正負號，不能只靠顏色。

| 頁面 | 本版已實作 | 後續候選（未實作） |
|---|---|---|
| 市場總覽 | 日／夜切換、完整盤價格/前收/量/振幅、5 分 K、MA 由後端提供、20 日 K、換月提示、手動刷新、資料狀態、情報入口、TradingView 通用外連 | 同步加權指數／美期／美元／台積電資料、行情分類與跨日比較（需取得合法供應源） |
| 盤勢 Replay | 明確開始、下一根/+5、1/2/4×速度、觀察/紙上、停新倉、平倉停機、進度、持倉及成本、事件搜尋及類型篩選、重新同步、JSON 匯出 | 情境重播快照、共享 replay 導覽、逐筆與策略特徵側欄（需後端授權） |
| K 棒資料 | 日期按盤別篩選、OHLCV、驗證時間順序/重複/價格合法、缺口、時間篩選、CSV | 各時間週期、圖表跨十字線縮放、差異比對，不能自行補缺口 |
| 回測與驗證 | 調參、全部、驗證區、樣本/驗證提醒、13 項指標、權益與回撤圖、每日及逐筆結果、每日 CSV、回測列帶入 Replay | 策略版本比較、固定 holdout、walk-forward、歷史研究紀錄、參數快照、成本敏感度分析 |
| 市場情報中心 | 本機 Agent Reach 公開渠道、來源級狀態、發布/取得時間、URL 去重、快照標示、來源篩選、JSON 匯入及匯出 | 事件日曆、新聞向量搜尋、摘要與引用、時序對齊；均須人工逐條驗證 |
| 券商入口 | 六家期貨商官方網站、常用捷徑、未串接狀態、唯讀帳戶 UI 佔位 | 指定期貨商後查核唯讀權限、帳戶權益/保證金/持倉/行情；無下單 |
| 資料品質 | 行情完整度、夜盤檢查、缺口、引擎自檢、後端測試狀態、匯入排程；未知不等於正常 | SLO、run ID、版本、可追蹤錯誤、批次告警、跨來源對帳 |

### UI 規範（Unslop 原則的具體應用）
- 桌面：左側固定主導航；右側內容主欄＋次欄。市場 K 棒與 Replay 以最大的畫布為焦點；狀態只在必要的位置。
- 手機：橫向可滑動導航，單欄內容、按鈕可換行、表格在容器內捲動，最小 viewport 320 px 為接受測試目標；不要整張頁面橫向溢出。
- 數字：tabular nums，缺值 `—`，絕不以 0 替代 null；漲跌正負、費用以 TWD、價格以點為語義（欄位仍依 API 原始單位）。
- 暗色／亮色可切換；只保存主題偏好到 localStorage；沒有新手導覽遮擋研究主畫面。
- Loading / Error / Empty / Partial / Stale 為不同狀態，重要提示使用 aria-live；鍵盤 Tab focus 可見。
- 不使用虛構示範行情或新聞填滿畫面；離線就是無價格／明確標示快照。歷史資料不能冒充即時資料。
- TradingView 不預填未核實的商品代碼，明確提示使用者核對 TMF 合約與換月；不嵌入第三方追蹤程式。
- 行情與情報不同顏色區塊、不同服務，不顯示「AI 建議買賣」或預測分數。若將來加摘要，保留來源連結與不確定性。

## 4. 系統架構

```mermaid
flowchart LR
    U[使用者] --> UI[HTML / CSS / JS]
    UI --> C[core.js 契約與操作閘門]
    C -->|公開 GET / 授權過的 Replay 及 Backtest| API[既有 TMF Cloud Run API]
    API --> DB[(現有 K 棒、Replay、驗證結果)]
    UI -->|OTP / 既有帳戶| SB[Supabase Auth]
    UI -->|固定 HTTPS 連結| Broker[期貨商官方網站]
    UI -. 未來：唯讀服務，不啟用 .-> BrokerRead[帳戶唯讀 adapter]
    UI -->|同源 POST。無交易 token| B[127.0.0.1 bridge.py]
    B --> AR[Agent Reach CLI: search only]
    AR --> W[Web / GitHub / YouTube / Bilibili]
    B --> E[標準化證據與精確 provenance]
    E --> UI
    E -->|JSON 匯入匯出| AT[Agent Trade 研究端]
```

### 責任切割

- UI = 展示、篩選、操作狀態、確認、匯出。本稿拆為 `index.html` / `ui.css` / `core.js` / `app.js`，原始公開 config 契約維持 `window.TMF_CONFIG`。不自行計算 MA、策略訊號、成交、稅費或 PnL。
- Server = 時間、合約、歷史 Session index、策略版本、成交與虧損上限，為惟一權威。未讀到後端源碼，先無侵入式相容。
- Evidence = 獨立資料結構，與 Agent Trade 共用 `collect_intel.py` 及 schema v1.0.0。本稿不加入 Agent Trade 的本地 paper ledger，以免另造與 TMF 後端矛盾的第二套 ledger。
- Auth = 原有 Supabase OTP，重新導向須在現有專案 allowlist；預覽版 config 只留現有公開 API origin，不含任何 Supabase key；使用既有公開設定才能登入。
- Bridge = 本機 loopback 127.0.0.1:8765；僅允許列舉的四渠道 search；不提供 shell、login、setup、任意 URL、broker 或代理行情端點。Agent Reach 仍在本機帳戶環境執行；請使用獨立無敏感憑證的 OS 帳戶／環境並核對上游依賴。
- 靜態模式：GitHub Pages 無法直接執行 Python/CLI。可用 `collect_intel.py` 離線明確產生 JSON，再經人工審核匯入，不會在開頁時自動搜尋。

## 5. 原 API 契約與相容性

原始 API_BASE: `https://tmf-api-awf53zwipa-de.a.run.app`。保留路徑及原始參數名稱；此表根據前端呼叫，不是 OpenAPI 驗證結果。公開 GET 不送 token；若後端實際要求授權，須在 staging 安全審查後對相應路由調整。先做 read-only response contract capture，不改服務。

| 方法與路徑 | 輸入 | 回傳前端必要欄位（部分） |
|---|---|---|
| GET /latest | session=day/night | contract, trade_date, summary, bars, data_gaps, data_as_of, source_label, rollover |
| GET /daily | days=20 | daily, data_as_of, source_label；日 K 交易日與換月 |
| GET /dates | 無 | array of trade_date, contract, session |
| GET /bars | contract, trade_date, session | bars, expected_n, data_gaps, data_as_of |
| GET /health/data-quality | 無 | status, sessions, gaps, tests, engine_selfcheck, ingest, raw_bars, normalized_bars |
| POST /replay | contract, trade_date, session, auto_stop | Replay state，含 id/cursor/total_bars/session、mode、events、trades、bars、position、fees_taxes |
| GET /replay/:id | id | 擁有人授權的目前 Replay 狀態 |
| POST /replay/:id/advance | n | 最新 Replay；n ≤ total_bars-cursor |
| POST /replay/:id/control | action: RESUME / STOP_NEW / FLATTEN_HALT | 最新 Replay |
| POST /backtest | date_from, date_to, split: tune/validate/all, auto_stop | summary, daily, trades, dates_run, preset_name, sample_warning, validate_warning, validate_views |
| POST Supabase /auth/v1/otp | email, create_user=false, redirect_to | 原有 OTP 流程 |

### Data contracts 與後端驗收
- Intraday row: `bar_end_utc` 可辨識時區、open/high/low/close/volume；時間排序唯一、OHLC 合法、量非負。若無法確認／格式與原假設不合，全組不顯示。日 K 用 `trade_date` 檢查。數字字串可轉有限數，null/空值不得偽裝成行情。
- `Replay.cursor` 整數且 0 ≤ cursor ≤ total_bars；目前假設返回 bars 數恰等於游標，夜盤須 night_observe_only=true 且禁止 mode=paper。這是**防止未來 K 棒洩漏的保守前端契約**；真實後端如果採不同表示法，需以 staging response 確認後調整，不能在不明 schema 下放寬。
- 市場/每日 K/歷史資料/品質分別持有序號，先後完成依最新選擇，禁止前一盤覆蓋新選擇。
- 只有後端提供的 `trade_date` 作交易日，日期選項不自行根據本地半夜切換。夜盤跨午夜仍同一交易日；採 Asia/Taipei 展示，UTC 原時間可匯出。
- 原前端品質規則顯示日盤 60／結算 57／夜盤 168 根，夜盤不應有 15:00 棒；保留作後端回報檢查的描述，而非新增硬編交易日計算。休市/結算/颱風/特殊安排必須由正式交易日曆驗證。
- 資料缺口不得 forward-fill，保留原始 gap 列表；空資料顯示 —；若日盤價格取得而日 K 失敗，不影響前者。
- 後端應新增可審查 `schema_version`, `request_id`, `engine_version`, `strategy_version`, `data_version`, `calendar_version`, `fee_version`, `generated_at`。這些為後續 API 提案，不是現有欄位。

## 6. Replay 操作保護

```text
未登入 → 已載入憑證（未驗證） → 成功授權 API
未建立 → 使用者確認建立 → OBSERVE
OBSERVE ─日盤且 cursor≥1、非 halted→ RESUME → PAPER
PAPER → STOP_NEW → OBSERVE（既有持倉如何處理以後端為準）
日盤 → FLATTEN_HALT（明確確認） → HALTED
夜盤 → 只觀看（推進歷史 K 棒，不可 RESUME、STOP_NEW、FLATTEN_HALT）
任何 POST 失敗／逾時 → UNKNOWN → GET 已知 ID 重新同步 + 使用者確認後才解鎖
```

- 播放使用串行 await + setTimeout，不並行發送 advance。轉頁停止播放；忙碌時禁用其他 Replay 操作。到尾端停止。
- Request 送出前在同頁 sessionStorage 留下 uncertain marker（已知 ID 或 unknown），只有成功且驗證過回應才清除。頁面重整也保持鎖。登出是本機資料清理，不是取消後端工作；登出前提示仍可能在處理。
- 建立逾時可能無 ID，不能冒認上一個 Replay 已成功；禁止直接重試。使用者先透過後端管理方式確認再離開未知演練。已知 ID GET 也不能保證先前 POST 已完成；明示人工確認。
- 資料品質紅／未知，RESUME 與回測前明確提醒；不是以全域未知狀態推測個別 Session。真正風控由後端決定，若後端不回報直接停用判斷。
- 伺服器後續 P0：對 POST 加 idempotency key、期望游標、revision、授權綁定、交易鎖、查詢操作狀態 API；驗證相同 request_id 不重複建立／成交；多分頁須互斥。現有前端單頁鎖不保證跨分頁或伺服器請求冪等。
- 回測交易明細的按鈕只選定日期與合約，不建立、推進或恢復。比較/重跑應明確記錄策略預設、auto_stop、實際資料版本。

## 7. Agent Reach 與 Agent Trade 的真正整合

### 7.1 CLI 調用（需本機安裝，未安裝、未執行）
請先核對上游 [官方 repo](https://github.com/Panniantong/Agent-Reach) 的版本、安裝與渠道設置說明。可選定經審核版本安裝，避免直接在帶交易金鑰的環境執行未知依賴。如下為官方 CLI 流程示例：
```bash
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip
agent-reach setup
agent-reach version
agent-reach web search "台指期 台積電" --limit 5 --timeout 25
```
本案只會使用最後一類「search」固定參數，不會透過 UI 執行 setup、登入或修改外部網站。不同來源可能需要另行配置，PATH 裡存在 CLI 不代表渠道都可用；每次搜尋結果分別呈現。

### 7.2 原始 action 結果與正規化（重要）
Agent Reach 搜尋屬於 action，使用 `items` 而不是管理命令的 `result`：
```json
{"schema_version":"1","ok":true,"channel":"web","action":"search","backend":"example","items":[{"title":"示例（非市場資料）","url":"https://example.org/a","author":null,"published_at":null,"text":"示例"}],"meta":{},"error":null}
```
此為測試結構，非實際搜尋、非即時情報。原先整合版 bridge 讀取 `result`，可能把成功回應顯示為空。本版統一從 `items` 擷取，校驗 action/channel，建立標準型別；無有效 title/HTTP(S) URL 且原始有結果時回報 unusable_results。

```json
{
  "schema_version":"1.0.0",
  "state":"partial",
  "generated_at":"<UTC ISO8601>",
  "queries":["<keyword>"],
  "sources":[{"query":"<keyword>","channel":"web","status":"ok","checked_at":"<UTC>","result_count":1,"cached":false}],
  "items":[{"id":"<url-hash>","title":"<title>","url":"https://example.org","author":null,"published_at":null,"retrieved_at":"<UTC>","snippet":null,"source_type":"unverified_web_evidence","verification":"unverified","evidence":[{"query":"<keyword>","channel":"web","retrieved_at":"<UTC>","stale":false}]}]
}
```

- URL 正規化移除常見追蹤參數；相同 URL 去重但保留所有實際 query/channel evidence pair；不交叉誤配來源。
- `published_at` 缺失顯示未回報；只保留真實日期，不將搜尋時刻當發布時間。
- 狀態 complete=所有要求渠道成功回應（允許 0 筆）、partial=部分成功、failed=全失敗。有限快取按相同 query＋渠道集合、最多 8 組、僅 RAM；部分失敗有舊資料時保留 stale=true，仍顯示為非本次取得。重啟清空快取。離線快照匯入一律標記非即時。
- UI 以 textContent 顯示標題與內容；外連僅 HTTP(S) 無 username/password，使用 noreferrer/noopener；不渲染新聞 HTML、不執行網頁內指令或將結果作工具命令。
- 共用 Agent Trade collector 輸出，兩端可人工交換 JSON（schema 1.0.0），不共享登入 token 或 Replay ID。Agent Trade 的股票資料、獨立 paper ledger 不用於 TMF 模擬結算。
- 之後若加入 LLM briefs：輸入只有已正規化證據、有限內容、無工具權限；強制每個結論有來源、區別事實/推論、反證、」來源時間 <= 所研究時點「。內容不送入交易 API，避免 prompt injection 和 look-ahead bias。
- 研究事件分類建議：台股權值／半導體產業／美國總經／衍生品公告／重大公司訊息；未驗證來源只是查證起點。不要用社群熱度直接下單。未來補入 TAIFEX、TWSE、MOPS 官方提供的合規資料後，才可標為一手來源。

### 7.3 本機服務契約
`GET /api/intel/health` → service, installed, message；`POST /api/intel/search` → {query,channels}，返回以上 schema。只允許 POST 來自精確本機 Host/Origin、JSON ≤4096 bytes、1–150 字，拒絕 leading dash/控制字元；固定命令、shell=False；並行最多 2 個 CLI，本機全域單次搜尋鎖；每渠道 5 筆、25s timeout 加 6s watchdog、2MB CLI 輸出限制。HTTP 無 CORS，服務禁止外網掛載。CLI 執行可能產生衍生程序；上線前需程序組終止、CPU/記憶體限制與隔離帳號。現有 bridge 屬單人本機實驗，不是公開服務。

## 8. 版本路線圖（不是已完成項）

| 優先 | 階段 | 需求／驗收關卡 |
|---|---|---|
| P0 | VNext Review（本包） | 原 API 相容、UI 七頁、公開-私有路由、late response、未知 Replay、JSON evidence、離線標示、匯出 |
| P0 | VNext.1 Staging | 取得後端 repo/OpenAPI；使用測試資料帳號與允許來源；跑 read-only contract、OTP、CORS、權限隔離、回測 baseline；修正不相容欄位 |
| P0 | VNext.2 Engine Safety | request idempotency + revision + GET operation status；跨分頁鎖；審計事件不可變；快照重現；正式交易日曆與資料缺口處理 |
| P1 | VNext.3 Research Journal | 後端新增持久化 run id、策略/資料/費率版本、回測紀錄表格、細節 drawer、收藏與比較、匯出完整研究 bundle |
| P1 | VNext.4 Market Context | 官方行情/事件接入、期現/跨市場資料、As-of join、日曆、事件窗口回放；各來源獨立 TTL/授權 |
| P1 | VNext.5 Robust Validation | 固定時間切分資料集、walk-forward、成本/滑價敏感度、依事件切片、統計不確定性、驗證次數與結果鎖 |
| P2 | VNext.6 Agent Research | 來源引用式摘要、矛盾證據、使用者自訂研究 checklist、告警可關閉。仍無自動下單、無實際券商 API 整合 |

### 回測驗收和量化評估
- 目前 UI 依原本標籤「日盤方向 v1 / 70:30」；不代表驗證過實際分割。後端須以交易日期的固定 cutoff，禁止同一天資料跨 train/validate，並保留未觸碰 holdout。
- 包含手續費/期交稅/滑價（若引擎有）與結算換月規則；不把未實現估計當實現損益。重播已知答案（原前端 12/15 自檢）由原後端驗證，非本稿重算。
- 持久歷史建議欄位 run_id, owner_id, date range, split/cutoff, auto_stop, strategy/data/calendar/fee versions, started/completed, state, result checksum, daily/trades references；查詢 API 需分頁、日期/策略 filter 和 ownership。
- 顯示的最大回撤、成本占比、profit factor、勝率、expectancy 均由原 API；驗證收益不可視為未來績效。若無交易或分母為零，缺值不畫成確定值。
- 後續比較視圖只比較**相同資料/區間/費率**；若不同則有旗標，不混合並排行績效。必要時顯示交易數、有效樣本與不確定性。
- 情報用於人工事件研究，不能把後來發布的資訊反推到過去的策略決策。

## 9. 測試計畫與發現

| 類別 | 驗收條件 | 本稿狀態 |
|---|---|---|
| JS pure | OHLC、重複/倒序、時區、日 K、Replay cursor、夜盤、busy/uncertain、CSV injection、URL 安全 | 自動測試 |
| 模擬 DOM | 離線啟動無虛構、重複 ID、登出清理、token 路由、逾時鎖、晚到回應、日夜盤競態 | 自動測試；非真實瀏覽器 |
| Python | mocked CLI 真實 action envelope、錯誤管理 envelope、URL 去重、cache stale、query 隔離 | 自動測試 |
| HTTP | loopback Host/Origin、allowlist、無 CLI、錯誤輸入、部分來源快照 | 自動測試，使用本機暫時測試埠 |
| Desktop/iPhone visual | 320/375/390/768/1440 px、無 overflow、表格 sticky、鍵盤、暗亮、圖表 hover / touch | 待實機；執行環境 Chromium 啟動器找不到實際 binary |
| API staging | 真實日夜盤、dates、OHLC amount、mode/halted/cursor schema、日 K 排序、權限、CORS；Replay server idempotency | 未執行，需 backend owner |
| Login E2E | OTP、callback allowlist、token expiry、401、兩用戶權限隔離、取消後端操作是否獨立 | 未執行；本包不含認證設定 |
| Agent Reach live | 本機 CLI 版本、web/github/youtube/bilibili 可用、渠道錯誤/配額、子程序終止 | 未安裝／未執行；mock only |
| 效能 | 20 日 K、168 根夜盤與多日回測大型結果；1000 筆明細限高、資料時間/JS FPS、可及性 | 待量測 |

詳細本次執行結果見 code ZIP `TEST_REPORT.md`。不得將 unit/mock pass 當作後端策略正確、券商連線、真實來源可用或瀏覽器畫面完全驗證。

## 10. 檔案、啟動與人工審核

```text
TMF_VNext_Review/
  index.html           研究介面
  ui.css               原創響應式樣式
  app.js               UI 控制、行情、Replay、回測、情報
  core.js              純驗證與狀態閘門
  broker.js            官方期貨商目錄與未來唯讀契約 guard
  BROKER_READONLY_SPEC.md 券商端規格
  config.js            現有公開行情 URL；OTP 設定留空
  config.example.js    同上範例，不含私鑰
  bridge.py            本機靜態服務與情報 API
  collect_intel.py     與 Agent Trade 共用 evidence collector
  test_core.cjs        JS 純函式測試
  test_app.cjs         VM 模擬 DOM 與 fetch
  test_bridge.py       Python collector / HTTP mock
  README.md            本機使用
  ARCHITECTURE.md      本文件
  TEST_REPORT.md       已執行／未執行項
```

本機解壓縮，Python 3.10+，在目錄執行 `python bridge.py`，瀏覽 `http://127.0.0.1:8765/`（不等於部署）；若未設 OTP 或 CLI，公開行情依原 API/CORS 可用性、其他功能明確提示缺設定。預覽版 HTML 檔可單獨開啟，但 file:// 不支援 OTP/live bridge，跨源行情可能被瀏覽器限制；可讀取獨立情報 JSON。

測試：`node --test test_core.cjs test_app.cjs`；`python -m unittest -v test_bridge`。Python stdlib 為 bridge 唯一執行依賴（實際情報另需 CLI），沒有 npm 安裝必要。

**暫不合併／不部署。** 未來若使用者同意，先建立獨立 branch、保留 original commit 與完整備份，在 staging 用既有公開 config / OTP allowlist，執行 baseline 與新測試；比較資料與 UI；使用者審閱 diff、測試證明與 rollback 方案後另行批准合併。不能把 loopback bridge 放在 Pages 當可運行後端，也不能將服務角色密鑰、帳號 token 或本機情報快取 commit。若只需 Pages，部署靜態觀察模式配合人工快照；若需要多用戶情報，另設身份驗證、ACL、限額、隔離與稽核後端，另案評估。

## 11. 本次自主取捨與剩餘風險

本稿以先前 TMF Workbench UI 為基礎，保留前端畫布與原 API、加入上一輪 Agent Trade 正規化 collector。沒有改後端策略、沒有直接整合 Agent Reach 的全部平台或第三方登入，預設只允許公開來源。未把 Unslop 設計原則誤當交易訊號。新增官方期貨商網站入口，帳戶 API 僅規劃，沒有實際券商連線或訂單功能。驗證區限制、冪等、權限、資料日曆仍需後端配合。
一切行情與引擎結果仍取決於既有服務、CORS、資料品質以及相容欄位；此版僅以原前端契約＋mock 測試驗證，不是 production ready。因原始後端缺失，嚴格合約檢查可能拒絕實際不同型別；應先做 staging contract 比對，不能為了畫面好看而放寬到偽造。未進行真正 Chrome/iPhone 測試，實際 UI 細節仍需使用者預覽。


## 12. 券商入口與未來唯讀帳戶 API（新增）

# TMF Research Desk — 券商入口與唯讀帳戶 API 規格
2026-12-20 ｜ VNext Broker Review ｜ **不部署、不下單**

## 1. 已確認需求與本版邊界
使用者選擇「券商入口＋規劃唯讀帳戶 API」，**不是立即串接帳戶**。在原先 TMF VNext 七頁工作台的券商入口，只提供選擇常用期貨商、查看官方網站、顯示 API 未連線、未取得帳戶資料、實單功能未提供。以台灣期貨商為主（TMF 屬期貨產品，不代表任意證券交易帳戶可交易）。不排序推薦、不宣稱任何費率、即時行情或資格。

- 入口：主導覽「券商入口」＋市場總覽「券商／期貨商入口」。六家連結以期交所結算會員名單為准，按 F 代號排列。
- 常用期貨商：只在 localStorage 留代號 `tmf-broker-provider`；空值清除偏好。未選與已選均不是登入或 API 連線。
- 官方網址固定 allowlist、HTTPS、另開分頁、rel="noopener noreferrer"，無自動附帶商品、方向、口數、價格、token 或帳戶資料。官方網站本身可能提供交易服務；本工作台不執行、不引導下單。
- UI 的帳戶權益、可用保證金、持倉與未實現損益以 — 顯示；不得顯示假的 0、已連線或最新行情。
- 不收帳密、API key、憑證、憑證 PIN、身分證字號或帳戶號碼；不載入任何券商 SDK；沒有連線／下單／改單／刪單功能。
- 既有 Paper Replay 及回測為模擬；與真實券商圖表、金額、帳戶及其登入完全分離。任何「平倉」「停機」指原後端模擬演練，非實際券商。

## 2. 官方連結（查核當日）
[期交所結算會員清單](https://www.taifex.com.tw/cht/13/memberLink)、[期貨商清單](https://www.taifex.com.tw/cht/13/futBusinessLink)。

| 代號 | 期貨商 | 網址 |
|---|---|---|
| F001 | 國泰期貨 | https://www.cathayfut.com.tw/ |
| F002 | 永豐期貨 | https://www.spf.com.tw/ |
| F004 | 凱基期貨 | https://www.kgif.com.tw/zh-tw/ |
| F020 | 群益期貨 | https://www.capitalfutures.com.tw/ |
| F021 | 元大期貨 | https://www.yuantafutures.com.tw/ |
| F026 | 富邦期貨 | https://www.fubon.com/futures/home/index.htm |

此名單不是全部合法業者，也不是投資推薦。若要增加其他券商／期貨商，先從期交所官方清單確認再人工新增目錄，不能讓使用者任意輸入連線網址。

## 3. 未來唯讀帳戶服務架構（提案，不是現有端點）

```mermaid
flowchart LR
 UI[TMF Research Desk 券商頁] -->|目前：官方網址另開| Web[期貨商網站]
 UI -. 未來：同源且使用者已授權 .-> Read[Broker Read-only service]
 Read -. 固定唯讀操作 .-> Provider[個別期貨商 API]
 Read -. 匿名化正規化 .-> View[權益 / 可用保證金 / 持倉 / 資料時間]
 Replay[Paper Replay / 回測] --> TMF[原 TMF API]
 Reach[Agent Reach] --> Intel[獨立公開情報]
```

**不可將券商服務設為 Agent Reach 命令、工具或原 Replay 的執行後端。** 本版沒有 Broker Read-only service 路由。只提供 `broker.js` 的資料契約檢查函式，其未被 UI 呼叫，亦不讀帳戶。未來需加後端獨立 process／網路／身份邊界，預設拒絕。

## 4. 唯讀契約與分階段實作
以下名稱為自家後端規格草案，**不是各家券商的實際 API**；不要直接對生產服務呼叫。

| 階段／本地路由提案 | 需求 | 必須確認 |
|---|---|---|
| GET /api/broker/status | provider、auth state、last_sync、capabilities | 只回匿名化狀態，不回帳號或憑證 |
| GET /api/broker/account | 帳戶權益／可用保證金／幣別／as_of | 台灣期貨權益與保證金定義需依券商，不用銀行餘額代替 |
| GET /api/broker/positions | 合約、方向、口數、平均成本、未實現損益 | 合約月別、資料時間、幣別與實際回報 |
| GET /api/broker/quotes | 指定 TMF 合約行情與資料時間 | 個別券商授權、合約映射及即時／延遲權限 |
| disconnect | 使用者明確取消授權／刪除本機快照 | 認證服務依券商官方流程；不得影響後端實際部位 |

唯讀帳戶範例（測試 fixture，**非真實數據**）：
```json
{
  "schema": "tmf-broker-readonly-v1",
  "provider": "F002",
  "as_of": "2026-12-20T08:00:00Z",
  "currency": "TWD",
  "equity": null,
  "available_margin": null,
  "positions": [
    {
      "contract": "TMF202612",
      "side": "LONG",
      "quantity": 1,
      "average_price": null,
      "unrealized_pnl": null
    }
  ]
}
```
`broker.js` 中 `validateReadOnlySnapshot(raw, provider, nowMs)` 嚴格匹配上述欄位，拒絕未知欄位或帳號/秘密欄位、驗證 timestamp、有限數、TWD、正口數、重複合約方向、provider 匹配、上限 100 筆，回傳 immutable sanitized data。null 保持缺失，positions=[] 只有實際成功查詢為空才可視為沒有持倉。未來 stale 門檻預設 5 分鐘（依券商及交易時段重設），不等於刷新頻率；超過即標記，不推估損益。此函式只作離線設計測試，不對接任何真實服務。若 API 表示方式不同，先驗證官方文件再修改契約。

## 5. 真實串接前的券商能力調查

先由使用者指定期貨商、期貨帳戶類型及要查閱的項目；不索取帳密或私鑰。查核最新版官方文件、服務申請、SDK 授權、OS、部署限制、專線、只讀 scope、配額、期貨資料欄位與資料授權。券商是否可提供獨立唯讀權限不可預設。
- [元大期貨官方 API 資料](https://www.yuantafutures.com.tw/ytf/easywin/api/download.html)：有行情及交易類元件，需依官方開通程序；不因存在交易 API 即認定能安全唯讀或持倉可查。
- [Shioaji 官方文件](https://sinotrade.github.io/zh/)：個別帳戶類別、API 函式和權限需核對；不能把其股票交割帳戶餘額當作期貨保證金。
- 其餘四家、本版所列其他業者均不聲稱帳戶 API 已驗證、已串接或支持所有查詢。使用者未選定，不建立任何具體交易 SDK adapter。

## 6. 安全閘門與資料隔離（伺服器未實作）
1. 是否支援真正唯讀授權是啟用必要條件；如果期貨商 API 金鑰包含下單權限且無法可信限制，預設不允許接入，另提審核方案。不能只靠 disabled 按鈕或前端隱藏。
2. 只准固定 provider / endpoint / operation allowlist；禁止任意 query path、URL、proxy、動態方法名、通用請求轉發；不建立任一實單 route 或 order model。即便未來有訂單查詢需求，另行評估，不引入下單操作。
3. 憑證存放後端密鑰管理、最小權限、加密、短期與撤銷，不進前端 config/sessionStorage/localStorage、GitHub、log 或情報服務；同源、CSRF、所有權與 session epoch，跨帳號隔離。不得使用 TMF Supabase token 當券商 token。
4. 固定資料類型、as_of、來源、幣別、合約月、狀態；失敗即顯示未連線／逾時／陳舊，不把舊資料冒充現在；登出清除私有 DOM、取消讀取、拒絕 late response；存儲預設關閉，快照最小化。
5. 明確測試帳號和 vendor sandbox；若無 sandbox，禁止將尚未審核的實單權限 API 當測試環境；驗證 GET 不會產生委託、成交、部位變動。
6. UI 不自動連線、刷新、登入或索取帳密。未來才可提供使用者明確授權流程、手動刷新及安全限額；即使同步成功，Agent 再也不能使用該資料發出真實訂單。

## 7. 驗收與版本路線
- 本版：六連結在入口頁可見，未選中時不顯示常用捷徑；選中僅 localStorage provider ID，不增加網路請求；無任何 POST 或 GET /api/broker/* 路由；官方外連不帶 referrer 或參數；預設 —。前端同原本 6 頁＋新增券商頁。 
- 待實機：各螢幕尺寸、鍵盤、外連、真實瀏覽器行為；既有回測與市場總覽實際 API 測試仍待 staging。假 DOM 測試不能當真實瀏覽器驗收。
- 下一版：指定期貨商後做 official API capability review → 唯讀權限證明 → sandbox/fixtures → separate adapter → 登出、跨帳號、逾時、限流、錯誤/過期測試 → 人工審核。只允許唯讀，不下單。
- 本版已存在測試 fixture，並非實際券商回應。詳 TEST_REPORT.md。
