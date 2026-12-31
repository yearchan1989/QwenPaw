import { useEffect, useState } from "react";
import { Button, Form, Input, Modal, Select } from "@agentscope-ai/design";
import api from "../../../../../api";
import { useTranslation } from "react-i18next";
import { useAppMessage } from "../../../../../hooks/useAppMessage";
import styles from "../../index.module.less";
import type { ProviderInfo } from "../../../../../api/types/provider";

interface CustomProviderModalProps {
  open: boolean;
  onClose: () => void;
  onSaved: () => void | Promise<void>;
  /**
   * Built-in providers offered as copy templates. Choosing one copies its
   * protocol, thinking declarations and model catalog; the endpoint and
   * key still come from this form.
   */
  templateProviders?: ProviderInfo[];
}

const CUSTOM_CHAT_MODELS = [
  "OpenAIChatModel",
  "OpenAIResponseModel",
  "AnthropicChatModel",
];

export function CustomProviderModal({
  open,
  onClose,
  onSaved,
  templateProviders = [],
}: CustomProviderModalProps) {
  const { t } = useTranslation();
  const { message } = useAppMessage();
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();
  const templateId = Form.useWatch("template_provider_id", form);
  const selectedTemplate = templateProviders.find(
    (provider) => provider.id === templateId,
  );

  const handleTemplateChange = (value?: string) => {
    const template = templateProviders.find(
      (provider) => provider.id === value,
    );
    if (!template) return;
    const updates: Record<string, string> = {};
    if (CUSTOM_CHAT_MODELS.includes(template.chat_model)) {
      updates.chat_model = template.chat_model;
    }
    // Pre-fill the official endpoint so the user only has to overwrite it
    // with the relay address; never clobber an endpoint they typed, unless
    // it is still a previously pre-filled template URL.
    const currentUrl = form.getFieldValue("default_base_url")?.trim();
    const wasTemplateUrl = templateProviders.some(
      (provider) => provider.base_url === currentUrl,
    );
    if (template.base_url && (!currentUrl || wasTemplateUrl)) {
      updates.default_base_url = template.base_url;
    }
    form.setFieldsValue(updates);
  };

  useEffect(() => {
    if (!open) return;
    setSaving(false);
    form.resetFields();
  }, [form, open]);

  const handleSave = async () => {
    try {
      setSaving(true);
      const values = await form.validateFields();
      const providerName = values.name.trim();
      await api.createCustomProvider({
        id: values.id.trim(),
        name: providerName,
        default_base_url: values.default_base_url.trim(),
        api_key: values.api_key?.trim() || "",
        chat_model: values.chat_model || "OpenAIChatModel",
        ...(values.template_provider_id
          ? { template_provider_id: values.template_provider_id }
          : {}),
      });
      await onSaved();
      message.success(t("models.configurationSaved", { name: providerName }));
      onClose();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) {
        return;
      }
      const errorMessage =
        error instanceof Error
          ? error.message
          : t("models.providerCreateFailed");
      message.error(errorMessage);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      title={t("models.addProviderTitle")}
      open={open}
      onCancel={onClose}
      width={720}
      className={styles.modelManageModal}
      footer={
        <div className={styles.modalActionRow}>
          <Button disabled={saving} onClick={onClose}>
            {t("models.cancel")}
          </Button>
          <Button type="primary" loading={saving} onClick={handleSave}>
            {t("models.save")}
          </Button>
        </div>
      }
      destroyOnHidden
    >
      <Form
        form={form}
        layout="vertical"
        style={{ marginTop: 16 }}
        initialValues={{ chat_model: "OpenAIChatModel" }}
      >
        {templateProviders.length > 0 && (
          <Form.Item
            name="template_provider_id"
            label={t("models.templateProviderLabel")}
            extra={
              selectedTemplate
                ? t("models.templateProviderSelectedHint", {
                    name: selectedTemplate.name,
                    count:
                      selectedTemplate.models.length +
                      selectedTemplate.extra_models.length,
                  })
                : t("models.templateProviderHint")
            }
          >
            <Select
              allowClear
              placeholder={t("models.templateProviderNone")}
              onChange={handleTemplateChange}
              options={templateProviders.map((provider) => ({
                value: provider.id,
                label: `${provider.name} (${provider.id})`,
              }))}
            />
          </Form.Item>
        )}

        <Form.Item
          name="id"
          label={t("models.providerIdLabel")}
          extra={t("models.providerIdHint")}
          rules={[
            { required: true, message: t("models.providerIdLabel") },
            {
              pattern: /^[a-z][a-z0-9_-]{0,63}$/,
              message: t("models.providerIdHint"),
            },
          ]}
        >
          <Input placeholder={t("models.providerIdPlaceholder")} />
        </Form.Item>

        <Form.Item
          name="name"
          label={t("models.providerNameLabel")}
          rules={[{ required: true, message: t("models.providerNameLabel") }]}
        >
          <Input placeholder={t("models.providerNamePlaceholder")} />
        </Form.Item>

        <Form.Item
          name="default_base_url"
          label={t("models.defaultBaseUrlLabel")}
          rules={[
            {
              required: true,
              message: t("models.pleaseEnterBaseURL"),
            },
            {
              validator: (_: unknown, value?: string) => {
                if (!value?.trim()) return Promise.resolve();
                try {
                  const url = new URL(value.trim());
                  if (!["http:", "https:"].includes(url.protocol)) {
                    throw new Error();
                  }
                  return Promise.resolve();
                } catch {
                  return Promise.reject(
                    new Error(t("models.pleaseEnterValidURL")),
                  );
                }
              },
            },
          ]}
        >
          <Input placeholder={t("models.defaultBaseUrlPlaceholder")} />
        </Form.Item>

        <Form.Item name="api_key" label={t("models.apiKey")}>
          <Input.Password placeholder={t("models.enterApiKeyOptional")} />
        </Form.Item>

        <Form.Item
          name="chat_model"
          label={t("models.protocol")}
          rules={[
            {
              required: true,
              message: t("models.selectProtocol"),
            },
          ]}
          extra={t("models.protocolHint")}
        >
          <Select
            options={[
              {
                value: "OpenAIChatModel",
                label: t("models.protocolOpenAI"),
              },
              {
                value: "OpenAIResponseModel",
                label: t("models.protocolOpenAIResponse"),
              },
              {
                value: "AnthropicChatModel",
                label: t("models.protocolAnthropic"),
              },
            ]}
          />
        </Form.Item>
      </Form>
    </Modal>
  );
}
