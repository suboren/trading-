# TMF VNext AutoDeploy & Broker Read-only — 開發規格
2026-12-20 ｜ 本文件覆蓋舊版「不得部署、不更新 GitHub、不連券商」的開發限制。

**新版目標：允許更新 GitHub、啟用自動部署、綁定有正式授權的券商唯讀帳戶；下單、改單、刪單、實際平倉、自動交易永遠不在本版範圍。** 原 Replay 的控制只在紙上演練，不得轉接券商。現在尚未推送、部署或連接帳戶；原因：GitHub connector 回傳 suboren/trading- 的 pull=true、push/admin=false，未指定期貨商與取得唯讀授權。此限制不能透過尋找未授權憑證或改用其他身分繞過。

## 1. GitHub 自動更新與 Pages 部署（已交付工作流程）
目標 repo https://github.com/suboren/trading- ，正式前端 https://suboren.github.io/trading-/ ，目前預設 main。GitHub Actions 契約參考 [官方自訂 Pages workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。本包檔案請合併至 repository root，保留原 backend、既有 public config 契約與 Git 歷史；不要覆蓋其他檔案，不自動更新第三方依賴。

```mermaid
flowchart LR
  Commit[開發分支 Commit] --> PR[Pull Request]
  PR --> Verify[測試與固定本機資安審查]
  Verify -->|人工合併 / main| Main[main]
  Main --> Verify2[主分支重跑測試]
  Verify2 -->|成功| Build[公開檔案白名單 build_pages.py]
  Build --> Pages[GitHub Pages 自動部署]
  Verify2 -->|失敗| Hold[禁止部署，保留上一版]
```

- `.github/workflows/pages.yml`：PR 或 main push 跑 Node/ Python tests、固定 audit；只有 main 的非 PR event 通過才能 build 和 deploy；手動 workflow_dispatch 僅 main 可部署；不讓 fork PR 存取部署權限。
- verify job `contents: read`，不裝 Agent Reach、不登入、不探測 production、不呼叫券商。build job 使用公開配置變數、白名單檔案、最小權限；deploy job 才需要 `pages:write`、`id-token:write`，設 github-pages environment 與 concurrency。
- `build_pages.py` 只發布 index.html, ui.css, core.js, broker.js, security.js, app.js, 生成的 config.js, .nojekyll；不發布 Python/報告/測試/帳戶資料/秘密/完整 repo。
- CI 如偵測固定 audit fail 或測試失敗，停止部署；review/not_tested 不等於安全，合併前人工另核對。不能把 audit pass 當真實券商安全證明。Actions 官方版本 tag 已寫入；生產部署前建議審查並鎖 SHA，避免供應鏈漂移。
- Pages 靜態站無 Python 服務，Agent Reach 或 Security 本機執行功能仍需要本機服務／報告匯入，若要線上使用則另建獨立、有認證的後端部署路徑；本次不部署 Cloud Run，不將券商 credentials 放進 Actions 或公開 repo。

### 1.1 管理者首次設定（尚未執行）
1. 由 suboren/trading- 擁有人授權推送／建立 PR。先確認最新 main、備份 commit SHA、比對 diff，保留上一版，避免直接覆蓋目前網站。
2. 將程式碼放在 repository root；將本包 `.github/workflows/pages.yml` 納入 commit，保留 .github。
3. Repo Settings → Pages → Build and deployment → Source GitHub Actions；確認 environment github-pages 只允許 main、分支保護要求 verify checks；root Pages 切換需 maintainer/admin 審核，不能讓 branch deployment 與新 workflow 互相覆蓋。
4. Settings → Secrets and variables → Actions → Variables，設定 TMF_API_BASE（可空，預設現有 TMF API origin）、TMF_SUPABASE_URL、TMF_SUPABASE_PUBLIC_KEY（現有 Supabase **public anon/publishable key**，不能用 service_role）。需核對現有原始 repo public config，不把 broker 或私人 key 當公開變數。缺 URL/key 或不合法則 build fail closed，避免部署破壞原登入。
5. 建立 PR，通過 tests；在 staging/本機測試原行情、OTP callback、protected API schema、Replay、回測、手機排版；取得 owner 核准合併 main。
6. main push 後自動部署，核對 Actions 結果、Pages URL、實際網頁新 commit；失敗時維持上一站點並根據 log 修正。rollback 使用 revert commit 或核准的已知正常 commit 重跑。
7. 本次尚無 repo write/admin，沒有提交 workflow 或變更 Pages source；workflow 未在 GitHub runner 實際驗證。初次上線須按上述步驟授權。

## 2. 券商帳戶唯讀介接（保持不下單）
使用者要從原「官網入口」提升至帳戶資料串接。券商未指定，不能假定任一家提供真唯讀權限或 API 欄位一致。這版先交付本機快照檢視與受限契約，待指定後進行實際 provider adapter 審查。

### 2.1 已實作
- 券商頁六家官網入口保留；新增本機唯讀 JSON 快照匯入，展示權益、可用保證金、持倉方向/數量/平均成本/未實現損益、資料時間/陳舊狀態。
- 只允許 file:// 或 http://localhost／127.0.0.1，本機記憶體使用；公開 Pages 禁止匯入帳戶快照；無網路上傳、無本地持久化、無 credential fields。切換期貨商、登出或清除資料時清空。匯入報告不是已驗證帳戶連線，顯示「本機快照 · 未連線」，不使用測試數據充當真實持倉。
- 既有 broker.js 嚴格匿名化 schema 驗證、provider matching、無額外欄位、幣別/時間/數值約束、null 保留、過期 flag；格式見原 BROKER_READONLY_SPEC.md。
- 仍沒有真實 broker SDK、OAuth/token exchange、交易端點、一般代理、委託/成交方法、下單權限；沒有調整任何真實部位。
- broker 的真實 live 帳戶資料若要在 hosted UI 顯示，必須使用獨立授權後端和適當使用者認證，不直接由公共靜態頁存放秘密。

### 2.2 待指定期貨商後的規格
| 模組 | 唯讀用途 | 啟用條件 |
|---|---|---|
| Broker Auth Service | 券商官方登入／授權流程 | 所選期貨商允許獨立唯讀 scope，身分歸屬、可撤銷，需要管理者與使用者自行授權 |
| Account Adapter | 權益、保證金 | 固定 API 文件，服務端 allowlist |
| Positions Adapter | 真實持倉、未實現損益 | 契約、幣別、資料時間；必要時對帳 |
| Quote Adapter | 官方行情（視許可） | 即時／延遲、交易所授權及合約映射 |
| Security | 不下單 | 券商憑證必須真正唯讀；如果只支援含交易權限的金鑰，不允許接入 |

後端擬定獨立唯讀服務，部署於隔離環境，認證由官方 OAuth 或 SDK 指定流程並由使用者本人完成；伺服器密鑰管理，不寫入 Pages/config.js、GitHub、Logs、Agent Reach 或 Security report；讀取 route 使用固定 provider、account ownership、最小權限、限流、逾時、稽核、撤權。不能把 TMF Supabase token 當券商 token。唯讀 adapter 不提供下單、改單、刪單、平倉、偵測到行情直接交易、任意 RPC/URL proxy；前端顯示禁用不是保護邊界，服務端和 vendor scope 均需獨立驗證。Agent 無券商 API 工具權限；歷史 Replay 不傳真實持倉資料或情報指令到任何 broker。

## 3. 交付與驗收
- `.github/workflows/pages.yml`、`build_pages.py`、`test_pages.py`、原 Security Center、原完整研究功能、broker 快照 UI。
- 執行本機 30 Node + 18 Python = 48/48 ；純本地 build 用 fixture public key，未使用任何真實密鑰。測試包括 artifact 白名單、拒絕 service_role/非 public key、不合法 origin、拒絕重用 build output、券商本機資料展示及切換清理，不證明 production 已上線。
- 實際 GitHub 推送／Actions runner／Pages 變更／正式 CORS & OTP／券商 API 權限與認證未執行。真正瀏覽器 desktop/mobile 視覺仍待驗收。
- 首次 deployment 前先檢查 repo 已授權、變更可 rollback、測試通過且 staging 相容；之後 main 更新依 workflow 自動部署。無下單為不可放寬約束。
