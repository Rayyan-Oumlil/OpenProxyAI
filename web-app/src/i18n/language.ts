import { createContext, useContext, useMemo } from 'react';
import { FRENCH } from './fr';

export type Language = 'en' | 'fr';

/** French pages live under this address; React Router adds it to every internal link. */
export const FRENCH_BASE = '/fr';
export const languageOf = (pathname: string): Language => (pathname === FRENCH_BASE || pathname.startsWith(`${FRENCH_BASE}/`) ? 'fr' : 'en');
export const baseOf = (language: Language): string => (language === 'fr' ? FRENCH_BASE : '/');

/**
 * The English text is its own key, so the pages stay readable. Spaces around the text are kept, and anything that
 * is not text (an element, a number) passes through. fr.test.ts fails when a page still shows English.
 */
export function translate<T>(language: Language, value: T): T {
  if (language === 'en' || typeof value !== 'string') return value;
  const key = value.trim();
  return Object.hasOwn(FRENCH, key) ? value.replace(key, () => FRENCH[key]) as T : value;
}

export const LanguageContext = createContext<Language>('en');
export const useLanguage = (): Language => useContext(LanguageContext);

export function useT(): <T>(value: T) => T {
  const language = useLanguage();
  return useMemo(() => value => translate(language, value), [language]);
}
