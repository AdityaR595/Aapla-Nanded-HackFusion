import {useCallback, useSyncExternalStore} from 'react';
import strings from './strings.json';

const listeners = new Set();
const supported = new Set(['mr', 'hi', 'en']);
let language = 'mr';
try {
  const saved = localStorage.getItem('aapla-ui-language');
  if (supported.has(saved)) language = saved;
} catch {}

const getLanguage = () => language;
const subscribe = listener => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};
export function setUiLanguage(next) {
  if (language === next || !supported.has(next)) return;
  language = next;
  document.documentElement.lang = next;
  try { localStorage.setItem('aapla-ui-language', next); } catch {}
  listeners.forEach(listener => listener());
}
document.documentElement.lang = language;

export function useUiLanguage() {
  return useSyncExternalStore(subscribe, getLanguage, () => 'mr');
}
export function useUiText() {
  const lang = useUiLanguage();
  return useCallback(text => {
    if (typeof text !== 'string' || lang === 'en') return text;
    const key = text.trim().replace(/\s+/g, ' ');
    const localized = strings[key]?.[lang === 'mr' ? 0 : 1];
    if (!localized) {
      const count = key.match(/^(.*) (\(\d+\))$/);
      if (count && strings[count[1]]) return strings[count[1]][lang === 'mr' ? 0 : 1] + ' ' + count[2];
      const welcome = key.match(/^Welcome, (.+)$/);
      if (welcome) return (lang === 'mr' ? 'स्वागत आहे, ' : 'स्वागत है, ') + welcome[1];
      return text;
    }
    return (text.match(/^\s*/)?.[0] || '') + localized + (text.match(/\s*$/)?.[0] || '');
  }, [lang]);
}
