import { describe, expect, it } from "vitest";
import {
  CONNECTOR_PRESETS,
  buildConnectorClientData,
  connectorClientKey,
  isConnectorClientKey,
  parseConnectorManifest,
} from "./manifest";

describe("parseConnectorManifest", () => {
  it("parses a stdio snippet with an env field", () => {
    const manifest = parseConnectorManifest(
      JSON.stringify({
        id: "figma",
        name: "Figma",
        transport: "stdio",
        command: "npx",
        args: ["-y", "figma-developer-mcp", "--stdio"],
        fields: [
          {
            key: "token",
            label: "Token",
            type: "password",
            target: "env:FIGMA_API_KEY",
          },
        ],
      }),
    );
    expect(manifest.id).toBe("figma");
    expect(manifest.fields?.[0].target).toBe("env:FIGMA_API_KEY");
  });

  it("defaults transport to stdio and field type to password", () => {
    const manifest = parseConnectorManifest(
      '{"id":"x","name":"X","command":"uvx","fields":[{"key":"k","target":"env:K"}]}',
    );
    expect(manifest.transport).toBe("stdio");
    expect(manifest.fields?.[0].type).toBe("password");
    expect(manifest.fields?.[0].label).toBe("k");
  });

  it.each([
    ["not json", "not valid JSON"],
    ['{"name":"X","command":"npx"}', '"id"'],
    ['{"id":"bad id!","name":"X","command":"npx"}', '"id"'],
    ['{"id":"x","command":"npx"}', '"name"'],
    ['{"id":"x","name":"X","transport":"carrier-pigeon"}', '"transport"'],
    ['{"id":"x","name":"X"}', '"command"'],
    ['{"id":"x","name":"X","transport":"sse","url":"ftp://x"}', '"url"'],
    ['{"id":"x","name":"X","command":"npx","args":[1]}', '"args"'],
    [
      '{"id":"x","name":"X","command":"npx","fields":[{"key":"k","target":"cookie:K"}]}',
      "target",
    ],
    [
      '{"id":"x","name":"X","command":"npx","fields":[{"key":"k","target":"env:K"},{"key":"k","target":"env:J"}]}',
      "duplicate",
    ],
  ])("rejects %s", (text, reason) => {
    expect(() => parseConnectorManifest(text)).toThrow(reason);
  });
});

describe("buildConnectorClientData", () => {
  it("substitutes env, header (with prefix) and arg fields", () => {
    const manifest = parseConnectorManifest(
      JSON.stringify({
        id: "demo",
        name: "Demo",
        transport: "stdio",
        command: "npx",
        args: ["-y", "demo-mcp"],
        env: { STATIC: "1" },
        fields: [
          { key: "token", label: "Token", target: "env:DEMO_TOKEN" },
          { key: "path", label: "Path", type: "text", target: "arg" },
        ],
      }),
    );
    const data = buildConnectorClientData(manifest, {
      token: "secret-value",
      path: "C:\\data",
    });
    expect(data.env).toEqual({ STATIC: "1", DEMO_TOKEN: "secret-value" });
    expect(data.args).toEqual(["-y", "demo-mcp", "C:\\data"]);
    expect(data.enabled).toBe(true);
    expect(data.url).toBe("");
  });

  it("builds a remote client with a Bearer header and no env/command", () => {
    const github = CONNECTOR_PRESETS.find((p) => p.id === "github")!;
    const data = buildConnectorClientData(github, { token: "ghp_x" });
    expect(data.transport).toBe("streamable_http");
    expect(data.url).toBe("https://api.githubcopilot.com/mcp/");
    expect(data.headers).toEqual({ Authorization: "Bearer ghp_x" });
    expect(data.command).toBe("");
    expect(data.env).toEqual({});
  });

  it("throws on a missing required field and skips empty optional ones", () => {
    const figma = CONNECTOR_PRESETS.find((p) => p.id === "figma")!;
    expect(() => buildConnectorClientData(figma, {})).toThrow("required");

    const manifest = parseConnectorManifest(
      '{"id":"x","name":"X","command":"npx","fields":[{"key":"k","label":"K","target":"env:K","required":false}]}',
    );
    expect(buildConnectorClientData(manifest, {}).env).toEqual({});
  });
});

describe("connector keys and presets", () => {
  it("prefixes client keys", () => {
    expect(connectorClientKey("figma")).toBe("connector-figma");
    expect(isConnectorClientKey("connector-figma")).toBe(true);
    expect(isConnectorClientKey("figma")).toBe(false);
  });

  it("every preset round-trips through the snippet parser", () => {
    for (const preset of CONNECTOR_PRESETS) {
      const { descriptionKey, ...rest } = preset;
      void descriptionKey;
      const parsed = parseConnectorManifest(
        JSON.stringify({
          ...rest,
          fields: rest.fields?.map(({ labelKey, ...field }) => {
            void labelKey;
            return field;
          }),
        }),
      );
      expect(parsed.id).toBe(preset.id);
    }
  });
});
