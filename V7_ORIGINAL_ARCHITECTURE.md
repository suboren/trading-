# TMF V7 Quant Strategy Lab — 四核心量化策略研發架構
**版本：V7.0 開發交付｜2026-12-20｜適用：suboren/trading-**

- 交易平台：https://suboren.github.io/trading-/
- **只進行研究、回測與紙上演練；券商帳戶維持前版唯讀授權規劃，不包含真實下單、改單、刪單或真實平倉。**
- 這是可獨立執行的增量開發包，不是已上線版本。先前的 TMF_VNext_AutoDeploy_Architecture.md 與程式包為整合基準：保留既有市場/登入/Replay/回測/情報/資料品質/券商/資安八頁，保留主分支通過測試後 Pages 自動部署的目標。沒有推送 GitHub、啟用部署、連接帳戶或修改正式後端。
- 已實作：離線 OHLC 研究引擎、策略契約、資料品質、參數搜尋、封存選擇結果、獨立 holdout 命令、驗收測試、報告檢視器，以及四核心的整合接口／候選適配器。**外部四核心未安裝/實機執行；不得將本機參考引擎的成績標成上游引擎結果。**

## 1. 產品定位及設計原則

從原本行情與演練工具升級為「研究假說 → 策略配置 → 快速回測 → 優化 → 高擬真驗證 → 紙上觀察 → 版本封存」閉環。不是自動下單平台。先求資料與回測可信，再考慮速度與 AI 自動化。

| 核心 | 上游專案 | 在 TMF 的角色 | 不應做的事 |
|---|---|---|---|
| NautilusTrader | https://github.com/nautechsystems/nautilus_trader | 事件流、逐筆回放、模擬撮合、驗證同一策略 | 不建立 live node、不配置券商交易 client、不把 Bar 模擬當逐筆 |
| VectorBT | https://github.com/polakowo/vectorbt | 指標矩陣與參數批次篩選 | 不用股票現金帳簿直接計算期貨槓桿結果；不得看未來 |
| RD-Agent | https://github.com/microsoft/RD-Agent | 研究假說、因子/模型探索、實驗迭代與候選輸出 | 不直接執行 AI 產生的程式、不讀帳戶資料、不看最終 holdout |
| Optuna | https://github.com/optuna/optuna | 條件式參數空間、試驗排程、目標函數與研究紀錄 | 不用同一未來測試集反覆最佳化；不只追求最高獲利 |

原 Agent Reach 只進入有來源時間與可信度標記的研究情報，不直接發出交易訊號。ARTEX/Claude-BugHunter/Unslop 延續前版審查、程式品質、安全隔離的理念；不在此包執行它們。新增模組是獨立原創實作，不搬用上游程式碼；正式引入依賴前，逐套核對 LICENSE、版本、轉授權、行情再散布條款。

## 2. 四引擎協作總圖

```mermaid
flowchart TD
  A[合法行情 Tick / OHLC / 契約與日曆] --> D[Data Gateway / 品質閘門 / 不可變 manifest]
  D --> S[時間切分 Dev / Validation / Locked Holdout]
  I[Agent Reach 可追溯公開情報] --> R[RD-Agent 隔離研發]
  S -->|僅研發資料| R
  R --> P[候選 JSON / 人工審核 / 版本凍結]
  P --> V[VectorBT 指標與批次 screening]
  S -->|僅研發資料| V
  V --> O[Optuna 約束式搜尋]
  O --> V
  O --> F[選擇策略版本 / 固定成本與資料雜湊]
  F --> N[NautilusTrader 歷史事件驅動驗證]
  S -->|單次解封 holdout| N
  N --> Q[壓力測試 / 成本敏感性 / 風控審核]
  Q --> L[研究報告 / 紙上策略庫]
  L --> UI[策略中心 / 回放 / 績效]
  B[券商唯讀帳戶服務] --> M[原券商帳戶檢視]
  M -.永不連到研究引擎.-> X[禁止真實下單]
```

**核心依賴方向：** RD-Agent 只能輸出聲明式候選；Optuna 管試驗及目標，不擔任成交引擎；VectorBT 管向量化指標篩選；NautilusTrader 管將來的權威事件式撮合結果。它們共用相同的市場資料版本、策略參數、費用假設和時區；不能互相開啟任意命令或繞過驗收。兩種回測有不可避免的微觀結構差異，記錄差異來源，不能只取比較有利的一組。

### 2.1 交付狀態矩陣：不是完成度灌水

| 功能 | 這次程式包 | 上線前缺口 |
|---|---|---|
| NautilusTrader | `native_replay.py` 從同一 1m 資料建立 SIM futures instrument 與 Bar，使用 BacktestEngine 和 observer 驗事件順序的候選適配器；沒有 native 委託 | 安裝審查後的 2.x 版本、驗 constructor/callback/TWD/expiry，Tick/L2 mapping，native 模擬成交、費用、保證金、斷線/回放 parity |
| VectorBT | `vectorbt_signals()` 對每個日/夜盤用 MA.run 計算雙均線，與本機標準訊號逐筆比較，失配即停止 | 安裝後驗 parity；真正多欄矩陣廣播、批次快取、記憶體與效能測試 |
| RD-Agent | `proposal()` 驗證受限候選 JSON，保留來源、自述假說、SHA256、pending_human_review；禁止額外 command/code/URL 欄位 | RD-Agent 自動研發 worker、輸出 parser、隔離容器、模型與成本控制；未啟動 LLM，未取得 AI 產生的策略 |
| Optuna | `tune(...optimizer="optuna")` 寫好 TPE/suggest_int/seed/單 worker objective；未裝時 CLI 停止；grid 路徑已測 | 安裝後實跑 Optuna 測試、資料庫 study、排程/取消、multi-objective 與 nested walk-forward |
| Reference | Python 標準函式庫：可重現的 SMA、1 口多空紙上帳簿、停損優先、滑價、session 平倉、日別切分、grid 搜尋、report | 非撮合引擎、非保證金真實重建、非期交所認證；不能直接升格 production |
| UI | `report.html` 匯入、摘要、權益曲線、最近 100 筆成交；不發網路請求，合成資料警示 | 主平台頁面整合、K 線播放、交易點標記、工作排程和策略編輯尚待接正式 API |
| CI/CD | `.github/workflows/quantlab-ci.yml` 增量 CI 草案，沿用舊 Pages workflow，無部署操作；本地 23 passed、3 skipped | PR merge gate、上游版本鎖與 native 必跑、正式 runner、staging/mobile/auth、Pages whitelist、獨立後端 |

## 3. 功能模組與介面設計

### 3.1 策略開發中心（新導航，原 Replay 不覆蓋）

| 頁籤 | 使用者能做什麼 | 核心模組 |
|---|---|---|
| 策略庫 | 新建、複製、版本比較、封存；查看研究假說/資料區間/審核人/狀態 | Strategy Registry |
| 策略編輯器 | 無程式碼參數和 JSON；受審 Python plugin 另外走 PR 流程 | Strategy Schema |
| AI 研究工作台 | 問題→假說→因子候選→人工審查→已核准的候選 | RD-Agent |
| 快速回測 | 選契約、日夜盤、區間、成本配置、策略；績效和訊號 | VectorBT |
| 優化中心 | 參數上下限、目標、trial budget、試驗散點/等高線、參數重要性 | Optuna |
| 逐筆驗證 | 歷史 Tick、K 線、成交序列、延遲、滑價、帳簿與未成交原因 | NautilusTrader |
| 策略風控 | 多情境成本/滑價、回撤、持倉曝險、不確定狀態 | Paper Risk |
| 報告 | 各版本淨額、回撤、分交易日分時段、樣本外與流程證據 | Experiment Registry |

UI 桌面採上方契約/日期/狀態控制列，左側窄策略清單，中央主圖，右側可摺疊參數；下方 tabs 分績效/成交/資料品質/實驗日誌。手機改為單欄，上方一行資料來源且醒目，主圖優先，控制按鈕固定在圖下，長表格橫向捲動；不留大型無資料白區。需支援台灣常見紅漲綠跌配色與可選色盲友善配色；含文字/形狀辨識，不僅靠色彩。UI 不顯示假的實盤數字。資料、回測、參數優化和 native engine 各自有 status。

### 3.2 策略 DSL 首批模板及後續
V7 參考程式為雙 SMA 趨勢 regime：fast/slow 2–120 篩選、long/short/both、stop/target points、每 session reset；訊號取前棒，下一棒觸發，1 口，無跨盤持倉。後續各模板必須獨立回測：
- EMA crossover / RSI 均值回歸 / Bollinger / 開盤區間突破 / VWAP / ATR regime / 時段過濾。
- 趨勢、盤整、高波動、事件時段各單獨統計，不視作保證可辨識 regime。
- Tick 研究：成交量不平衡／價差、order-flow；需要行情具備相應欄位，不從 OHLC 假造委託簿。
- 自訂 Python 不透過頁面直接貼 code 運行；提交受審 commit、獨立沙箱、版本鎖、無券商工具。RD-Agent 生成內容同樣為不可信候選。

## 4. 資料層：真正台指期 K 線與 Tick

期交所 TMF 商品規格：每點 NT$10，常態日盤 08:45–13:45；夜盤 15:00 至次日 05:00；到期月最後交易日 13:30 收盤且該契約無夜盤。以最新官方契約規格、交易日曆、臨時休市公告為準。來源：https://www.taifex.com.tw/cht/2/tMF?menuid1=12 。

1. 正式資料優先順序：授權逐筆成交/報價與委託簿（最完整）→ 授權 OHLCV → 自製合成 fixture（僅測試）。不可抓取受限制資料、推斷真實成交或重發未授權行情。券商/交易所資料 API 的授權、頻率、歷史可取區間、費用、重散布須個別查核。
2. Canonical tick 欄位（規格，未實作）：event_ts_ns、receive_ts_ns、exchange_seq（或同 timestamp 決定性順序）、trade_id、contract、trade_date、session_id、price、qty、aggressor_side（若未知留 null）；L1 bid/ask、L2 depth（若授權及存在）分 topic。保留原始檔及 checksum，禁止默默轉造 tick。
3. Bar 契約：1m 一筆，時間為該棒結束；OHLCV 由逐筆事件窗口聚合，清楚定義邊界與交易所尾盤成交的歸屬，後續 3m/5m/15m/60m 按 session 起點聚合。不跨休盤補 K，不用未完成 K 作為訊號；缺漏顯示 gap，不臆造成交，零成交與資料遺漏要有可區分的來源標誌。
4. `data.py` 實作：timestamp 有時區且分鐘對齊、交易日期與 session 明列、單一 TMFYYYYMM、合約活動/到期時刻、原始 bytes SHA-256、來源種類（synthetic 或 historical_unverified）、日/夜窗完整 1m bars、重複/倒序/跨契約/非法 OHLC/缺棒全部拒絕；上限 250,000 棒和 32MB 檔案。為安全簡化，任何零交易量棒也拒絕，正式資料需另制定無成交空棒政策。
5. 夜盤 trade_date 採來源/官方日曆對應的下一交易日而非日曆日期，不硬加一天（跨週末、假日、到期例外）。本版 manifest 由人工供應並校驗基本時窗，**不能驗證日曆正確或資料真假**。樣本合成日盤示例非完整授權市場資料。
6. 處理換月：研究連續合約可有明確調整方法，實際模擬成交及乘數用未調整的指定到期契約；新舊月同一策略分 segment，保留 roll event 的成本，測試結算日，禁止直接將跨月價差算成策略利潤。此版只收單一契約，未實作換月。
7. 行情/帳戶權限分離，Read-only Feed 只能提供最小欄位。即使有真實客戶帳戶資料，也不得進入模型、回測或最佳化。

## 5. 回測時計與模擬撮合規格

### 5.1 避免 Replay 版本不同步
V7 不改寫原既有受保護 /replay API；後端合併時須實現以下協定：
- `session_id` / `dataset_sha256` / `strategy_hash` / `revision` / `cursor_event_seq` / `status` / `pending_command_id` 為單一權威狀態。client 以快照 render，禁止自己 +n 推斷 fill。
- state: CREATED → READY ↔ PLAYING/PAUSED → ENDED；ERROR/UNCERTAIN 先停播放、鎖操作並保留最後已確認快照，不能清空圖表假裝尚未載入。
- advance/control 接收 expected_revision 和 idempotency_key；server per-session atomic compare-and-swap。重複 key 同 payload return previous result；key 重用不同 payload=409；revision mismatch=409 + snapshot。
- Timeout 不能直接重送，先 GET session / operation status。只接受當前 session_id 對應且 revision 不倒退的 response；新 session/切換日期 cancel 舊 request generation。重新同步若 pending 操作被確認才解鎖。
- 日盤與夜盤的播放 cursor、交易事件時間與畫面速度分離，速度 1/2/5/10x 只影響呈現，不改市場事件 timestamp、不改結果。
- Stop-new 與 Flatten/Halt 是紙上演練控制，不對真實券商端點；故障/風險退出報告不可夸大為保證平倉。

### 5.2 本機參考引擎的成交假設
`paper.py` 是 OHLC 可讀性優先的研究帳簿：
- 前一根完成棒的訊號在下一根 open 按不利方向加滑價；不以訊號棒 close 回填。出場時同方向不利滑價。timestamp 欄位為成交所在棒結束，不推定實際秒數。
- 多空每次固定一口 TMF，點值 NT$10。成交淨額 = (出點-進點) × 方向 × 10 − 雙邊設定的費用和稅費。本版費用與稅均為使用者填入的固定 **測試假設**（不是目前券商/期交所實際費率）；滑價是整數點。
- 同棒觸停損及停利 → 停損優先，以較不利的可見開盤/觸發價假設；停利在觸價的假設仍未必能成交，沒有排隊/流動性。開盤跳空使停損可能更差。
- 每盤停止新倉依已實現淨額、紙上固定保證金門檻；超標後鎖新倉，不能保證部位在門檻即平掉。未實現權益按棒收盤標記。盤末假定收盤可平，不代表真實可成交。
- 無隔夜、無槓桿、無動態保證金模型、無風險單位優化、無真實帳戶資金。reference 本身無 broker SDK 或下單 API。
- 報表每筆記錄 signal/entry/exit bar end、direction、entry/exit_price、net_twd、exit_reason、權益曲線、最大回撤、勝率、PF（無虧損時為 null，不標成無限）。不計年化 Sharpe 以避免錯誤年化分鐘數。

### 5.3 NautilusTrader 原生撮合的下一道關卡
`native_replay.py` 先用 2.x Python package-root API 的 BacktestEngine 建立 SIM venue（不是 TAIFEX 真實連線），FuturesContract(TWD, TMF, multiplier=10, tick=1)，同一資料的 BarType/Bar 送入 observer 只檢驗事件序列，不發出原生委託。這一候選適配器必須實機驗證型別、貨幣註冊、契約有效期、時間精度與 callback 順序；套件未安裝，本次未通過原生關卡。
完成 Phase 2 後，實際 native paper 模擬應：
- 同一 frozen strategy 的 on_bar 只產生目標部位意圖，排程在下一可交易 event，不能同一棒反填。Tick 撮合要用實際 event stream 及適當 book type。若只有 Bar，結果標為 OHLC simulation。
- 委託和 fill 都只在 SIM venue。用獨立 adapter 對照 shadow reference，核對每筆 signal time、order time、fill time、點值、手續費、稅、部分成交、撤單、滑價、風控，並記錄差異。
- 優先驗金額/明細守恆，成交次數不必和 reference 模型相同；有差異須有 explain code。若不同 OHLC 假設可引起劇烈績效差異，不允許策略進 paper approved。
- Tick/L2 深度/排隊與延遲模型只有在來源提供時啟用；參數預設不冒充真實市場，缺資料不回退為假 tick；測試時段結束、跳空、拒單、部分成交、限價不成交。

## 6. VectorBT + Optuna：研究與樣本外隔離

### 6.1 快回測
`strategy.vectorbt_signals` 按 session 調用 MA.run，以 NumPy/Pandas/VectorBT 計算量化指標的候選實作，逐筆比對 reference，失配即中止。這一版還不是一次廣播全部參數的高速矩陣；下一階段應快取 shared indicator array、chunked param grid、使用資料 hash + 策略版本 + 成本配置 hash 當快取 key。
用 futures-specific common paper ledger 避免 VectorBT 預設現金/現貨經濟模型將期貨乘數/保證金誤用。可使用 native from_orders 作為對照，不可當權威真實成交。
 
### 6.2 Optuna 研究流程
選定搜尋空間（現在 fast 2–12、slow=fast+gap 4–32、stop 15–45 整數組合、target=2×stop），TPE seed 固定 42、n_jobs=1、trials 1–200；選擇驗證折平均 score = net_twd − 1.5 × max_drawdown_twd，成交少於 3 筆給極低分。這些是研究者自行設定的示例尺度，非金融建議或統計顯著門檻。
本機 grid fallback 為明示 `--optimizer grid`，不是 Optuna 隱形 fallback。若指定 `--optimizer optuna` 但缺套件，停止且錯誤提示。
正式：以 SQLite 單機或 Postgres study storage 保留 trial、seed、環境 lock、資料版本、objective version、時間、參數、結果、錯誤/剪枝原因；多目標可用 NSGA-II（獲利、最大回撤、成本壓力）；優先看敏感性 plateau，不選孤立峰值。

### 6.3 Chronological split、Walk-forward 及 holdout
- 至少 8 個 trading dates。本版將尾端 25% 交易日（至少兩天）列為 holdout，其餘為 development。
- development 內 expanding train dates + disjoint validation dates。因 SMA 規則不用學習，train dates 只定義時序，validation folds 參與超參數選擇；它們不是獨立最終 OOS。各分段重算，指標 session reset。最終選完，寫 selection.json 含兩個資料 hash/策略配置/固定風控/折區間/trials/holdout dates；另命令 holdout 驗證 hash/risk/日期。
- 此版是獨立 CLI 兩步，**不能強制用戶不反覆執行 holdout**，selection 檔未簽章，可編輯；不聲稱真正 lockbox。正式需伺服器 append-only selection registry + immutable dataset + holdout ACL、審核解封一次，不能用 holdout 回饋搜尋或 RD-Agent。重新優化需新 prospectively frozen holdout。
- 真正 nested walk-forward：每 fold 用 train 內部再次切分選參數，鎖定後外層 test 一次；合成完整逐時序 OOS，折間禁越界、含 embargo (依 feature lookback/持倉跨度)；單獨最終 holdout 再驗。V7 程式沒有此完整 nested 流程。
- Leakage 防禦：因子 info_time ≤ decision_time、禁止 centered rolling、全樣本 normalization、未來結算價、補值引入未來、事後選擇最有利合約、抽樣亂序 CV。任何回測都不是未來盈利保證。

## 7. RD-Agent：從想法到可審核策略
RD-Agent(Q) 上游以 Qlib 因子/模型研發循環為主，並不是直接附帶台指期 Tick 資料、CTA 成交或券商服務。官方示例 `rdagent fin_quant` 需要獨立 conda 環境、模型及資料設定，不能直接對本專案跑完就聲稱台指期策略成立。
- RD worker：只掛載 development 匿名行情的 read-only snapshot；不提供 holdout、券商帳戶或憑證。限定 CPU/RAM/時間/最大迭代/token；模型網路代理僅允許必要授權的 endpoint，研究程式 executor 用無網路隔離容器，沒有宿主家目錄、Docker sock、repo write、GitHub token。
- Proposal export：人工或受審 serializer 將 upstream 結果轉成限定策略 schema；不能將任意生成 Python 塞入策略參數。模型文字只顯示/審閱，禁止以此構造命令、任意路徑、網路代理。
- candidate payload：`{"schema":"tmf-proposal-v1","origin":"rd-agent-export","hypothesis":"…","params":{"fast":6,"slow":24,"direction":"both","stop_points":25,"target_points":50}}`。其中 origin 是自述，非簽章驗證的 provenance。匯入只形成 pending_human_review。當前人工示例 origin=human。
- Security/Review：策略 schema 檢查 → 因子時間洩漏測試 → 規則/程式碼審查 → 固定 fixture → 快回測 → 成本壓力 → native 模擬 → OOS → 人工核准放入紙上策略庫，不接真實帳戶。
- 不提供 AI 一鍵自動推主分支。AI 產出候選 PR 與結果摘要，人工負責合併。

## 8. Production 系統模組與 API 契約（設計，未實作 HTTP）
建議分 namespace `/api/quant/v1`，不變更 TMF 舊路由。backend 與靜態 Pages 分離。API 使用受驗 TMF 會話或 BFF、owner ACL、嚴格 JSON schema、idempotency、job quota、監控、輸出大小限制。

| 方法與路徑 | 作用 | 驗收 |
|---|---|---|
| GET /capabilities | 各引擎版本、ready/not_installed/not_verified；paper_only=true | 不洩漏 secret、檔路徑 |
| GET /datasets | 來源授權、版本、契約、日夜範圍、data-quality 狀態 | 私有資料 owner ACL |
| POST /strategies | 儲存 DSL 候選 | schema 正確、hash、不可執行 code |
| GET /strategies/:id/versions | 版本歷史 | immutable versions |
| POST /experiments | 建立 backtest / optimization / replay_audit | 請求只准 allowlist enum/dataset_id/strategy_version/risk_id；不接受自訂命令 |
| GET /experiments/:id | queued/running/succeeded/failed/cancelled/uncertain | owner ACL + revision |
| POST /experiments/:id/cancel | 取消研究 job | idempotency、逾時有狀態 |
| GET /experiments/:id/report | 分頁、來源、假設及結果 | private no-store，簽名報告 |
| POST /proposals/:id/review | 審核、拒絕或核准紙上候選 | 具名人工紀錄 |
| POST /holdouts/:id/unseal | 一次性樣本外驗證 | reviewer + selection hash；rate limit |
| GET /broker/read-only/... | 既有獨立帳戶檢視服務（非本模組路由） | 真正唯讀 scope，否則拒絕連線 |

不存在 live_order / order / cancel_order / real_flatten / 任意代理 endpoint。Paper control 與帳戶服務不同運行身分、網段、金鑰及資料庫。
Jobs worker 可用 queue + background CPU tasks 或隔離 batch job；不在 HTTP handler 同步運行大型 backtest。正式版本有限額、心跳、超時、取消、防重複執行及每個 job 的 manifest。

### 8.1 存儲模型
- dataset(id, owner, source_type, license_ref, contract, calendar_version, range, csv_sha256, manifest_hash, qc_status)
- strategy(id, version, schema_version, params_json, revision_hash, source, status, reviewer)
- experiment(run_id, strategy_version, dataset_id, engine_version, dependency_lock_hash, code_commit, seed, split_id, risk_hash, config_hash, state, error_code)
- trial(study_id, trial_number, params, score, metrics, state, duration, run_id)
- report(report_id, run_id, report_hash, timestamp, artifact_uri, source_kind, sample_stage)
- replay_session(owner, session_id, dataset_id, cursor, revision, state, active_command)
- paper_fill(run_id, event_seq, order_id, side, qty, price, fee, tax, ts_event, assumption_code)
- audit(event_id, actor, object, action, revision, outcome, ts)；不要存入帳戶憑證或完整 prompt 中的私有資訊。
研究資料、個人帳戶快照、公開 Pages artifact 三個信任邊界完全分開。資料可刪除依權限及留存政策，manifest 保留可重現證據。

## 9. 安全與 CI/CD（沿用 AutoDeploy 版）
1. 解壓在 repo root 內新增 `quantlab-v7/`（保持其下 quantlab/ tests/ examples/），將包內 .github/workflows/quantlab-ci.yml 放至 repo root 的 .github/workflows/。不要覆寫既有 root index/app/core/broker/security/bridge/config 或 Pages workflow。
2. 舊版 build_pages.py 僅白名單發布原前端。此版 report.html 先本機使用；正式將其拆成 HTML/CSS/JS、CSP 審查、獨立掛載，在既有 dashboard 加 toggle/link 後才擴展明確 allowlist。絕不直接發布 examples 的私人行情或報告；不要把完整 repo 放上 Pages。
3. 既有 GitHub Pages 自動部署流程保持，必須明確把新增測試納入原 deploy verify job（只另加 workflow 不會自動阻擋舊 deploy job）並要求 main 分支保護與 reviewer。先在 PR/staging 驗功能、驗證現有登入、行情、Replay、券商頁。GitHub Actions 最小權限、審查 action SHA、依賴 lock、SBOM、秘密掃描；未經授權不寫入 repo。
4. Native research、vectorbt/optuna、RD-Agent 使用各獨立且已鎖版本 runtime；不要安裝在同一環境硬解依賴。RD worker 沒有 production token；研究 worker block network egress，只有合法行情 acquisition service 獨立預授權。後端 deployment 使用獨立 private service，不能由 GitHub Pages 執行 Python。
5. 前版券商帳戶如只有包含委託權限的 API key 則不得使用。只允許正式授權且獨立唯讀 scope。禁把 token、帳戶 JSON、個人持倉、模型 API key 放 public GitHub、Pages、AI prompt 等。即使未來啟用自動研發、自動部署，也不得增加真實委託權限。
6. 正式 release：基準 commit + migration diff + data contract tests + 既有 48 項原版測試（需重新執行，不沿用之前結果）+ 此版 23 項 + 安裝後三項 mandatory native integration + staging e2e + security review；任一必要 check fail → 不部署。回滾以安全 revert / 前一版 artifact，不更動真實帳戶。

## 10. 驗收與開發排程

| 階段 | 驗收標準 |
|---|---|
| P0 本機 | 23 項 offline 測試通過；CLI demo → tune → holdout → report；明示 synthetic |
| P1 資料 & VectorBT/Optuna | 受審資料/calendar/時間對齊、native 指標 parity、Optuna trial reproducible、成本核算、資料 hash、選擇與 holdout 隔離 |
| P2 Nautilus | 已鎖版本成功重播，時間順序、合約乘數、TWD、費用、session/delivery、native paper matching、明細差異可解釋；不可假造逐筆 |
| P3 RD | 隔離容器、token quota、人工招募候選、嚴格 schema、prompt injection 測試、禁止讀 holdout/帳戶 |
| P4 產品整合 | 原八頁不退化；策略中心 mobile；Replay cursor/revision/operation_id；服務端 auth/ACL/limits；所有 runner 通過 |
| P5 發布 | PR、branch protection、Pages allowlist、staging、CI success 自動 deploy。沒有任何真實交易功能 |

### 必須另外驗收（非本機 23 項已證明）
- 真實 Tick、L1/L2、保證金/維持率、期交所每期規格及稅費資料、歷史完整性、真實資料授權。
- 多契約、換月、夜盤跨週末/節假日、到期日、零成交分鐘、結算、行情延遲與缺漏。
- native 三項整合測試、實際 RD-Agent 生成合格候選、網路隔離、資源限制。
- Replay timeout、過期 revision、重複 idempotency、多分頁競態、取消、掉線、staging/正式 broker ACL。
- 真實瀏覽器布局與可及性、對比、鍵盤操作。report.html JS 僅通過語法檢查，尚未實機瀏覽器視覺驗收。

## 11. 實際執行及附檔

本次本機 Python 3.12：26 個測試 case，23 pass、3 skip（未安裝 NautilusTrader、VectorBT、Optuna）。RD-Agent 未啟動。完整測試紀錄在 TEST_REPORT.txt。合成 12 日、3600 棒，seed 42；24 個 grid 試驗，再 3 天 holdout。報告為演算法測試，不是歷史行情或策略盈利證據。

在解壓根目錄：
```bash
python -m unittest discover -s tests -v
python -m quantlab.cli demo runs/demo
python -m quantlab.cli tune runs/demo/bars.csv runs/demo/manifest.json --optimizer grid --trials 24 --out runs/selection.json
python -m quantlab.cli holdout runs/demo/bars.csv runs/demo/manifest.json --selection runs/selection.json --out runs/holdout.json
python -m quantlab.cli proposal examples/rd_proposal.json --out runs/review.json
```
瀏覽器本機開 report.html，選 runs/holdout.json 或 examples/demo_holdout.json；不是連線網站。demo 生成目錄與報告必須是新的，防止無意覆寫。

候選整合命令（必須先安裝、版本審查與驗收，非本次測過）：
```bash
# VectorBT / Optuna reviewed isolated research environment
python -m quantlab.cli tune runs/demo/bars.csv runs/demo/manifest.json --provider vectorbt --optimizer optuna --trials 24 --out runs/native-selection.json
# Native Nautilus 2.x reviewed isolated Python 3.13+ environment
python -m quantlab.cli native-audit runs/demo/bars.csv runs/demo/manifest.json --out runs/native-audit.json
```
若套件不可 import，命令應停止並不要輸出假 native 結果。requirements*.in 是候選要求，不是已解析/安全審查或相容性保證的 lockfile。原生 observer 通過只表示事件序列正確，不表示 native 成交已實裝。

## 12. 官方參考（查核日 2026-12-20）
- NautilusTrader Backtesting：https://nautilustrader.io/docs/latest/concepts/backtesting/
- NautilusTrader Quickstart（2.x，最新文檔為 prerelease API，需鎖版）：https://nautilustrader.io/docs/latest/getting_started/quickstart/
- Futures Contract：https://nautilustrader.io/docs/latest/concepts/instruments/futures_contract/
- Trade Tick：https://nautilustrader.io/docs/latest/concepts/data/trade_tick/
- VectorBT API：https://vectorbt.dev/api/portfolio/base/
- RD-Agent Quant Finance：https://github.com/microsoft/RD-Agent/blob/main/docs/scens/quant_agent_fin.rst
- Optuna create_study：https://optuna.readthedocs.io/en/stable/reference/generated/optuna.study.create_study.html
- Optuna TPE：https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.TPESampler.html
- TAIFEX TMF：https://www.taifex.com.tw/cht/2/tMF?menuid1=12
- GitHub Pages custom workflows：https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

**交付界線：** 設計做到完整模組分工及整合順序，原始碼做到可重現本機研究流程、可選引擎適配器和可閱報表。不是四套上游已全面運行的正式交易平台；沒有真實行情、沒有經驗證的投資策略、沒有券商帳戶連線或外部部署。任何上線需 P1–P5 的客觀驗收。
