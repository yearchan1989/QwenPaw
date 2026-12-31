# Connectors （連接器）

The Connectors page (sidebar → Workspace → Connectors, route `/connectors`)
is a one-click / paste-to-connect layer on top of QwenPaw's existing MCP
client support. Connecting a connector creates (or updates) one MCP client
for the **current agent** with key `connector-<id>`, enabled immediately.
Enable/disable and remove on the Connectors page operate on that MCP client;
the MCP page shows the same client for advanced settings.

Built-in presets: Figma, GitHub, Filesystem, Brave Search.

## Connector snippet format

Anyone can author a connector as a JSON snippet. The user pastes it into
"Paste a connector snippet", fills in the fields it declares, and clicks
Connect. Example (Figma):

```json
{
  "id": "figma",
  "name": "Figma",
  "description": "Read Figma designs and download assets.",
  "transport": "stdio",
  "command": "npx",
  "args": ["-y", "figma-developer-mcp", "--stdio"],
  "fields": [
    {
      "key": "token",
      "label": "Figma personal access token",
      "type": "password",
      "target": "env:FIGMA_API_KEY"
    }
  ]
}
```

Example (remote server with a Bearer token, GitHub):

```json
{
  "id": "github",
  "name": "GitHub",
  "transport": "streamable_http",
  "url": "https://api.githubcopilot.com/mcp/",
  "fields": [
    {
      "key": "token",
      "label": "GitHub personal access token",
      "type": "password",
      "target": "header:Authorization",
      "prefix": "Bearer "
    }
  ]
}
```

### Schema

| Key | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Stable identifier: letters, digits, `-`, `_`. The MCP client key becomes `connector-<id>`; reconnecting the same id updates it. |
| `name` | yes | Display name. |
| `description` | no | Shown on the connect form and the connected card. |
| `transport` | no | `stdio` (default), `streamable_http`, or `sse`. |
| `command` | stdio | Executable to launch, e.g. `npx`, `uvx`. On Windows, `npx`/`npm`/`yarn`/`pnpm`/`bunx` and `.cmd`/`.bat` commands are automatically launched via `cmd /c`. |
| `args` | no | Argument list for `command`. |
| `url` | remote | http(s) MCP endpoint URL. |
| `headers` | no | Static headers for remote transports. |
| `env` | no | Static environment variables for stdio. |
| `fields` | no | Values to ask the user for at connect time (see below). |

### Fields

| Key | Required | Meaning |
| --- | --- | --- |
| `key` | yes | Unique within the snippet. |
| `label` | no | Form label; defaults to `key`. |
| `type` | no | `password` (default, masked input) or `text`. |
| `target` | yes | Where the value goes: `env:NAME`, `header:Name`, or `arg` (appended to `args`, e.g. a folder path). |
| `prefix` | no | Prepended to the value, e.g. `"Bearer "` for an Authorization header. Not applied to `arg`. |
| `placeholder` | no | Input placeholder. |
| `required` | no | Default `true`. Optional fields left empty are skipped. |

Field values are substituted into the MCP client config at connect time and
stored with that client (same storage as manually created MCP clients).
The Connectors page never displays saved secret values.

Implementation: `console/src/pages/Agent/Connectors/manifest.ts`
(`parseConnectorManifest`, `buildConnectorClientData`, `CONNECTOR_PRESETS`).

## 派發俾外部 code agent（ACP 委派）

QwenPaw 係唯一設定入口：連接器同寫 code 規範喺 QwenPaw 設定一次，
經 ACP 委派（`delegate_external_agent`）俾 Claude Code／Codex／
Qwen Code／OpenCode 時自動派發，外部 agent 唔使自己再配 MCP。

### MCP／連接器轉發（`forward_mcp`，預設開）

開委派工作階段時，QwenPaw 將當前智能體**已啟用**嘅 MCP 用戶端
（包括連接器頁建立嘅 `connector-*`）經 ACP `new_session` 嘅
`mcp_servers` 參數交俾外部執行器，stdio／streamable_http／sse
三種 transport 都支援。Windows 上 `npx` 等 `.cmd` shim 會自動用
`cmd /c` 包裝，同 QwenPaw 自己啟動 MCP 時一致。

- **安全注意**：轉發包含已解析嘅憑證（env／headers 入面嘅 token），
  即係外部 agent 進程會攞到同等權限。唔想俾邊個 runner，就喺
  ACP 設定頁關閉佢嘅「轉發 MCP／連接器」開關（每 runner 獨立），
  或者喺 agent 設定檔將該 runner 嘅 `forward_mcp` 設為 `false`。
- 個別 MCP 用戶端憑證解析失敗會跳過並記錄，唔會令成個委派失敗；
  runner 唔接受 `mcp_servers` 時會退回無轉發嘅工作階段。
- OAuth 類連接器轉發嘅係當刻嘅 access token，過期後外部 agent
  嗰邊唔會自動續期；長任務建議用個人存取權杖（PAT）類連接器。

### 寫 code 規範派發（`dispatch_standards`，預設開）

委派 `start` 時，QwenPaw 讀取項目根目錄嘅規範檔
（優先 `AGENTS.md`，其次 `QWEN.md`、`CLAUDE.md`，上限 32KB，
過長會截斷並註明），加到第一條訊息前面，標明係 QwenPaw 派發嘅
項目規範。若有 `AGENTS.md` 但冇 `CLAUDE.md`，會自動建立內容為
`@AGENTS.md` 嘅 `CLAUDE.md`，令 Claude Code 跟同一份規範；
已有嘅 `CLAUDE.md` 永不覆寫。規範檔唔好放 secret，佢係會
commit 上 repo 嘅。每 runner 可喺 ACP 設定頁關閉「派發寫 code 規範」。

實作：`src/qwenpaw/agents/acp/dispatch.py`。

## 由官方範本建立第三方供應商

第三方轉發跑同官方一樣嘅模型、API 完全相容，只係 endpoint 唔同。
新增自訂供應商時，喺「官方範本」揀返對應嘅官方供應商（例如
OpenAI／OpenAI (Response API)／Anthropic），QwenPaw 會複製佢嘅
協議、智能程度（thinking）設定同模型目錄（連每個模型嘅
thinking control），你只需要將 API 地址改成第三方地址、填第三方
Key。官方供應商嘅 Key 永遠唔會被複製。咁模型設定入面就會出現
智能程度（reasoning_effort）選擇器，揀嘅等級會照樣送去第三方
endpoint。

已經建立咗嘅自訂供應商，可以喺佢嘅設定入面將「智能程度控制」
改為「等級（reasoning_effort）」或「預算」，效果一樣；官方供應商
嘅宣告由目錄維護，唔可以改。

## QwenPaw 託管 Qwen Code（模型派發＋安裝管理）

QwenPaw 可以託管 Qwen Code：模型喺 QwenPaw 度配置一次，Qwen Code 唔使再自己 `/auth` 或揀模型。例如 QwenPaw 自己用一個模型 plan／派工，Qwen Code 用另一個模型執行。

### 揀派發模型

1. 設定 → ACP → 開 `qwen_code` runner。
2. 「使用 QwenPaw 模型」下拉揀供應商／模型（只列 OpenAI 相容協議供應商，包括用官方範本建嘅第三方中轉；Anthropic／Gemini 協議供應商唔支援派發，要用 Qwen Code 自己嘅配置）。
3. 之後 ACP 委派啟動 Qwen Code 時，QwenPaw 會經進程環境變數注入 `OPENAI_API_KEY`／`OPENAI_BASE_URL`／`OPENAI_MODEL`（Responses 協議加 `OPENAI_WIRE_API=responses`），即刻可用。
4. API key 只經環境變數傳俾 Qwen Code 進程，唔會寫入 Qwen Code 設定檔、唔入 log、唔回顯 UI。清空下拉即回復用 Qwen Code 自己嘅登入／設定，行為同以前一樣。
5. 如果揀咗嘅供應商之後被刪走或者無 key，委派會直接報錯講明原因，唔會靜靜雞用返 Qwen Code 自己嘅登入。

### 安裝管理

- 同一個 drawer 會顯示 Qwen Code 安裝狀態（偵測 `qwen --version`，Windows `.cmd` shim 會自動用 `cmd /c`）。
- 未安裝時有「安裝 Qwen Code」按鈕，撳咗會先彈確認，確認後經後端執行官方 npm 安裝：`npm install -g @qwen-code/qwen-code@latest`（需要 Node.js 22+）。揀 npm 而唔係官方 standalone PowerShell 腳本，係因為唔想下載即執行遠端腳本；npm 會驗證套件完整性。
- 安裝失敗會顯示原因同手動命令。Windows 裝完如果 `qwen` 未搵到，通常係 PATH 未刷新，重新啟動 QwenPaw 即可。
- 注意：呢個係「安裝管理」，唔係將 Qwen Code 二進制打包入 QwenPaw 安裝包。源碼安裝嘅 QwenPaw 本身無安裝包可以塞二進制；用上面嘅一鍵 npm 安裝，效果一樣係喺 QwenPaw 入面完成，唔使自己開 terminal。

## 全域連接器／全域規範（分享範圍）

一項目一 agent 時，共用資源唔使逐個項目配：連接器同寫 code 規範都可以放全域層，再揀分享俾邊啲 agent。

### 全域連接器

1. 連接器頁頂「建立範圍」揀「全域共用」。
2. 揀分享範圍：「全部 agent」（預設，包括之後新建嘅 agent）或「指定 agent」勾選名單（例如 10 個項目只分享俾其中 8 個；新 agent 唔會自動加入名單，要返嚟勾）。
3. 之後照常用預置目錄或貼上片段連接，填 token。定義一次，分享名單入面嘅 agent 自動繼承可用，ACP 委派轉發都包含繼承嘅全域連接器。
4. 「全域連接器」清單可以改分享範圍、刪除（所有 agent 一齊失去），同埋逐個項目開關「本項目繼承」（opt-out）。
5. 優先級：本項目有同名連接器 > 本項目停用繼承 > 分享名單 > 全域定義。唔喺分享名單嘅 agent 完全唔繼承，清單會標示「未分享俾本項目」。
6. 全域 token 同本項目 token 一樣儲存同保護，唔回顯；委派轉發時會傳俾外部 agent（同之前一樣，可用 ACP 嘅「轉發連接器/MCP」開關停用）。

### 全域寫 code 規範

1. 連接器頁「全域寫 code 規範」編輯區寫一次，揀分享範圍，儲存。
2. 派發俾外部 code agent 時合併：全域規範在前、項目 `AGENTS.md` 在後，衝突以項目為準。唔喺分享名單嘅 agent 只用項目規範；全域留空即同以前一樣。
3. 長度上限：全域 16KB、項目 32KB，超出會截斷並註明。

## 共用記憶區

- Agent 用 `share_memory(content, agents=[...])` 工具將跨項目發現寫入共用區；唔填 agents 即分享俾全部 agent，填名單即只分享俾嗰啲。來源 agent 由系統記錄，唔可以冒充。
- Agent 用 `search_shared_memory` 讀取分享俾自己嘅筆記；開工前留意共用記憶已經寫入 coding-first 提示詞。
- 項目私有記憶唔會自動公開——必須 agent 明確用工具寫入，或者用戶喺連接器頁「共用記憶區」新增。
- 用戶 UI 可以睇晒筆記、來源、分享範圍，刪除任何筆記；agent 只能刪自己嘅。重複寫入同一內容會自動去重；唔做背景自動合併改寫，避免改錯意思。
- 筆記唔好寫 secret／token／密碼。
