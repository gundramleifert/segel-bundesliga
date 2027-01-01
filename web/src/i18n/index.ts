/** i18next setup: English is the source language, German the second locale.
 *
 * Namespaces mirror the pages that use them (`site`, `events`, `standings`, `club`, …)
 * plus `common` for anything shared (nav, status labels, boat colours, crew roles).
 * **Only the reader's language is loaded, and only what the page needs** (REVIEW_2027-01
 * F.7): each `locales/<lang>/<ns>.json` is a chunk of its own, fetched through the glob
 * below. `CORE` is loaded before the first render (`main.tsx` waits for `i18nReady`, so no
 * page ever shows a key); every other namespace — the office's, my space's, the legal
 * texts — is fetched by the first `useTranslation` that names it, which suspends until it
 * is there (`PageSuspense`). A namespace reached through `i18n.t` with an `ns:` prefix outside a
 * component must be in `CORE` (`tests/test_i18n_core.ts`).
 *
 * German falls back to nothing: `check-i18n.mjs` holds every language to the English
 * keys, so a German reader never needs the English files. Any other browser language
 * reads English.
 *
 * Messages are ICU MessageFormat (`i18next-icu`): `{name}` for a value, and plurals in one
 * key — `{count, plural, one {# event} other {# events}}` — instead of i18next's `{{name}}`
 * and `_one`/`_other` keys. `scripts/check-i18n.mjs` parses every message, because a
 * message that does not parse is otherwise shown raw, braces and all, without an error.
 *
 * The detected/stored language persists in `localStorage` under `sbl.language`; without a
 * stored preference, the browser's language decides, and English is the fallback.
 */
import i18n, { type BackendModule } from "i18next";
import ICU from "i18next-icu";
import LanguageDetector from "i18next-browser-languagedetector";
import { initReactI18next } from "react-i18next";

export const SUPPORTED_LANGUAGES = ["en", "de"] as const;
export type SupportedLanguage = (typeof SUPPORTED_LANGUAGES)[number];

/** Loaded before the first render: what the public pages, the frame and the error texts
 *  use. The rest comes with the page that asks for it. */
export const CORE = [
  "common",
  "site",
  "events",
  "standings",
  "clubs",
  "club",
  "sailor",
  "matchday",
  "errors",
  "help",
] as const;

const FILES = import.meta.glob<Record<string, unknown>>("./locales/*/*.json", { import: "default" });

/** One namespace of one language, from its own chunk. */
const chunks: BackendModule = {
  type: "backend",
  init() {},
  read(language, namespace, callback) {
    const load = FILES[`./locales/${language}/${namespace}.json`];
    if (!load) {
      callback(null, {});
      return;
    }
    load().then(
      (messages) => callback(null, messages),
      (error: Error) => callback(error, null),
    );
  },
};

/** Settles once the reader's language and `CORE` are loaded — `main.tsx` renders then. */
export const i18nReady = i18n
  .use(chunks)
  .use(new ICU())
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    fallbackLng: { de: [], default: ["en"] },
    supportedLngs: SUPPORTED_LANGUAGES,
    load: "languageOnly",
    ns: [...CORE],
    defaultNS: "common",
    interpolation: { escapeValue: false },
    detection: {
      order: ["localStorage", "navigator"],
      lookupLocalStorage: "sbl.language",
      caches: ["localStorage"],
    },
  });

// Keep the document's language attribute in sync with the active locale — otherwise a
// screen reader, a translator or a search engine takes a German page for English
// (REVIEW_2027-01 L.5). The first render waits for `i18nReady`, and the language is known
// by then. The tab's title is each page's (`lib/title.ts`).
function syncDocument() {
  if (typeof document === "undefined") return;
  document.documentElement.lang = i18n.resolvedLanguage ?? i18n.language;
}
i18n.on("languageChanged", syncDocument);
if (i18n.isInitialized) syncDocument();
else i18n.on("initialized", syncDocument);

export default i18n;
