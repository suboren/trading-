# TMF Research Desk — VNext Security Edition
2026-12-20 ｜ ARTEX × Claude-BugHunter × Agent Reach × Broker Review
**獨立審查與開發版。不得自動部署、不更新 GitHub、不接券商帳戶、不下單。**

## 1. 改造基準、兩專案交叉學習
基準為公開 [trading-](https://suboren.github.io/trading-/) 與上輪 TMF VNext Broker Review；保留原七頁功能並新增第八頁「資安中心」。公開原始 GitHub [suboren/trading-](https://github.com/suboren/trading-) 的 frontend blob 及契約見原架構；沒有正式後端原始碼或測試帳號，不聲稱實際引擎漏洞已修復或生產已安全。

| 上游專案 | 參考的設計精神 | 轉化為 TMF 本機功能 | 明確排除 |
|---|---|---|---|
| [ARTEX](https://github.com/BaaRai/ARTEX) | 任務規劃、雙圖資產與探索、證據關聯、人工授權、運行邊界 | 固定任務清單 S01–S10、run_id、資產 manifest SHA-256、每項 finding 綁定文件行號、歷史及人工審閱 | 自主滲透、流量攔截、瀏覽器憑證記錄、外部掃描與任意命令 |
| [Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) | 分類知識、驗證門檻、報告一致性、證據隱私、可重現 | 10 項防禦性規則、狀態分類、秘密候選不輸出原文、修復建議、測試 fixture、驗收關卡 | 攻擊腳本、利用漏洞、外部紅隊行動、未授權資產測試 |

上游 README 說明 ARTEX 使用 planner/worker 和資產／探索圖；Claude-BugHunter 為 87 skills、17 commands、681 公開報告模式的技能集，不等於已安裝或在此版使用全部能力。上游原始碼未引入；所有新檢查及 UI 為獨立實作，不直接複製 AGPL-3.0 或 MIT／CC-BY 內容。未安裝兩套上游 CLI/Agent/SDK。若未來引用原始碼／內容，須逐檔核對授權與依賴。

### 兩者互相補足
- ARTEX 的任務與證據關聯，用於安排可追溯的 review run，不等待 LLM 自行選擇任意工具。
- Claude-BugHunter 的知識分類和人工驗證精神，用來限定任務結果的合格標準；靜態命中不自動判定漏洞，人工複核確定風險。
- 合併成 **固定規則 → 來源證據 → 審閱／修復 → 新版本重跑 → 差異比對**。本版不是完整雙圖資料庫；用固定 source manifest 與 finding evidence 形成可審核的輕量關聯。歷史保留當次頁面的最近五筆，可手動匯出留存；無伺服器持久化、不可否認稽核或電子簽章。
- Agent Reach 的「未查證情報」，不得成為執行指令、交易訊號或資安任務。未來若引入 AI，只能讀最小化的報告資料，不能呼叫外部掃描與券商路由。

## 2. 八個頁面與實作範圍
| 模組 | 本次變化 |
|---|---|
| 市場總覽、Replay、K 棒、回測驗證 | 原七頁版功能保留；增加 API 契約閘門，避免任意路徑及不明參數 |
| Agent Reach 市場情報 | 原有公開搜尋、本機同源服務、證據去重／來源／JSON 匯入，保持獨立；未實際搜尋 |
| 券商／期貨商入口 | 原六家官方連結、常用項目偏好及唯讀契約草案保留，不實際認證或下單 |
| 資料品質 | 原資料品質與引擎自檢保留；不與資安狀態混淆 |
| **資安中心** | 新增：本機固定來源檢查、四狀態計數、報告匯入匯出、證據檔名和行號、SHA-256、當次最近五筆歷史、狀態篩選、清除歷史 |

UI：左側統一導航、市場頁快捷入口、主欄結果＋右側歷史及範圍、小螢幕單欄／表格橫向捲動。四狀態文字與色彩：pass=通過狹義檢查、fail=候選異常／不符合固定規則、review=需人工審閱、not_tested=未測試。未執行全部顯示 —，不顯示任何假漏洞數據。報告匯入為來源未驗證，不能用通過認證對外聲稱。

## 3. 安全隔離架構
```mermaid
flowchart LR
 UI[TMF 八頁研究工作台] -->|允許路由及參數 / 僅原研究端點| TMF[原 TMF API]
 UI -->|同源、固定 JSON 空物件、人工按鈕| Local[Local bridge]
 Local --> Audit[Offline security_audit.py]
 Audit --> Fixed[11 個指定原始檔]
 Audit --> Report[Run ID / Manifest / Findings / Evidence]
 Report --> UI
 Local -->|原有獨立情報路由| Reach[Agent Reach]
 UI -->|固定官方連結、無附加資料| Broker[期貨商官網]
```

三條服務邊界：
1. TMF API：既有歷史行情、回測、模擬 Replay，未改引擎；公開 GET 不附 token，私有研究端點才使用現有使用者 token。
2. Agent Reach：現有本機公開搜尋，不接私有 TMF 或券商 token；不授予資安工具執行權。
3. Security：純本機、固定來源、無網路／無 subprocess／無登入；只讀固定檔案。不接收 target、path、URL、command、憑證。bridge 的 HTTP 服務只在 loopback，精確 Host/Origin gate、JSON MIME、≤32 bytes、只允許 {}，每次單一審查鎖。UI 不自動掃描，手動按鈕才啟動。

## 4. 本機審查規則與驗收
| ID | 檢查 | 證據／規則 | 本次實際結果 |
|---|---|---|---|
| S01 | 固定來源完整性 | 11 個固定檔案，最多 300 KB/個、拒絕符號連結、UTF-8、SHA-256 | PASS |
| S02 | 秘密候選 | 有限格式 regex 檢查常見 token／private key 等，輸出只給 file:line，不含實值 | PASS（非完整 scanner） |
| S03 | HTML 腳本與外連 | HTMLParser，靜態 script src 名單、target=_blank 的 noopener noreferrer | PASS |
| S04 | bridge 路由 | Python AST 固定字串比對，僅情報 health/search 和本機 audit | PASS（非動態執行證明） |
| S05 | API 路由閘門 | 找到 allowlist 呼叫的行號；前後端權限另驗 | REVIEW |
| S06 | HTML 渲染 | innerHTML sink 行號，人工檢查轉義／資料流 | REVIEW |
| S07 | 認證會話 | sessionStorage token 使用位置，XSS 等風險仍需處理 | REVIEW |
| S08 | 本機安全標頭 | 靜態宣告位置，HTTP mock 另驗；正式環境未測 | REVIEW |
| S09 | 正式 API/券商 | 本版沒有生產測試 | NOT_TESTED |
| S10 | 上游與供應鏈隔離 | 沒有即時漏洞資料庫、真實 CLI、Agent 沙箱測試 | NOT_TESTED |

結果 **4 pass / 0 fail / 4 review / 2 not_tested**，並非資安 100 分或漏洞零風險。S02 的候選偵測有限；不同 format、分段、編碼或私密檔可能未偵測。S04 不是完整的控制流分析。任意匯入 JSON 不具證明來源，UI 重算 counts 和校驗格式、忽略未宣告欄位、只用 escaped 文字顯示、限制 200 KB、固定檔名和行號；manifest hash 只識別版本，沒有簽章或驗證匯入報告與當前檔案是否一致。

## 5. 交易平台真正的硬化改動
### 5.1 既有 TMF 路由 allowlist
`core.js: allowedApi(path,body)` 在任何 TMF fetch 前檢查；明文列舉，未知路由及額外／重複參數拒絕。禁止任意 path/query/proxy、帶 #、斜線混淆、空白等。原受保護 API 的 bearer header 僅用於既有私有端點；資安請求只送 {}，不附 TMF token。
| GET | POST (僅原有模擬／研究) |
|---|---|
| /latest?session=day/night | /replay（trade_date, contract, session, auto_stop） |
| /daily?days=20 | /replay/:id/advance（1–1000 n，UI 仍限剩餘 bars） |
| /dates | /replay/:id/control（RESUME、STOP_NEW、FLATTEN_HALT 皆原模擬） |
| /bars?contract=...&trade_date=...&session=... | /backtest（date_from/date_to、tune/all/validate、auto_stop） |
| /health/data-quality | — |
| /replay/:id | — |

ID 暫以 1–128 英數、_、-；contract 暫用 1–48 英數、_、點、-。依原前端推定，須 staging 驗實際後端格式；不相容時先正式核對再縮小調整，不為了兼容改成任意 URL。日期檢查為格式/可解析性，不是交易日曆或後端權限。UI 端白名單不是安全邊界的替代品，惡意客戶端可以不經 UI；後端應再驗 schema、owner、server-side idempotency、revision、CORS、ACL、限流。

### 5.2 本機 HTTP response
`bridge.py` 共同標頭：Content-Security-Policy、X-Frame-Options DENY、Referrer-Policy no-referrer、Permissions-Policy（禁 camera/microphone/geolocation）、nosniff、no-store。
CSP 禁外部 script、object、frame ancestors、base；connect-src self + 現有 TMF HTTPS origin + config.js 中可辨識的字串 literal API_BASE／SUPABASE_URL。拒絕含 path、帳密、query、fragment、非 HTTPS 等。只配置本機 bridge，**不是 GitHub Pages／Cloud Run 正式 header**。保留 style-src unsafe-inline 以支援過去介面使用 inline style；下一版改為 CSS class，移除 inline。Standalone HTML preview 為方便審閱不具相同 HTTP headers，不能視作安全服務。

### 5.3 問題維護
- S06 innerHTML sink 仍存在；既有模板有 esc，須逐一人工／測試確認 untrusted input，後續改 textContent 或可信模板；CSP 不是取代正確輸出編碼。
- S07 本地 sessionStorage 不是 HttpOnly，不可宣稱對 XSS 安全；原有 401／epoch／清理 保留，下一版採受信任同源 BFF 或 HttpOnly auth（後端 owner 配合）。
- 券商目錄只外連，不加入下單功能。即使未來申請券商 API，須真正獨立唯讀授權／ACL；若不支援唯讀權限不得串接。Paper Replay 控制不是實際券商訂單。
- 依賴與整個務器安全尚未驗證；不將第三方 Agent CLI 當成完全可信。
- 本機 bridge 為 dev server，沒有多使用者持久化/auth/反濫用/完整安全稽核，不可公開掛載。其 Host/Origin 檢查不等於本機其他程式可信。
- Audit 只包含本包 11 個 source；不掃描他人／外網、完整工作區、環境變數、主目錄或帳戶資料；不執行上游命令。CLI 每次產生新報告，人工選 output 路徑。
- 未自動阻止本包既有模擬研究功能；資安狀態不是策略信號。未來 CI 有候選 fail 時阻擋合併，人工確認修復再重跑。

## 6. 報告契約
`POST /api/security/audit`: Body {}, Content-Type application/json, same-origin loopback, 成功 200，忙 429，錯誤 scope 400／403。
```json
{"schema":"tmf-security-review-v1","run_id":"<UUID>","generated_at":"<UTC ISO>","scope":"local_fixed_source_only","network_used":false,"counts":{"pass":4,"fail":0,"review":4,"not_tested":2},"manifest":[{"file":"app.js","sha256":"<64 hex>","bytes":0}],"findings":[{"id":"S06","title":"HTML 渲染審查","status":"review","details":"檢查位置","recommendation":"人工複核","evidence":[{"file":"app.js","line":11}]}]}
```
以上是 schema 示意，不是實際 hash 或完整報告；實際跑出的 JSON 檔隨包附上，可於預覽 HTML 人工匯入。資料無秘密匹配原文、帳號、URL、headers。server 不保存報告；頁上最近 5 筆在記憶體，重新整理消失，手動匯出才保留；若使用者要正式歷史與修復票據，另作後端服務。

## 7. 版本開發與驗收
| 版本 | 已實作／後續交付 | Gate |
|---|---|---|
| Security Review（本包） | 固定審查器、資產證據、歷史、報告、路由閘門、本機 CSP | 43 tests；人工審查 |
| Security.1 | 取得後端源碼及 OpenAPI、真實 staging schema、RBAC/ownership、認證和 401/late-response | 不接正式券商 |
| Security.2 | CI secret scan、依賴 SBOM/鎖版掃描、SAST，測試失敗阻止 merge，artifact 保留 | 無真實秘密進日志 |
| Security.3 | 固定 task/evidence 資料表、reviewer、修復狀態、跨版本比較、版本 hash、人工簽核 | 不以 LLM 判斷通過 |
| Security.4 | 代理隔離／只讀內容、預算、allowlist、明確人工授權，事件記錄及風險告警 | 僅授權測試環境、禁止外部自動檢測 |
| Security.5 | 券商 read-only vendor review、sandbox / scope 驗證、獨立 credential manager | 無實單方法／權限，不能確保唯讀則不接入 |

未來 CI 只對自有 repository、固定 scope 和 fixtures：先做 secret/dependency/SAST，再跑單元/回歸／HTTP 契約，最後人工確認，生成版本化報告。禁止自動部署。此版未建立或修改 Github Actions，也未安裝 SAST/SCA 工具；CI 為開發規格。

## 8. 本機啟動（不部署）
解壓 ZIP 進入目錄，Python 3.10+，Node 用於測試。
```bash
python bridge.py
# 在瀏覽器開啟 http://127.0.0.1:8765/ → 資安中心 → 執行本機審查
python security_audit.py --out security-report.json
node --test test_core.cjs test_app.cjs test_broker.cjs test_security.cjs
python -m unittest -v test_bridge test_security
```
CLI 回傳 2 表示狹義 fail 存在，0 只表示沒有這些固定規則的 fail；review/not_tested 仍需處理。不要直接執行正式 API 或設定真實券商密鑰。CSP 在本機 bridge；HTML 單檔預覽可以查看和匯入報告，但不能直接執行 Python 或真實券商串接。

## 9. 測試結論與自主取捨
以原 TMF Broker 版本為基準，原 30 項自動化測試保留且通過；新增 7 項 Node 與 6 項 Python 測試，總數 **43/43**。另執行本地真實固定檔案審查 10 項（結果見上表和 JSON）。未進行真實 Chrome/iPhone 視覺互動驗收、正式後端、真實 Agent Reach、券商認證及外部安全測試；不能宣稱完整資安或 production ready。此回合不登入、不下單、不更新 GitHub、不部署。維持上版 URL 入口且未接實際券商，兩上游專案只是設計依據，未直接執行任何攻擊型代理。若使用者日後批准部署，先 staging 並依本文件 Gate 完成驗證。
