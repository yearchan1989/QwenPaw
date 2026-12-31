import type { MCPClientInfo } from "./mcp";

export interface ShareScope {
  mode: "all" | "agents";
  agents: string[];
}

export type GlobalConnectorState =
  | "inherited"
  | "opted_out"
  | "not_shared"
  | "overridden";

export interface GlobalConnector {
  info: MCPClientInfo;
  share: ShareScope;
  state: GlobalConnectorState;
}

export interface GlobalConnectorList {
  agent_id: string;
  connectors: GlobalConnector[];
}

export interface GlobalStandards {
  content: string;
  share: ShareScope;
}

export interface GlobalConnectorClientData {
  name: string;
  description?: string;
  enabled?: boolean;
  transport?: "stdio" | "streamable_http" | "sse";
  url?: string;
  headers?: Record<string, string>;
  command?: string;
  args?: string[];
  env?: Record<string, string>;
}

export interface SharedMemoryNote {
  id: string;
  content: string;
  source_agent: string;
  created_at: string;
  share: ShareScope;
}
