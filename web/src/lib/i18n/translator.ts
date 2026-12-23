import { LOCALES, fill, italian, type Locale, type Translator } from "./context";
import { TEXTS, type Text } from "./texts";

/** Each language in its own words: the person has to find it without knowing Italian. */
export const LOCALE_NAMES: Readonly<Record<Locale, string>> = {
  it: "Italiano",
  en: "English",
  ro: "Română",
  uk: "Українська",
  es: "Español",
};

export function translator(locale: Locale): Translator {
  if (locale === "it") return italian;
  const column = LOCALES.indexOf(locale) - 1;
  const find = (text: string) =>
    Object.hasOwn(TEXTS, text) ? TEXTS[text as Text][column] : undefined;
  return {
    locale,
    t: (text, params) => fill(TEXTS[text][column], params),
    label: (text) => find(text) ?? text,
    message: (text) =>
      find(text) ?? TEXTS["Alcuni campi non sono validi. Controlla i dati inseriti."][column],
  };
}
