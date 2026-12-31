import { request } from "../request";
import type {
  GlobalConnectorList,
  GlobalStandards,
  GlobalConnectorClientData,
  ShareScope,
  SharedMemoryNote,
} from "../types";

export const globalResourcesApi = {
  listGlobalConnectors: () =>
    request<GlobalConnectorList>("/config/global/connectors"),

  createGlobalConnector: (
    key: string,
    client: GlobalConnectorClientData,
    share: ShareScope,
  ) =>
    request<GlobalConnectorList>(
      `/config/global/connectors/${encodeURIComponent(key)}`,
      {
        method: "POST",
        body: JSON.stringify({ client, share }),
      },
    ),

  updateGlobalConnector: (
    key: string,
    client: GlobalConnectorClientData,
    share?: ShareScope,
  ) =>
    request<GlobalConnectorList>(
      `/config/global/connectors/${encodeURIComponent(key)}`,
      {
        method: "PUT",
        body: JSON.stringify({ client, share }),
      },
    ),

  updateGlobalConnectorShare: (key: string, share: ShareScope) =>
    request<GlobalConnectorList>(
      `/config/global/connectors/${encodeURIComponent(key)}/share`,
      {
        method: "PATCH",
        body: JSON.stringify(share),
      },
    ),

  deleteGlobalConnector: (key: string) =>
    request<GlobalConnectorList>(
      `/config/global/connectors/${encodeURIComponent(key)}`,
      { method: "DELETE" },
    ),

  setGlobalConnectorOptOut: (name: string, optedOut: boolean) =>
    request<GlobalConnectorList>("/config/global/connectors/opt-out", {
      method: "PATCH",
      body: JSON.stringify({ name, opted_out: optedOut }),
    }),

  getGlobalStandards: () =>
    request<GlobalStandards>("/config/global/standards"),

  listSharedMemory: () =>
    request<{ notes: SharedMemoryNote[] }>("/config/global/shared-memory"),

  createSharedMemory: (content: string, share: ShareScope) =>
    request<{ note: SharedMemoryNote }>("/config/global/shared-memory", {
      method: "POST",
      body: JSON.stringify({ content, share }),
    }),

  updateSharedMemoryShare: (noteId: string, share: ShareScope) =>
    request<{ note: SharedMemoryNote }>(
      `/config/global/shared-memory/${encodeURIComponent(noteId)}/share`,
      { method: "PATCH", body: JSON.stringify(share) },
    ),

  deleteSharedMemory: (noteId: string) =>
    request<{ deleted: string }>(
      `/config/global/shared-memory/${encodeURIComponent(noteId)}`,
      { method: "DELETE" },
    ),

  updateGlobalStandards: (body: GlobalStandards) =>
    request<GlobalStandards>("/config/global/standards", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};
