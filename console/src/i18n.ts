import { createInstance, type BackendModule, type ReadCallback } from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";

type LocaleResource = Record<string, unknown>;

export const localeLoaders = {
  en: () => Promise.resolve(en),
  ru: () => import("./locales/ru.json").then((module) => module.default),
  zh: () => import("./locales/zh.json").then((module) => module.default),
  "zh-TW": () =>
    import("./locales/zh-TW.json").then((module) => module.default),
  ja: () => import("./locales/ja.json").then((module) => module.default),
  "pt-BR": () =>
    import("./locales/pt-BR.json").then((module) => module.default),
  id: () => import("./locales/id.json").then((module) => module.default),
  vi: () => import("./locales/vi.json").then((module) => module.default),
} as const satisfies Record<string, () => Promise<LocaleResource>>;

type SupportedLanguage = keyof typeof localeLoaders;

const localeCache = new Map<SupportedLanguage, Promise<LocaleResource>>([
  ["en", Promise.resolve(en)],
]);

export function resolveSupportedLanguage(language: string): SupportedLanguage {
  const normalized = language.toLowerCase().replace(/_/g, "-");
  const exact = (Object.keys(localeLoaders) as SupportedLanguage[]).find(
    (locale) => locale.toLowerCase() === normalized,
  );
  if (exact) return exact;

  // Chinese needs script/region awareness: prefix matching alone would
  // collapse zh-TW/zh-HK/zh-Hant into Simplified "zh".
  const parts = normalized.split("-");
  if (parts[0] === "zh") {
    return parts.some((part) => ["tw", "hk", "mo", "hant"].includes(part))
      ? "zh-TW"
      : "zh";
  }

  const prefix = parts[0];
  const byPrefix = (Object.keys(localeLoaders) as SupportedLanguage[]).find(
    (locale) => locale.toLowerCase().split("-")[0] === prefix,
  );
  return byPrefix ?? "en";
}

export function loadLocale(language: string): Promise<LocaleResource> {
  const locale = resolveSupportedLanguage(language);
  const cached = localeCache.get(locale);
  if (cached) return cached;

  const loading = localeLoaders[locale]().catch((error: unknown) => {
    localeCache.delete(locale);
    throw error;
  });
  localeCache.set(locale, loading);
  return loading;
}

const localeBackend: BackendModule = {
  type: "backend",
  init: () => undefined,
  read: (language: string, _namespace: string, callback: ReadCallback) => {
    void loadLocale(language)
      .then((resource) => callback(null, resource))
      .catch((error: unknown) => {
        // English is bundled, so a failed optional locale must not prevent
        // the console from starting, but the degradation must be visible.
        console.error(
          `Failed to load locale "${language}", falling back:`,
          error,
        );
        callback(null, en);
      });
  },
};

const initialLanguage =
  localStorage.getItem("language") || navigator.language || "en";
const localeCodes = Object.keys(localeLoaders) as SupportedLanguage[];

const i18n = createInstance();

// Normalize every language switch through resolveSupportedLanguage:
// i18next's own matching (nonExplicitSupportedLngs) reduces zh-TW to zh,
// which would silently serve Simplified Chinese to Traditional users.
const originalChangeLanguage = i18n.changeLanguage.bind(i18n);
i18n.changeLanguage = (language, callback) =>
  originalChangeLanguage(
    language ? resolveSupportedLanguage(language) : language,
    callback,
  );

export const i18nReady = i18n
  .use(localeBackend)
  .use(initReactI18next)
  .init({
    lng: resolveSupportedLanguage(initialLanguage),
    fallbackLng: "en",
    supportedLngs: localeCodes,
    nonExplicitSupportedLngs: false,
    partialBundledLanguages: true,
    interpolation: {
      escapeValue: false,
    },
  });

export default i18n;
