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
