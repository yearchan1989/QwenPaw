import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Card,
  Empty,
  Input,
  Popconfirm,
  Radio,
  Segmented,
  Select,
  Switch,
  Tag,
} from "antd";
import api from "../../../api";
import { useAgentStore } from "../../../stores/agentStore";
import type {
  GlobalConnector,
  ShareScope,
  SharedMemoryNote,
} from "../../../api/types";
import { Button } from "@agentscope-ai/design";
import { Plug, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { useAppMessage } from "@/hooks/useAppMessage";
import type { MCPClientInfo } from "../../../api/types";
import { useMCP } from "../MCP/useMCP";
import {
  CONNECTOR_PRESETS,
  buildConnectorClientData,
  connectorClientKey,
  isConnectorClientKey,
  parseConnectorManifest,
  type ConnectorField,
  type ConnectorManifest,
} from "./manifest";
import styles from "./index.module.less";

const STATUS_COLORS: Record<string, string> = {
  active: "green",
  connecting: "blue",
  failed: "red",
  inactive: "default",
  disabled: "default",
};

function fieldLabel(field: ConnectorField, t: (key: string) => string): string {
  return field.labelKey ? t(field.labelKey) : field.label;
}

interface ManifestFormProps {
  manifest: ConnectorManifest;
  alreadyConnected: boolean;
  busy: boolean;
  onConnect: (
    manifest: ConnectorManifest,
    values: Record<string, string>,
  ) => Promise<boolean>;
}

function ManifestForm({
  manifest,
  alreadyConnected,
  busy,
  onConnect,
}: ManifestFormProps) {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const [values, setValues] = useState<Record<string, string>>({});

  const submit = async () => {
    for (const field of manifest.fields ?? []) {
      if (field.required !== false && !(values[field.key] ?? "").trim()) {
        message.error(
          t("connectors.fieldRequired", {
            label: fieldLabel(field, t),
          }),
        );
        return;
      }
    }
    const ok = await onConnect(manifest, values);
    if (ok) setValues({}); // never keep secrets in the form after saving
  };

  return (
    <div className={styles.form}>
      {(manifest.fields ?? []).map((field) => (
        <label key={field.key} className={styles.field}>
          <span>{fieldLabel(field, t)}</span>
          {field.type === "password" ? (
            <Input.Password
              autoComplete="off"
              value={values[field.key] ?? ""}
              placeholder={field.placeholder}
              onChange={(e) =>
                setValues((prev) => ({ ...prev, [field.key]: e.target.value }))
              }
            />
          ) : (
            <Input
              autoComplete="off"
              value={values[field.key] ?? ""}
              placeholder={field.placeholder}
              onChange={(e) =>
                setValues((prev) => ({ ...prev, [field.key]: e.target.value }))
              }
            />
          )}
        </label>
      ))}
      {alreadyConnected && (
        <p className={styles.hint}>{t("connectors.alreadyConnected")}</p>
      )}
      <Button type="primary" loading={busy} onClick={() => void submit()}>
        {alreadyConnected ? t("connectors.reconnect") : t("connectors.connect")}
      </Button>
    </div>
  );
}

function ShareScopePicker({
  value,
  onChange,
}: {
  value: ShareScope;
  onChange: (value: ShareScope) => void;
}) {
  const { t } = useTranslation();
  const agents = useAgentStore((state) => state.agents);
  return (
    <div className={styles.form}>
      <Radio.Group
        value={value.mode}
        onChange={(e) =>
          onChange({ mode: e.target.value, agents: value.agents })
        }
      >
        <Radio value="all">{t("connectors.shareAll")}</Radio>
        <Radio value="agents">{t("connectors.shareAgents")}</Radio>
      </Radio.Group>
      {value.mode === "agents" && (
        <Select
          mode="multiple"
          value={value.agents}
          placeholder={t("connectors.shareAgentsPlaceholder")}
          options={agents.map((agent) => ({
            value: agent.id,
            label: agent.name || agent.id,
          }))}
          onChange={(agents) => onChange({ mode: "agents", agents })}
        />
      )}
      <p className={styles.hint}>{t("connectors.shareHint")}</p>
    </div>
  );
}

function GlobalConnectorCard({
  connector,
  onChanged,
}: {
  connector: GlobalConnector;
  onChanged: () => void;
}) {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const [share, setShare] = useState<ShareScope>(connector.share);
  const [busy, setBusy] = useState(false);
  useEffect(() => setShare(connector.share), [connector.share]);

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action();
      onChanged();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title={
        <span className={styles.cardTitle}>
          <Plug size={16} /> {connector.info.name}
        </span>
      }
      extra={
        <Tag color={connector.state === "inherited" ? "green" : "default"}>
          {t(`connectors.globalState.${connector.state}`)}
        </Tag>
      }
    >
      <p className={styles.hint}>
        {connector.info.transport === "stdio"
          ? connector.info.command
          : connector.info.url}
      </p>
      <ShareScopePicker value={share} onChange={setShare} />
      <div className={styles.row}>
        <Button
          loading={busy}
          onClick={() =>
            void run(() =>
              api.updateGlobalConnectorShare(connector.info.key, share),
            )
          }
        >
          {t("connectors.saveShare")}
        </Button>
        {(connector.state === "inherited" ||
          connector.state === "opted_out") && (
          <span>
            {t("connectors.inheritToggle")}{" "}
            <Switch
              checked={connector.state === "inherited"}
              loading={busy}
              onChange={(checked) =>
                void run(() =>
                  api.setGlobalConnectorOptOut(connector.info.key, !checked),
                )
              }
            />
          </span>
        )}
        <Popconfirm
          title={t("connectors.removeGlobalConfirm", {
            name: connector.info.name,
          })}
          onConfirm={() =>
            void run(() => api.deleteGlobalConnector(connector.info.key))
          }
        >
          <Button icon={<Trash2 size={14} />}>{t("connectors.remove")}</Button>
        </Popconfirm>
      </div>
    </Card>
  );
}

function GlobalStandardsSection() {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const [content, setContent] = useState("");
  const [share, setShare] = useState<ShareScope>({ mode: "all", agents: [] });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .getGlobalStandards()
      .then((data) => {
        setContent(data.content || "");
        setShare(data.share);
      })
      .catch(() => undefined);
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      await api.updateGlobalStandards({ content, share });
      message.success(t("connectors.standardsSaved"));
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section>
      <h2>{t("connectors.globalStandards")}</h2>
      <p className={styles.hint}>{t("connectors.globalStandardsHint")}</p>
      <Input.TextArea
        rows={10}
        value={content}
        placeholder={t("connectors.globalStandardsPlaceholder")}
        onChange={(e) => setContent(e.target.value)}
        className={styles.snippet}
      />
      <ShareScopePicker value={share} onChange={setShare} />
      <div className={styles.actions}>
        <Button type="primary" loading={saving} onClick={() => void save()}>
          {t("common.save")}
        </Button>
      </div>
    </section>
  );
}

function SharedMemorySection() {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const [notes, setNotes] = useState<SharedMemoryNote[]>([]);
  const [draft, setDraft] = useState("");
  const [share, setShare] = useState<ShareScope>({ mode: "all", agents: [] });
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const data = await api.listSharedMemory();
      setNotes(data.notes || []);
    } catch {
      // Shared memory unavailable; rest of page still works.
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action();
      await refresh();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h2>{t("connectors.sharedMemory")}</h2>
      <p className={styles.hint}>{t("connectors.sharedMemoryHint")}</p>
      <Input.TextArea
        rows={3}
        value={draft}
        placeholder={t("connectors.sharedMemoryPlaceholder")}
        onChange={(e) => setDraft(e.target.value)}
        className={styles.snippet}
      />
      <ShareScopePicker value={share} onChange={setShare} />
      <div className={styles.actions}>
        <Button
          type="primary"
          loading={busy}
          disabled={!draft.trim()}
          onClick={() =>
            void run(async () => {
              await api.createSharedMemory(draft.trim(), share);
              setDraft("");
            })
          }
        >
          {t("connectors.sharedMemoryAdd")}
        </Button>
      </div>
      {notes.length === 0 ? (
        <Empty description={t("connectors.sharedMemoryEmpty")} />
      ) : (
        <div className={styles.grid}>
          {notes.map((note) => (
            <Card
              key={note.id}
              title={note.source_agent}
              extra={
                <Tag>
                  {note.share.mode === "all"
                    ? t("connectors.shareAll")
                    : note.share.agents.join(", ")}
                </Tag>
              }
            >
              <p className={styles.description}>{note.content}</p>
              <p className={styles.hint}>{note.created_at}</p>
              <div className={styles.row}>
                <Popconfirm
                  title={t("connectors.sharedMemoryDeleteConfirm")}
                  onConfirm={() =>
                    void run(() => api.deleteSharedMemory(note.id))
                  }
                >
                  <Button icon={<Trash2 size={14} />}>
                    {t("connectors.remove")}
                  </Button>
                </Popconfirm>
              </div>
            </Card>
          ))}
        </div>
      )}
    </section>
  );
}

export default function ConnectorsPage() {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const {
    clients,
    loading,
    error,
    ready,
    createClient,
    updateClient,
    toggleEnabled,
    deleteClient,
    refreshClients,
  } = useMCP();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [snippet, setSnippet] = useState("");
  const [snippetManifest, setSnippetManifest] =
    useState<ConnectorManifest | null>(null);
  const [snippetError, setSnippetError] = useState<string | null>(null);
  const [scope, setScope] = useState<"agent" | "global">("agent");
  const [share, setShare] = useState<ShareScope>({
    mode: "all",
    agents: [],
  });
  const [globalConnectors, setGlobalConnectors] = useState<GlobalConnector[]>(
    [],
  );

  const refreshGlobal = useCallback(async () => {
    try {
      const data = await api.listGlobalConnectors();
      setGlobalConnectors(data.connectors || []);
    } catch {
      // Global layer unavailable; agent-scope connectors still work.
    }
  }, []);

  useEffect(() => {
    void refreshGlobal();
  }, [refreshGlobal]);

  const connected = useMemo(
    () => clients.filter((client) => isConnectorClientKey(client.key)),
    [clients],
  );
  const connectedKeys = useMemo(
    () => new Set(connected.map((client) => client.key)),
    [connected],
  );

  const connect = async (
    manifest: ConnectorManifest,
    values: Record<string, string>,
  ): Promise<boolean> => {
    let data;
    try {
      data = buildConnectorClientData(manifest, values);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
      return false;
    }
    const key = connectorClientKey(manifest.id);
    setBusyId(manifest.id);
    try {
      if (scope === "global") {
        const exists = globalConnectors.some((item) => item.info.key === key);
        if (exists) {
          await api.updateGlobalConnector(key, data, share);
        } else {
          await api.createGlobalConnector(key, data, share);
        }
        await refreshGlobal();
        await refreshClients();
        return true;
      }
      return connectedKeys.has(key)
        ? await updateClient(key, data)
        : await createClient(key, data);
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
      return false;
    } finally {
      setBusyId(null);
    }
  };

  const parseSnippet = () => {
    setSnippetError(null);
    setSnippetManifest(null);
    try {
      setSnippetManifest(parseConnectorManifest(snippet));
    } catch (err) {
      setSnippetError(
        t("connectors.invalidSnippet", {
          reason: err instanceof Error ? err.message : String(err),
        }),
      );
    }
  };

  const statusTag = (client: MCPClientInfo) => {
    const status = client.enabled
      ? client.connection_status ?? "inactive"
      : "disabled";
    return (
      <Tag color={STATUS_COLORS[status] ?? "default"}>
        {t(`connectors.status.${status}`, { defaultValue: status })}
      </Tag>
    );
  };

  return (
    <div className={styles.page}>
      <PageHeader current={t("connectors.title")} />
      <div className={styles.body}>
        <p className={styles.subtitle}>{t("connectors.subtitle")}</p>
        <section>
          <h2>{t("connectors.scopeTitle")}</h2>
          <Segmented
            value={scope}
            onChange={(value) => setScope(value as "agent" | "global")}
            options={[
              { label: t("connectors.scopeAgent"), value: "agent" },
              { label: t("connectors.scopeGlobal"), value: "global" },
            ]}
          />
          <p className={styles.hint}>
            {scope === "global"
              ? t("connectors.scopeGlobalHint")
              : t("connectors.scopeAgentHint")}
          </p>
          {scope === "global" && (
            <ShareScopePicker value={share} onChange={setShare} />
          )}
        </section>
        {error && (
          <Alert
            type="error"
            showIcon
            message={error}
            action={
              <Button onClick={() => void refreshClients()}>
                {t("common.retry")}
              </Button>
            }
          />
        )}

        <section>
          <h2>{t("connectors.catalog")}</h2>
          <div className={styles.grid}>
            {CONNECTOR_PRESETS.map((preset) => (
              <Card key={preset.id} title={preset.name}>
                <p className={styles.description}>
                  {preset.descriptionKey
                    ? t(preset.descriptionKey)
                    : preset.description}
                </p>
                <ManifestForm
                  manifest={preset}
                  alreadyConnected={connectedKeys.has(
                    connectorClientKey(preset.id),
                  )}
                  busy={busyId === preset.id}
                  onConnect={connect}
                />
              </Card>
            ))}
          </div>
        </section>

        <section>
          <h2>{t("connectors.pasteTitle")}</h2>
          <p className={styles.hint}>{t("connectors.pasteHint")}</p>
          <Input.TextArea
            rows={8}
            value={snippet}
            placeholder={t("connectors.pastePlaceholder")}
            onChange={(e) => setSnippet(e.target.value)}
            className={styles.snippet}
          />
          <div className={styles.actions}>
            <Button onClick={parseSnippet}>{t("connectors.parse")}</Button>
          </div>
          {snippetError && (
            <Alert type="error" showIcon message={snippetError} />
          )}
          {snippetManifest && (
            <Card title={snippetManifest.name} className={styles.snippetCard}>
              {snippetManifest.description && (
                <p className={styles.description}>
                  {snippetManifest.description}
                </p>
              )}
              <ManifestForm
                manifest={snippetManifest}
                alreadyConnected={connectedKeys.has(
                  connectorClientKey(snippetManifest.id),
                )}
                busy={busyId === snippetManifest.id}
                onConnect={connect}
              />
            </Card>
          )}
        </section>

        <section>
          <h2>{t("connectors.connected")}</h2>
          {!ready || loading ? (
            <p>{t("common.loading")}</p>
          ) : connected.length === 0 ? (
            <Empty description={t("connectors.connectedEmpty")} />
          ) : (
            <div className={styles.grid}>
              {connected.map((client) => (
                <Card
                  key={client.key}
                  title={
                    <span className={styles.cardTitle}>
                      <Plug size={16} /> {client.name}
                    </span>
                  }
                  extra={statusTag(client)}
                >
                  {client.description && (
                    <p className={styles.description}>{client.description}</p>
                  )}
                  <p className={styles.hint}>
                    {client.transport === "stdio" ? client.command : client.url}
                  </p>
                  {client.connection_error && (
                    <Alert
                      type="error"
                      showIcon
                      message={client.connection_error}
                    />
                  )}
                  <div className={styles.row}>
                    <Switch
                      checked={client.enabled}
                      onChange={() => void toggleEnabled(client)}
                    />
                    <Popconfirm
                      title={t("connectors.removeConfirm", {
                        name: client.name,
                      })}
                      onConfirm={() => void deleteClient(client)}
                    >
                      <Button icon={<Trash2 size={14} />}>
                        {t("connectors.remove")}
                      </Button>
                    </Popconfirm>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </section>

        <section>
          <h2>{t("connectors.globalList")}</h2>
          <p className={styles.hint}>{t("connectors.globalListHint")}</p>
          {globalConnectors.length === 0 ? (
            <Empty description={t("connectors.globalEmpty")} />
          ) : (
            <div className={styles.grid}>
              {globalConnectors.map((connector) => (
                <GlobalConnectorCard
                  key={connector.info.key}
                  connector={connector}
                  onChanged={() => {
                    void refreshGlobal();
                    void refreshClients();
                  }}
                />
              ))}
            </div>
          )}
        </section>

        <GlobalStandardsSection />

        <SharedMemorySection />
      </div>
    </div>
  );
}
