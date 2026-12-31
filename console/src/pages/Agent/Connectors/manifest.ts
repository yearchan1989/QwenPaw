/**
 * Connector manifests — the paste-to-connect layer on top of MCP clients.
 *
 * A connector is just a recipe for creating one MCP client for the current
 * agent. Presets below and user-pasted JSON snippets share this manifest
 * shape; see docs/connectors.md for the authoring guide.
 *
 * Field values (tokens etc.) are substituted at connect time:
 *  - target "env:NAME"      -> env[NAME] = value
 *  - target "header:Name"   -> headers[Name] = value, with an optional
 *                              `prefix` (e.g. "Bearer ")
 *  - target "arg"           -> appended to args (e.g. a folder path)
 * Values are never rendered back after saving.
 */

export type ConnectorTransport = "stdio" | "streamable_http" | "sse";

export interface ConnectorField {
  key: string;
  /** Literal label, or an i18n key when `labelKey` is set (presets). */
  label: string;
  labelKey?: string;
  type: "password" | "text";
  target: string; // "env:NAME" | "header:Name" | "arg"
  prefix?: string;
  placeholder?: string;
  required?: boolean; // default true
}

export interface ConnectorManifest {
  id: string;
  name: string;
  description?: string;
  /** i18n key for the description (presets only). */
  descriptionKey?: string;
  transport: ConnectorTransport;
  command?: string;
  args?: string[];
  url?: string;
  headers?: Record<string, string>;
  env?: Record<string, string>;
  fields?: ConnectorField[];
}

/** MCP client payload accepted by useMCP().createClient / updateClient. */
export interface ConnectorClientData {
  name: string;
  description: string;
  enabled: boolean;
  transport: ConnectorTransport;
  command: string;
  args: string[];
  url: string;
  headers: Record<string, string>;
  env: Record<string, string>;
}

/** Connector-owned MCP clients carry this key prefix. */
export const CONNECTOR_KEY_PREFIX = "connector-";

export function connectorClientKey(manifestId: string): string {
  return `${CONNECTOR_KEY_PREFIX}${manifestId}`;
}

export function isConnectorClientKey(key: string): boolean {
  return key.startsWith(CONNECTOR_KEY_PREFIX);
}

const ID_PATTERN = /^[a-z0-9][a-z0-9_-]*$/i;
const TARGET_PATTERN =
  /^(env:[A-Za-z_][A-Za-z0-9_]*|header:[A-Za-z0-9-]+|arg)$/;
const TRANSPORTS: ConnectorTransport[] = ["stdio", "streamable_http", "sse"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function stringRecord(
  value: unknown,
  field: string,
): Record<string, string> | undefined {
  if (value === undefined) return undefined;
  if (!isRecord(value)) throw new Error(`"${field}" must be an object`);
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(value)) {
    if (typeof v !== "string") {
      throw new Error(`"${field}.${k}" must be a string`);
    }
    out[k] = v;
  }
  return out;
}

/**
 * Parse and validate a pasted connector snippet. Throws Error with a
 * human-readable reason on any problem; never echoes field values.
 */
export function parseConnectorManifest(text: string): ConnectorManifest {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new Error("not valid JSON");
  }
  if (!isRecord(raw)) throw new Error("snippet must be a JSON object");

  const id = raw.id;
  if (typeof id !== "string" || !ID_PATTERN.test(id)) {
    throw new Error('"id" must be letters, digits, "-" or "_"');
  }
  const name = raw.name;
  if (typeof name !== "string" || !name.trim()) {
    throw new Error('"name" is required');
  }
  const transport = raw.transport ?? "stdio";
  if (!TRANSPORTS.includes(transport as ConnectorTransport)) {
    throw new Error('"transport" must be "stdio", "streamable_http" or "sse"');
  }
  const command = raw.command;
  const url = raw.url;
  if (transport === "stdio") {
    if (typeof command !== "string" || !command.trim()) {
      throw new Error('"command" is required for stdio transport');
    }
  } else if (typeof url !== "string" || !/^https?:\/\//.test(url)) {
    throw new Error('"url" must be an http(s) URL for remote transport');
  }

  let args: string[] | undefined;
  if (raw.args !== undefined) {
    if (
      !Array.isArray(raw.args) ||
      !raw.args.every((a) => typeof a === "string")
    ) {
      throw new Error('"args" must be a list of strings');
    }
    args = [...raw.args];
  }

  let fields: ConnectorField[] | undefined;
  if (raw.fields !== undefined) {
    if (!Array.isArray(raw.fields)) {
      throw new Error('"fields" must be a list');
    }
    fields = raw.fields.map((entry, index) => {
      if (!isRecord(entry)) {
        throw new Error(`fields[${index}] must be an object`);
      }
      const { key, label, type, target, prefix, placeholder, required } = entry;
      if (typeof key !== "string" || !key) {
        throw new Error(`fields[${index}].key is required`);
      }
      if (typeof target !== "string" || !TARGET_PATTERN.test(target)) {
        throw new Error(
          `fields[${index}].target must be "env:NAME", "header:Name" or "arg"`,
        );
      }
      if (type !== undefined && type !== "password" && type !== "text") {
        throw new Error(`fields[${index}].type must be "password" or "text"`);
      }
      return {
        key,
        label: typeof label === "string" && label ? label : key,
        type: type === "text" ? "text" : "password",
        target,
        prefix: typeof prefix === "string" ? prefix : undefined,
        placeholder: typeof placeholder === "string" ? placeholder : undefined,
        required: required !== false,
      } satisfies ConnectorField;
    });
    const seen = new Set<string>();
    for (const field of fields) {
      if (seen.has(field.key)) {
        throw new Error(`duplicate field key "${field.key}"`);
      }
      seen.add(field.key);
    }
  }

  return {
    id,
    name: name.trim(),
    description:
      typeof raw.description === "string" ? raw.description : undefined,
    transport: transport as ConnectorTransport,
    command: typeof command === "string" ? command : undefined,
    args,
    url: typeof url === "string" ? url : undefined,
    headers: stringRecord(raw.headers, "headers"),
    env: stringRecord(raw.env, "env"),
    fields,
  };
}

/**
 * Build the MCP client payload for a manifest plus the values the user
 * filled in. Throws if a required field is empty.
 */
export function buildConnectorClientData(
  manifest: ConnectorManifest,
  values: Record<string, string>,
): ConnectorClientData {
  const env: Record<string, string> = { ...(manifest.env ?? {}) };
  const headers: Record<string, string> = { ...(manifest.headers ?? {}) };
  const args: string[] = [...(manifest.args ?? [])];

  for (const field of manifest.fields ?? []) {
    const value = (values[field.key] ?? "").trim();
    if (!value) {
      if (field.required !== false) {
        throw new Error(`"${field.label}" is required`);
      }
      continue;
    }
    const substituted = `${field.prefix ?? ""}${value}`;
    if (field.target === "arg") {
      args.push(value);
    } else if (field.target.startsWith("env:")) {
      env[field.target.slice("env:".length)] = substituted;
    } else {
      headers[field.target.slice("header:".length)] = substituted;
    }
  }

  return {
    name: manifest.name,
    description: manifest.description ?? "",
    enabled: true,
    transport: manifest.transport,
    command: manifest.transport === "stdio" ? manifest.command ?? "" : "",
    args: manifest.transport === "stdio" ? args : [],
    url: manifest.transport === "stdio" ? "" : manifest.url ?? "",
    headers: manifest.transport === "stdio" ? {} : headers,
    env: manifest.transport === "stdio" ? env : {},
  };
}

/**
 * Built-in preset connectors. Descriptions/labels are i18n keys under
 * "connectors.presets.*" / "connectors.fields.*".
 */
export const CONNECTOR_PRESETS: ConnectorManifest[] = [
  {
    id: "figma",
    name: "Figma",
    descriptionKey: "connectors.presets.figma",
    transport: "stdio",
    command: "npx",
    args: ["-y", "figma-developer-mcp", "--stdio"],
    fields: [
      {
        key: "token",
        label: "Figma personal access token",
        labelKey: "connectors.fields.figmaToken",
        type: "password",
        target: "env:FIGMA_API_KEY",
      },
    ],
  },
  {
    id: "github",
    name: "GitHub",
    descriptionKey: "connectors.presets.github",
    transport: "streamable_http",
    url: "https://api.githubcopilot.com/mcp/",
    fields: [
      {
        key: "token",
        label: "GitHub personal access token",
        labelKey: "connectors.fields.githubToken",
        type: "password",
        target: "header:Authorization",
        prefix: "Bearer ",
      },
    ],
  },
  {
    id: "filesystem",
    name: "Filesystem",
    descriptionKey: "connectors.presets.filesystem",
    transport: "stdio",
    command: "npx",
    args: ["-y", "@modelcontextprotocol/server-filesystem"],
    fields: [
      {
        key: "path",
        label: "Folder path",
        labelKey: "connectors.fields.folderPath",
        type: "text",
        target: "arg",
        placeholder: "C:\\Users\\you\\Documents",
      },
    ],
  },
  {
    id: "brave-search",
    name: "Brave Search",
    descriptionKey: "connectors.presets.braveSearch",
    transport: "stdio",
    command: "npx",
    args: ["-y", "@modelcontextprotocol/server-brave-search"],
    fields: [
      {
        key: "apiKey",
        label: "Brave Search API key",
        labelKey: "connectors.fields.braveApiKey",
        type: "password",
        target: "env:BRAVE_API_KEY",
      },
    ],
  },
];
