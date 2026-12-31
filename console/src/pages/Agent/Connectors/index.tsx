import { useMemo, useState } from "react";
import { Alert, Card, Empty, Input, Popconfirm, Switch, Tag } from "antd";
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
      return connectedKeys.has(key)
        ? await updateClient(key, data)
        : await createClient(key, data);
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
      </div>
    </div>
  );
}
