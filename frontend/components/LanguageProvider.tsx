"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { CheckCircle2, Globe, Loader2, Search, X } from "lucide-react";
import { api } from "@/services/api";
import {
  INDIAN_LANGUAGES,
  IndianLanguageOption,
  getLanguageMeta,
  getStoredAILanguage,
  setStoredAILanguage,
} from "@/lib/indianLanguages";
import { UI_GLOSSARY } from "@/lib/uiGlossary";

interface LanguageContextValue {
  language: string;
  languageMeta: IndianLanguageOption;
  isTranslating: boolean;
  openPreferenceModal: () => void;
  closePreferenceModal: () => void;
  setLanguageAndConfirm: (code: string) => void;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    return {
      language: "en",
      languageMeta: INDIAN_LANGUAGES[0],
      isTranslating: false,
      openPreferenceModal: () => {},
      closePreferenceModal: () => {},
      setLanguageAndConfirm: () => {},
    };
  }
  return ctx;
}

const CACHE_PREFIX = "mednexora_ui_tx_v1_";
const TRANSLATABLE_ATTRS = ["placeholder", "title", "aria-label"] as const;

function shouldSkipString(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length < 2 || trimmed.length > 500) return true;
  if (!/[a-zA-Z]/.test(trimmed)) return true;
  // Skip hospital/appointment codes, URLs, emails, and purely uppercase codes with digits
  if (/^(https?:\/\/|www\.)/i.test(trimmed)) return true;
  if (/^[A-Z0-9_-]{3,}$/.test(trimmed) && /\d/.test(trimmed)) return true;
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) return true;
  return false;
}

function isIgnoredElement(el: Element | null): boolean {
  if (!el) return true;
  if (el.closest("[data-no-translate='true']")) return true;
  const tag = el.tagName;
  return (
    tag === "SCRIPT" ||
    tag === "STYLE" ||
    tag === "NOSCRIPT" ||
    tag === "CODE" ||
    tag === "PRE" ||
    tag === "SVG" ||
    tag === "SELECT" ||
    tag === "OPTION" ||
    tag === "TEXTAREA"
  );
}

function loadCachedDict(lang: string): Record<string, string> {
  const base: Record<string, string> = { ...(UI_GLOSSARY[lang] || {}) };
  if (typeof window === "undefined" || lang === "en") return base;
  try {
    const raw = window.localStorage.getItem(`${CACHE_PREFIX}${lang}`);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object") {
        return { ...parsed, ...base };
      }
    }
  } catch {
    // ignore storage quota/parse errors
  }
  return base;
}

function saveCachedDict(lang: string, dict: Record<string, string>): void {
  if (typeof window === "undefined" || lang === "en") return;
  try {
    const entries = Object.entries(dict).slice(-600);
    window.localStorage.setItem(`${CACHE_PREFIX}${lang}`, JSON.stringify(Object.fromEntries(entries)));
  } catch {
    // ignore storage quota errors
  }
}

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [language, setLanguage] = useState<string>("en");
  const [isTranslating, setIsTranslating] = useState<boolean>(false);
  const [modalOpen, setModalOpen] = useState<boolean>(false);
  const [pendingCode, setPendingCode] = useState<string>("en");
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [confirmation, setConfirmation] = useState<{
    meta: IndianLanguageOption;
    liveOk: boolean;
  } | null>(null);

  const originalTextMapRef = useRef<WeakMap<Text, string>>(new WeakMap());
  const lastWrittenTextRef = useRef<WeakMap<Text, string>>(new WeakMap());
  const originalAttrMapRef = useRef<WeakMap<Element, Record<string, string>>>(new WeakMap());
  const lastWrittenAttrRef = useRef<WeakMap<Element, Record<string, string>>>(new WeakMap());
  const dictRef = useRef<Record<string, Record<string, string>>>({});
  const inFlightRef = useRef<Set<string>>(new Set());
  const flushTimerRef = useRef<number | null>(null);
  const confirmTimerRef = useRef<number | null>(null);
  const currentLangRef = useRef<string>("en");

  useEffect(() => {
    const saved = getStoredAILanguage();
    setLanguage(saved);
    setPendingCode(saved);
    currentLangRef.current = saved;
    if (typeof document !== "undefined") {
      document.documentElement.lang = saved;
    }
  }, []);

  const applyTranslationsToDOM = useCallback((lang: string, collectMissing: Set<string>) => {
    if (typeof document === "undefined" || !document.body) return;

    const dict =
      lang === "en"
        ? {}
        : (dictRef.current[lang] ||= loadCachedDict(lang));

    // 1. Walk visible Text nodes
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node: Node | null = walker.nextNode();
    while (node) {
      const textNode = node as Text;
      const parent = textNode.parentElement;
      if (parent && !isIgnoredElement(parent)) {
        const currentVal = textNode.nodeValue || "";
        const lastWritten = lastWrittenTextRef.current.get(textNode);

        let original = originalTextMapRef.current.get(textNode);
        if (original === undefined || (lastWritten !== undefined && currentVal !== lastWritten)) {
          original = currentVal;
          originalTextMapRef.current.set(textNode, original);
        }

        if (lang === "en") {
          if (currentVal !== original) {
            lastWrittenTextRef.current.set(textNode, original);
            textNode.nodeValue = original;
          }
        } else {
          const trimmed = original.trim();
          if (!shouldSkipString(original)) {
            const translated = dict[trimmed];
            if (translated) {
              const leading = original.slice(0, original.indexOf(trimmed));
              const trailing = original.slice(original.indexOf(trimmed) + trimmed.length);
              const nextVal = `${leading}${translated}${trailing}`;
              if (currentVal !== nextVal) {
                lastWrittenTextRef.current.set(textNode, nextVal);
                textNode.nodeValue = nextVal;
              }
            } else if (!inFlightRef.current.has(`${lang}:${trimmed}`)) {
              collectMissing.add(trimmed);
            }
          }
        }
      }
      node = walker.nextNode();
    }

    // 2. Translate placeholder, title, aria-label attributes
    const attrElements = document.body.querySelectorAll("[placeholder], [title], [aria-label]");
    attrElements.forEach((el) => {
      if (isIgnoredElement(el)) return;
      let origMap = originalAttrMapRef.current.get(el);
      if (!origMap) {
        origMap = {};
        originalAttrMapRef.current.set(el, origMap);
      }
      let writtenMap = lastWrittenAttrRef.current.get(el);
      if (!writtenMap) {
        writtenMap = {};
        lastWrittenAttrRef.current.set(el, writtenMap);
      }

      for (const attr of TRANSLATABLE_ATTRS) {
        const currentAttr = el.getAttribute(attr);
        if (currentAttr == null) continue;
        if (origMap[attr] === undefined || (writtenMap[attr] !== undefined && currentAttr !== writtenMap[attr])) {
          origMap[attr] = currentAttr;
        }
        const origVal = origMap[attr];
        if (lang === "en") {
          if (currentAttr !== origVal) {
            writtenMap[attr] = origVal;
            el.setAttribute(attr, origVal);
          }
        } else {
          const trimmed = origVal.trim();
          if (!shouldSkipString(origVal)) {
            const translated = dict[trimmed];
            if (translated) {
              if (currentAttr !== translated) {
                writtenMap[attr] = translated;
                el.setAttribute(attr, translated);
              }
            } else if (!inFlightRef.current.has(`${lang}:${trimmed}`)) {
              collectMissing.add(trimmed);
            }
          }
        }
      }
    });
  }, []);

  const scheduleDOMTranslation = useCallback(
    (langOverride?: string, showConfirmLiveCheck?: IndianLanguageOption) => {
      const targetLang = langOverride ?? currentLangRef.current;
      if (flushTimerRef.current) {
        window.clearTimeout(flushTimerRef.current);
      }

      flushTimerRef.current = window.setTimeout(async () => {
        const missing = new Set<string>();
        applyTranslationsToDOM(targetLang, missing);

        if (targetLang === "en" || missing.size === 0) {
          if (showConfirmLiveCheck) {
            setConfirmation({ meta: showConfirmLiveCheck, liveOk: true });
          }
          return;
        }

        const items = Array.from(missing).slice(0, 160);
        items.forEach((t) => inFlightRef.current.add(`${targetLang}:${t}`));
        setIsTranslating(true);
        try {
          const res = await api.translateUI(targetLang, items);
          if (currentLangRef.current !== targetLang) return;
          const dict = (dictRef.current[targetLang] ||= loadCachedDict(targetLang));
          Object.entries(res.translations || {}).forEach(([src, dst]) => {
            if (dst && dst.trim()) {
              dict[src] = dst.trim();
            }
          });
          saveCachedDict(targetLang, dict);
          const remaining = new Set<string>();
          applyTranslationsToDOM(targetLang, remaining);
          if (showConfirmLiveCheck) {
            setConfirmation({ meta: showConfirmLiveCheck, liveOk: res.live_translated });
          }
        } catch {
          if (showConfirmLiveCheck) {
            setConfirmation({ meta: showConfirmLiveCheck, liveOk: false });
          }
        } finally {
          items.forEach((t) => inFlightRef.current.delete(`${targetLang}:${t}`));
          setIsTranslating(false);
        }
      }, 65);
    },
    [applyTranslationsToDOM]
  );

  // Observe DOM updates so new pages, cards, modals, and search results auto-translate
  useEffect(() => {
    currentLangRef.current = language;
    if (typeof document === "undefined") return;
    document.documentElement.lang = language;
    scheduleDOMTranslation(language);

    if (language === "en") return;

    const observer = new MutationObserver(() => {
      scheduleDOMTranslation(currentLangRef.current);
    });
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
    });
    return () => observer.disconnect();
  }, [language, scheduleDOMTranslation]);

  const showConfirmationBanner = useCallback((meta: IndianLanguageOption, liveOk: boolean) => {
    setConfirmation({ meta, liveOk });
    if (confirmTimerRef.current) {
      window.clearTimeout(confirmTimerRef.current);
    }
    confirmTimerRef.current = window.setTimeout(() => {
      setConfirmation(null);
    }, 8000);
  }, []);

  const setLanguageAndConfirm = useCallback(
    (code: string) => {
      const meta = getLanguageMeta(code);
      currentLangRef.current = meta.code;
      setLanguage(meta.code);
      setPendingCode(meta.code);
      setStoredAILanguage(meta.code);
      if (typeof document !== "undefined") {
        document.documentElement.lang = meta.code;
      }
      setModalOpen(false);
      showConfirmationBanner(meta, true);
      scheduleDOMTranslation(meta.code, meta);
    },
    [scheduleDOMTranslation, showConfirmationBanner]
  );

  const openPreferenceModal = useCallback(() => {
    setPendingCode(currentLangRef.current);
    setSearchTerm("");
    setModalOpen(true);
  }, []);

  const closePreferenceModal = useCallback(() => {
    setModalOpen(false);
  }, []);

  const languageMeta = useMemo(() => getLanguageMeta(language), [language]);
  const pendingMeta = useMemo(() => getLanguageMeta(pendingCode), [pendingCode]);

  const filteredLanguages = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return INDIAN_LANGUAGES;
    return INDIAN_LANGUAGES.filter(
      (l) =>
        l.name.toLowerCase().includes(q) ||
        l.nativeName.toLowerCase().includes(q) ||
        l.region.toLowerCase().includes(q) ||
        l.code.toLowerCase().includes(q)
    );
  }, [searchTerm]);

  const value = useMemo<LanguageContextValue>(
    () => ({
      language,
      languageMeta,
      isTranslating,
      openPreferenceModal,
      closePreferenceModal,
      setLanguageAndConfirm,
    }),
    [language, languageMeta, isTranslating, openPreferenceModal, closePreferenceModal, setLanguageAndConfirm]
  );

  return (
    <LanguageContext.Provider value={value}>
      {children}

      {/* Always-accessible Floating Language Preference Pill across all pages */}
      <button
        type="button"
        data-no-translate="true"
        onClick={openPreferenceModal}
        title="Choose & confirm your preferred language (29 Indian languages)"
        className="fixed bottom-5 left-5 z-40 inline-flex items-center gap-2 rounded-full border border-sky-300/80 bg-white/95 backdrop-blur-md px-3.5 py-2.5 text-xs font-extrabold text-slate-900 shadow-xl shadow-sky-950/15 hover:bg-sky-50 transition"
      >
        {isTranslating ? (
          <Loader2 className="h-4 w-4 text-teal-600 animate-spin" />
        ) : (
          <Globe className="h-4 w-4 text-sky-600" />
        )}
        <span>{languageMeta.nativeName}</span>
        <span className="text-[10px] font-semibold text-slate-500">
          · {languageMeta.name}
        </span>
      </button>

      {/* Clear Bilingual Language Confirmation Toast */}
      {confirmation && (
        <div
          data-no-translate="true"
          role="status"
          aria-live="polite"
          className="fixed top-20 right-4 z-[60] max-w-md rounded-2xl border border-teal-400/50 bg-slate-950/95 p-4 text-white shadow-2xl backdrop-blur-md animate-in fade-in slide-in-from-top-3 duration-200"
        >
          <div className="flex items-start gap-3">
            <div className="mt-0.5 rounded-xl bg-teal-500/20 p-2 text-teal-300 border border-teal-500/30 shrink-0">
              <CheckCircle2 className="h-5 w-5" />
            </div>
            <div className="flex-1 min-w-0 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm font-extrabold text-teal-300">
                  {confirmation.meta.confirmTitle}
                </p>
                <button
                  type="button"
                  onClick={() => setConfirmation(null)}
                  className="text-slate-400 hover:text-white p-0.5"
                  aria-label="Close confirmation"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-xs text-slate-100 leading-relaxed">
                {confirmation.meta.confirmMessage}
              </p>
              <p className="text-[11px] text-sky-200/90 pt-1 border-t border-white/10">
                Confirmed: <strong>{confirmation.meta.nativeName} ({confirmation.meta.name})</strong> is now active across the entire app &amp; AI assistant.
                {!confirmation.liveOk && confirmation.meta.code !== "en" && (
                  <span className="block text-amber-300 mt-0.5">
                    Core menus use built-in {confirmation.meta.name} terms; full page translation requires live translation connectivity.
                  </span>
                )}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* 29 Indian Languages Preference Modal */}
      {modalOpen && (
        <div
          data-no-translate="true"
          className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/70 backdrop-blur-xs p-4"
        >
          <div className="w-full max-w-3xl overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-center justify-between gap-3 bg-gradient-to-r from-slate-900 via-sky-950 to-slate-900 px-6 py-5 text-white">
              <div className="flex items-center gap-3">
                <div className="rounded-2xl bg-teal-500/20 p-2.5 text-teal-300 border border-teal-400/30">
                  <Globe className="h-6 w-6" />
                </div>
                <div>
                  <p className="text-[11px] font-black uppercase tracking-wider text-teal-300">
                    APP-WIDE LANGUAGE PREFERENCE (29 INDIAN LANGUAGES)
                  </p>
                  <h2 className="text-lg font-extrabold text-white">
                    Choose &amp; Confirm Your Understandable Language
                  </h2>
                </div>
              </div>
              <button
                type="button"
                onClick={closePreferenceModal}
                className="rounded-xl p-2 text-slate-300 hover:bg-white/10 hover:text-white"
                aria-label="Close language modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Search Input */}
            <div className="border-b border-slate-200 bg-slate-50 px-6 py-3.5">
              <div className="relative">
                <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Search language or state (e.g. Tamil, தமிழ், Telugu, Kannada, Hindi, Marathi...)"
                  className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-4 text-xs sm:text-sm text-slate-900 outline-none focus:border-sky-500 focus:ring-2 focus:ring-sky-100"
                />
              </div>
            </div>

            {/* 29 Languages Grid */}
            <div className="max-h-[320px] overflow-y-auto p-5 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
              {filteredLanguages.map((item) => {
                const isSelected = pendingCode === item.code;
                const isActive = language === item.code;
                return (
                  <button
                    key={item.code}
                    type="button"
                    onClick={() => setPendingCode(item.code)}
                    className={`rounded-2xl border p-3 text-left transition-all ${
                      isSelected
                        ? "border-teal-600 bg-teal-50 ring-2 ring-teal-500/25 shadow-xs"
                        : "border-slate-200 bg-white hover:border-sky-300 hover:bg-sky-50/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-extrabold text-slate-900">
                        {item.nativeName}
                      </span>
                      {isActive && (
                        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                          Active
                        </span>
                      )}
                    </div>
                    <p className="text-xs font-semibold text-sky-800 mt-0.5">
                      {item.name}
                    </p>
                    <p className="text-[10px] text-slate-500 mt-0.5 truncate">
                      {item.region}
                    </p>
                  </button>
                );
              })}
            </div>

            {/* Explicit Selection Clarification & Confirm Footer */}
            <div className="border-t border-slate-200 bg-slate-50 px-6 py-4 space-y-3">
              <div className="rounded-2xl border border-sky-200 bg-white p-3.5">
                <p className="text-xs font-extrabold text-slate-900">
                  Selected Language: {pendingMeta.nativeName} ({pendingMeta.name})
                </p>
                <p className="text-xs text-slate-700 mt-1">
                  {pendingMeta.confirmTitle} — {pendingMeta.confirmMessage}
                </p>
                <p className="text-[11px] text-slate-500 mt-1">
                  Clicking Confirm will translate all menus, hospital cards, booking forms, appointments, and AI guidance into {pendingMeta.name} ({pendingMeta.nativeName}).
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2.5">
                <button
                  type="button"
                  onClick={closePreferenceModal}
                  className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => setLanguageAndConfirm(pendingCode)}
                  className="inline-flex items-center gap-2 rounded-xl bg-teal-600 hover:bg-teal-700 px-5 py-2.5 text-xs font-extrabold text-white shadow-md transition"
                >
                  {isTranslating ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4" />
                  )}
                  <span>
                    Confirm Language · {pendingMeta.nativeName} ({pendingMeta.name})
                  </span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </LanguageContext.Provider>
  );
}
