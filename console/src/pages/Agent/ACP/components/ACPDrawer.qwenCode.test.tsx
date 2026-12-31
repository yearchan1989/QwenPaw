import { render, screen, waitFor } from "@testing-library/react";
import { Form } from "@agentscope-ai/design";
import { describe, expect, it, vi } from "vitest";
import { ACPDrawer, qwenCodeModelOptions } from "./ACPDrawer";

vi.mock("@agentscope-ai/design", async () =>
  vi.importActual<typeof import("antd")>("antd"),
);
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
    i18n: { language: "en" },
  }),
}));
vi.mock("@/hooks/useAppMessage", () => ({
  useAppMessage: () => ({
    message: { success: vi.fn(), error: vi.fn() },
    modal: { confirm: vi.fn() },
  }),
}));
vi.mock("@/components/interaction/SettingsDrawer", () => ({
  SettingsDrawer: ({ children }: { children: React.ReactNode }) => (
    <div role="dialog">{children}</div>
  ),
}));
vi.mock("../../../../api", () => ({
  default: {
    listProviders: vi.fn().mockResolvedValue([
      {
        id: "relay",
        name: "Relay",
        chat_model: "OpenAIResponseModel",
        models: [{ id: "gpt-6.3-sol", name: "GPT 6.3 Sol" }],
        extra_models: [],
      },
      {
        id: "anthropic",
        name: "Anthropic",
        chat_model: "AnthropicChatModel",
        models: [{ id: "claude-x", name: "Claude X" }],
        extra_models: [],
      },
    ]),
    getQwenCodeStatus: vi.fn().mockResolvedValue({
      installed: false,
      version: "",
      command_path: "",
      node_version: "22.11.0",
      node_ok: true,
      manual_install_command: "npm install -g @qwen-code/qwen-code@latest",
      message: "not found",
    }),
    installQwenCode: vi.fn(),
  },
}));

function Fixture() {
  const [form] = Form.useForm();
  return (
    <ACPDrawer
      open
      activeKey="qwen_code"
      form={form}
      saving={false}
      onClose={vi.fn()}
      onSubmit={vi.fn().mockResolvedValue(true)}
      initialValues={{
        enabled: true,
        command: "qwen",
        args: [],
        env: {},
        trusted: true,
        tool_parse_mode: "call_detail",
      }}
    />
  );
}

describe("Qwen Code hosting in ACP drawer", () => {
  it("only offers OpenAI-compatible provider models", () => {
    const options = qwenCodeModelOptions([
      {
        id: "relay",
        name: "Relay",
        chat_model: "OpenAIChatModel",
        models: [{ id: "m1", name: "M1" }],
        extra_models: [{ id: "m1", name: "M1 dup" }],
      },
      {
        id: "anthropic",
        name: "Anthropic",
        chat_model: "AnthropicChatModel",
        models: [{ id: "c1", name: "C1" }],
        extra_models: [],
      },
    ] as never);
    expect(options).toEqual([
      {
        label: "Relay",
        options: [{ value: "relay::m1", label: "M1" }],
      },
    ]);
  });

  it("shows model dispatch and install status for qwen_code", async () => {
    render(<Fixture />);
    expect(screen.getByText("acp.qwenCodeModel")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText("acp.qwenCodeNotInstalled")).toBeInTheDocument(),
    );
    expect(
      screen.getByRole("button", { name: "acp.qwenCodeInstall" }),
    ).toBeInTheDocument();
  });
});
