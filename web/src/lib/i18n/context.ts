"use client";

/**
 * Texts of the caregiver form in more than one language (#106). The Italian text is the key, so
 * shared components stay readable and, without a provider, stay Italian.
 */
import { createContext, useContext } from "react";

import type { Text } from "./texts";

export const LOCALES = ["it", "en", "ro", "uk", "es"] as const;
export type Locale = (typeof LOCALES)[number];

export type Params = Record<string, string | number>;
/** A text written in the code: one without its translations does not compile. */
export type Translate = (text: Text, params?: Params) => string;

export interface Translator {
  locale: Locale;
  t: Translate;
  /** A label from the API or from a list of options; an unknown one stays as it is. */
  label: (text: string) => string;
  /** An error, which the code writes in Italian. An unknown one becomes a general message. */
  message: (text: string) => string;
}

export function fill(text: string, params: Params = {}): string {
  return text.replace(/\{(\w+)\}/g, (all, name: string) => String(params[name] ?? all));
}

export const italian: Translator = {
  locale: "it",
  t: fill,
  label: (text) => text,
  message: (text) => text,
};

export const TranslatorContext = createContext<Translator>(italian);

export function useTranslator(): Translator {
  return useContext(TranslatorContext);
}
