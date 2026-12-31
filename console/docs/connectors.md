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
