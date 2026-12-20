# TMF VNext Review：測試紀錄（2026-12-20）

## 已執行
- Node 原生測試：29/29（10 core + 9 VM fake DOM/fetch + 5 broker contract + 5 security），全部 PASS。
- Python unittest：14/14，全部 PASS（本機臨時 HTTP 埠／假 CLI，不向外部發送搜尋、不呼叫交易後端）。
- 合計 43 項自動測試。涵蓋 OHLCV 數值、時區、日 K、排序、Replay cursor/夜盤/忙碌與不確定狀態、URL/CSV、DOM ID、離線啟動、token 隔離、登出後晚到回應、日夜盤競態、Agent Reach action items envelope、去重、舊快照、Host/Origin 與靜態資源限制。
- Node 靜態語法檢查、Python 編譯檢查。
- 原 repo index.html 審查 SHA 與實際下載檔一致。

## 未執行與限制
- Chromium launcher 存在但 /usr/lib/chromium/chromium 不存在，無法做真正 Chrome 視覺或 iPhone 互動測試；VM DOM 為模擬而非瀏覽器。需補測行動版排版、Canvas、鍵盤和 in-browser CORS。
- 未呼叫真實 production POST、未登入 Supabase、未建立實際 Replay、未執行實際回測或修改 server/db/GitHub。
- Agent Reach CLI 未安裝／未執行真實網路搜尋。用與 upstream search action 相同 envelope 的假 CLI 驗證解析。
- 需要後端源碼/OpenAPI 與 staging，確認 protected GET/POST、完整 response 欄位、mode/夜盤/cursor contract、日期排序、回測校驗和以及 server-side 權限/冪等。
- 本地 uncertain marker 與單頁鎖不能替代 server idempotency、跨分頁鎖或取消後端操作；人工解除提示不是伺服器已完成的證明。
- 此版獨立工作草稿，未部署，不能宣稱 production-ready。

## 券商入口增修測試
- 官方目錄六家 HTTPS、靜態 allowlist、常用期貨商偏好不觸發網路、非法代號清除，帳戶狀態仍未連線。
- 未來帳戶唯讀契約 fixture 拒絕多餘與秘密欄位、provider/currency mismatch、失效時間／重複持倉；null 保留，stale 標記。
- 本地 GET/POST 券商訂單、帳戶、連線路由皆 404。沒有 broker SDK 或真實 API 呼叫。
- 實際券商官網點開、瀏覽器視覺及連線、券商權限均未實機驗證。官方網址依期交所網站名單核對。

## Security Review 增修
- 29 Node + 14 Python，共 43/43。新增路由及參數白名單、不合法路由不發請求、資安同源空 body 無 token、報告格式與重算、候選秘密遮罩、拒絕 symlink、固定目標、CSP/安全標頭 HTTP 回應。
- 實際本機固定檔案 audit：4 pass、0 fail、4 review、2 not_tested；附 LOCAL_SECURITY_REPORT.json。
- 只有局部規則通過，不代表無漏洞。未掃描正式後端、外網、券商、未使用真實 Agent、未進行瀏覽器視覺驗收。

## AutoDeploy 更新
48/48 本機測試通過（30 JS + 18 Python）；新增 public-only Pages build、公開 key 限制、HTTPS URL 與唯讀快照切換清理。未使用 GitHub runner、正式部署、券商資料、瀏覽器視覺測試。
