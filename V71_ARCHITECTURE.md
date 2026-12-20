# TMF V7.1 Integration Release — 統一引擎架構與部署規格
**日期：2026-12-20｜目標 repo：suboren/trading-｜公開網站：https://suboren.github.io/trading-/｜僅紙上研究，永久不下單**

## 0. 原規範不變與本次修正範圍
V7_ORIGINAL_ARCHITECTURE.md 為上一輪原始規格，原封保留。原 VNext AutoDeploy/Broker/Security 架構與台指期研究功能保留；V7.1 是增量整合，不把新引擎及舊引擎同時接到使用者控制面。實際代碼基準為本輪從 GitHub main 讀取的 index.html、app.js、core.js、bridge.py、Pages workflow 等可讀前端/本機服務，非推測中的伺服器源碼。本次沒有真實券商憑證、原正式後端原始碼、部署管理員授權或真實交易資料。

| 使用者要求 | V7.1 已交付／限制 |
|---|---|
| 1. 把第一套 Replay 改掉 | 已移除主頁舊 Replay/回測頁面與 app.js 操作函式、停用舊遠端 /replay、/backtest API 的前端呼叫，classic 從新版發布白名單剔除。兩入口改往 quant.html，使用新統一 Replay 與帳簿。**原遠端服務本身尚未刪除或修改，公開網站尚未切換。** |
| 2. 標準化一套 | `quantlab/paper.py` 同一帳簿、`Strategy/Risk` 同一配置、資料 hash/契約/時間窗及成本相同。完整回測與未受控制操作的同日 Replay 至盤末結果逐筆相等，通過測試。Nautilus 原生撮合暫未驗證，不能將 reference 稱為 NautilusTrader。 |
| 3. AI 依本架構方式分工 | Agent Reach 沿用公開市場情報；RD-Agent 候選 JSON → 嚴格 schema → 人工審核 → 套用參數。Optuna/VectorBT 只負責研究搜尋與指標；資安/程式審查沿用 ARTEX / Claude-BugHunter / Unslop 規格。**未啟動真實 LLM/外部 Agent 自動迭代。** |
| 4. 單一資料庫 | 已實作私人 SQLite，dataset/bar、session、command、report、selection、proposal、audit 共存。相同來源與 manifest hash dedupe，重啟可恢復。不是把原遠端行情/Supabase/券商帳戶等不同信任邊界強制合併。 |
| 5. 直接部署 | 已合併 CI 到唯一 `.github/workflows/pages.yml`、白名單打包與自動測試。GitHub 連線確認 `pull=true,push=false,admin=false`，沒有推送或部署。研究後端目前 loopback 單機服務；Pages 靜態網站不能執行 Python，尚未配置正式授權後端。為不破壞既有網站，明確阻擋正式 cutover，不能標記部署成功。 |

## 1. 統一系統架構

```mermaid
flowchart TD
    UI[原 TMF 主頁: 市場/K棒/帳戶唯讀/資安] --> OLD[既有公開行情 GET only]
    UI --> Q[V7.1 quant.html]
    Q --> API[本機同源固定 /api/quant/v1]
    API --> STORE[(單一 private SQLite)]
    STORE --> DM[資料契約及品質]
    API --> S[策略 / 風控配置]
    DM --> LEDGER[統一紙上 Reference Ledger]
    S --> LEDGER
    LEDGER --> A[Replay revision/cursor]
    LEDGER --> B[回測/績效]
    B --> STORE
    A --> STORE
    STORE --> V[VectorBT optional 指標]
    V --> O[Optuna / Grid]
    O --> STORE
    STORE --> N[Nautilus native observer候選]
    RD[RD-Agent export] --> P[Proposal gate 人工審核]
    P --> S
    AR[Agent Reach: 公開情報] -.研究假說供參考.-> P
    UI --> BROKER[獨立唯讀帳戶: 不與 Ledger 串通]
```

一次研究配置對應一個 immutable dataset ID（原 CSV bytes SHA256 + canonical manifest SHA256）。`Strategy`、`Risk` 和資料版本寫入資料庫；同一個 reference engine 供 Replay 和 batch 使用，不能各自發明成交價、手續費、稅費及出場假設。
目標上游 NautilusTrader 日後接替 reference 作為權威成交引擎的前提是原生模擬、事件序列、partial fill、TWD/乘數、費用與真實資料逐筆驗收通過。此版只提供候選 native observer，不假裝 native fill 已完成。

## 2. 舊路由與資料保留
- 既有 `/latest`、`/daily`、`/dates`、`/bars`、`/health/data-quality` 照常保留，全部是原公開行情 GET。舊的使用者登入 UI 與券商/情報/資安保留；研究模組使用本機身分，不會將原 Supabase token 傳入本機研究 API。
- 舊 `/replay`、`/backtest` 前端在 core.js 的白名單被拒絕，active app.js 不含舊操作函式。原站實際遠端 API 是否開放需由其管理者另外關閉；不能聲稱已修改遠端。既有歷史/舊演練不會被本機資料庫刪除，沒有原資料庫憑證，不遷移不可見私人資料。
- classic.html 從候選 release 刪除，不再提供新舊雙 UI；Git 中舊版仍可透過原 commit 回滾。
- 使用者控制從原「盤勢 Replay」與「回測與驗證」導向同一 quant.html。原圖表、情報、唯讀券商與 security UI 保留，不改券商交易權限。
- 原平台 K 棒是 5min；V7.1 接受原生 1min 或 5min。只接受完整指定交易窗口，資料缺漏報錯，絕不把 5min 拆成假的 1min/tick。較長週期與跨月原 V7 規格之後照原計劃驗證。

## 3. State Manager / Replay 一致性
每個 session 封存 dataset ID、日期、盤別、strategy、risk、cursor、revision、status、control timeline。初始 READY、ADVANCE 後 PAUSED、到尾 ENDED、模擬停機 HALTED。播放速率只改前端計時，不影響成交假設或 K棒時間。
每個變更帶 32 字元 key + expected_revision。SQLite BEGIN IMMEDIATE 令同時提交只有第一個符合 revision；不同 key 同 revision 回 409。相同 key/payload 重回原 revision 快照，不重做修改；不同 payload 使用舊 key 拒絕。保存控制資料（而非每次重複保存所有 K 棒）；snapshot 可重建。前端逾時鎖操作，重新同步以同 key 同 payload 確認原命令，成功後取最新權威快照；不要盲目生成新 key。關閉分頁未完成操作不保存在前端，重啟可從歷史恢復已提交狀態，revision 仍有效。建立 session 與研究 job 本版非全局冪等；錯誤後查歷史避免重建重複工作。
未揭露資料從不送到 Replay 前端；信號僅從 visible prefix 計算。前一棒信號 → 下一棒開盤不利滑價 → 同棒停損優先；末棒依完整已知交易日曆窗口判斷，不把任意 prefix 末棒當收盤。控制全部是 paper：STOP_NEW 停新倉（既有倉可依策略離場），RESUME 解除人工停新倉（不覆寫風控鎖），FLATTEN_HALT 假設在最後已揭露收盤加不利滑價平倉並停止。本版 1 口、OHLC 紙上模型，不是 Tick 真實履約。
完整日/夜盤 batch 無 manual control，與逐根 Replay 到盤末一樣，測試比對全部 result（包括每筆 trades、equity、drawdown）。若手動停止或平倉，差異是明確輸入，不是引擎衝突。

## 4. Database / Data Gateway
私人單機預設 `~/.tmf-v71/research.sqlite3`（可用環境變數 TMF_RESEARCH_DB 指定私人持久化路徑）；SQLite WAL、foreign keys、BEGIN IMMEDIATE、0600 新檔。WAL/SHM 為同一邏輯 SQLite DB 的副檔，不是第二資料庫。不要移到 public repo 或多人未隔離網路磁碟。
- datasets：metadata、來源種類、contract、activation/expiry、bar interval、窗口、hash。
- bars：dataset_id + seq、時間、交易日、盤別、OHLCV；同 dataset 不重複時間。
- sessions/commands：revision、操作 key 唯一、control timeline、操作結果版本。
- experiments：research report、來源、參數、成交明細、績效、時間。
- selections：完整研究選擇、trial 及風控；每 dataset 保留區間評估僅一次（同 DB 交易）。
- proposals：人工/rd-agent-export 自述來源、候選參數、審核狀態。
- audit：物件/動作/日期；不記錄券商憑證、私有 key；不是不可竄改的法定稽核。
相同 dataset+manifest dedupe；不同 immutable dataset 版本內重疊行情目前可重複儲存，之後可建立 content-addressed bar 實體層。非全域逐筆去重。
來源 `synthetic` 或 `historical_unverified`，不可能僅靠 hash 證明真實官方行情。演練需要合法取得真實行情匯入；沒有代填或偽造。原市場頁是獨立上游行情，只讀取；研究 SQLite 不宣稱取代交易所或遠端行情庫。
manifest 參照原 V7 格式，新增可選 `bar_minutes: 1|5`（無此欄為 1）；所有 timestamps 含時區，Asia/Taipei normalize；同契約/時窗，不利用未完成棒。1min 和 5min 的結果不能直接當成相同訊號，SMA 週期以棒數為單位。舊 K棒頁匯出 CSV 可經 `import_tmf5.py` 轉正規欄位；活動/到期時刻與交易窗口必須按官方資料逐一核對後提供。只收完整時窗，不補零成交分鐘。
真實資料要分開獨立來源授權、下載日期、官方 calendar 版本、換月事件。正式生產仍需驗收夜盤跨假日、到期終止、日曆、保證金、資料授權及 L1/L2/Tick。

## 5. AI 協調與四核心不變
- Agent Reach 保留原本 bridge 搜尋，不直接把消息當交易命令。
- RD-Agent 不直接安裝到有 GitHub、券商、使用者憑證的進程。受審隔離 worker 的匯出 `tmf-proposal-v1` 可使用新版頁面匯入；只採 hypothesis 和 Strategy schema，另存 pending 狀態，核准後填入目前策略參數。候選的 origin 自述非簽章來源；沒有執行任意模型程式。人工可以直接設定策略，不能將 UI review 當成隔離的機構級風控。
- VectorBT optional 指標適配器可在 Optuna/Grid 參數研究中選用；執行後與 reference signals 比對，失配停止，不偷回退。正式快速矩陣化仍為原 V7 路線。
- Optuna optional TPE 與本機 Grid 明確區分；24 trials UI budget、固定 seed、同一帳簿、訓練/驗證按時序切分。進行研究選擇後，保留區間以 DB 鎖一次。由於使用者可全樣本探索及另匯入資料，此不是防研究員洩漏的 holdout lockbox；正式一次性保密資料流程仍按 V7 規格設計。
- Nautilus native Bar observer optional：讀 SQLite 同一 dataset，傳入 SIM venue，觀察 1/5min events 序列。只有成功運行才會產生 native event audit。外部 package 未安裝，此候選未實機測試，不能聲稱原生撮合替換已驗證。
- 防禦原則保留前版 ARTEX、Claude-BugHunter、Unslop，用既有資安中心加固定檔案審查，無外部自主掃描或惡意功能。未實際安裝這三個第三方上游 CLI。

## 6. Local API 契約與邊界
只允許本機 `127.0.0.1:8765`/localhost 同源，GET/POST 皆需固定 X-TMF-Research:v71 header、POST Origin 精確同源，固定內容與長度限制。沒有 CORS wildcard、任意路由 proxy、任意 code/command 或 broker API。資料庫 path 不可由 HTTP input 指定，資料檔未列於靜態白名單。原 Agent Reach 查詢保留舊邊界。
| 方法 | 路由後綴（/api/quant/v1/） | 功能 |
|---|---|---|
| GET | capabilities, datasets, history | engine status、庫存、歷史 |
| GET | sessions/:id, reports/:id | snapshot、報告 |
| POST | datasets/demo, datasets/import | 明示合成資料、合法匯入 |
| POST | sessions, sessions/:id/command | 重建紙上 session、CAS/冪等操作 |
| POST | backtest | 完整盤 / 全樣本 OHLC 探索 |
| POST | optimize, holdout | 封存參數與一次保留區間評估 |
| POST | proposals, proposals/review | 聲明式策略候選與人工審查 |
| POST | native-audit | 可選、未驗證的原生事件稽核 |

瀏覽器 UI 只有同源 local host 能啟用研究控制；不送券商憑證或原網站 Authorization。這不是多人正式身份認證；不可改成 0.0.0.0 對外公開。正式時需 authenticated private service、持久化儲存、owner ACL、API quotas、驗證 token、正確 CORS/HTTPS、秘密管理、job queue、資源上限、資料庫備份，券商仍為獨立真唯讀 scope。

## 7. 部署：單一 pipeline、正式切換有條件
目標仍為使用者要求的自動 GitHub 更新與部署，不額外建立另一個 deploy workflow。
- 本次 GitHub connector 查詢 repo suboren/trading- 返回 pull=true, push=false, admin=false。沒有 GitHub commits、PR、origin push、Pages deploy、原遠端 API 修改、券商登入。不能使用其他身份或取憑證繞過。
- 單一既有 `.github/workflows/pages.yml` 保留 PR/main 驗證、Pages artifact build 與部署 job；加入 V7、V7.1 單元/整合及 Node 測試。在 verify 明確輸出 hosted_ready=false，因本版 loopback-only API 未配置 hosted 替代方案。build 仍可驗 Pages 白名單 artifact；deploy job 目前不能執行。**不是只改變一個環境變數即可安全上線。** 待正式 private backend/auth/storage、瀏覽器與 native release gates 完成後，將輸出改為真正驗證結果，main 通過才可自動發布。先部署私有研究後端，再切換前端。
- 可直接在使用者自己的電腦運行 V7.1 全功能 local 模式；不需要等待 GitHub Pages。原網站維持原可用版本，不能部署一個會使公開 Replay/回測變成停用頁的未驗證版本。若使用者明確採本機模式，正式 Pages 可改成引導安裝，但不是完整線上研究，須按需求再驗收。
- Repo owner 需授權 GitHub integration Contents write、Pull requests write、Actions/Pages 必要權限；若已配置原 Pages deployment workflow，保留原 repo settings 和 public config / Actions variables。不要把 secret 放 config.js / GitHub。
- 交付附 `V71_MERGE.patch`，基於本次讀取的 blob sha；在授權 repo 工作樹乾淨，先 fetch 最新 main、`git apply --check`，比對差異；若 upstream 已變更，請在新分支重新合併並驗收，不要直接覆蓋。patch 不修改現有 config.js 或未知 repo 檔案。先 PR/CI，再經授權發布。
- rollback：保留前版 commit、將新 PR revert；舊版資料不被本機研究服務刪除。不要手動改 Pages source、曝露資料庫或伺服器 port 來繞過部署 gate。

## 8. 測試及實際完成
本機 Node 31 pass；原 Python + V7.1 HTTP/SQLite 31 pass、browser 1 skip；V7 Reference 23 pass、上游 optional 3 skip。**共 85 通過、4 跳過，0 失敗；四項跳過不等於已驗證。** 瀏覽器測試首次啟動因 Chromium 執行檔不存在而無法運行，記錄未驗收；重新測試標示 skip。Python 3.12、Node v24。Pages 白名單 staging build 用假公開設定成功，沒有公開 artifact 或真實秘密。固定資安審查 4 pass / 4 review / 2 not_tested，非完整安全證明。原生 Nautilus、VectorBT、Optuna 無套件，不假稱已實機驗證；RD-Agent 無 LLM API/隔離 worker，未啟動。
驗收重點：同一盤逐筆 result equality；prefix 不提前平倉；revision 競態；冪等 key、停止新倉/平倉、重啟恢復；5min 原資料不拆造；單 DB dedupe；保留區間一次；人工審核；legacy/真實路由拒絕；HTTP 同源；舊市場/情報/券商/資安/白名單。完整 log 在 TEST_RESULTS.txt。
實際市場行情、原 API 直播連線、跨日歷史日曆真值、券商唯讀授權、正式登入、hosted API、native matching、真實延遲、mobile 視覺、GitHub runner、Pages deploy：尚未驗證。

## 9. 使用方式
解壓 code ZIP 內 `release/`，本機 Python 3.12：
```sh
# 僅當缺 config.js；有現行公開設定時勿覆寫
python -c "from pathlib import Path; p=Path('config.js'); p.open('x').write(Path('config.example.js').read_text()) if not p.exists() else None"
python bridge.py
```
開啟 http://127.0.0.1:8765/quant.html，先「建立合成測試資料」，選日盤日期 → 建立新紙上 Replay → +5 棒或播放 → 同盤完整回測。結果應符合上述同條件對照，不是真實績效。重新同步及歷史可恢復已提交狀態。亦可從原首頁選 Replay / 回測跳轉。
實際資料來自已有合法權限的 1/5 分 K CSV + manifest；舊平台 5min 匯出資料可用 `python import_tmf5.py --help` 轉正規格式。不要把設定的契約日期、交易窗口從未核實資料猜出來。Optuna、VectorBT、Nautilus 需另依原 V7 規格安裝版本鎖、實機驗收；日後才可切換為正式事件媒合引擎。
