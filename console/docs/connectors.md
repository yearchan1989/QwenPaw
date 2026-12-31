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
