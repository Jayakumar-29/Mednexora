"use client";

import { FormEvent, useEffect, useState } from "react";
import { Bot, Globe, Headphones, Loader2, PhoneCall, Send, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { api } from "@/services/api";
import AIMarkdownContent from "@/components/AIMarkdownContent";
import ComplaintSupportModule from "@/components/patient/ComplaintSupportModule";
import { useLanguage } from "@/components/LanguageProvider";
import { INDIAN_LANGUAGES } from "@/lib/indianLanguages";

const starters = [
  "How do I book an appointment?",
  "When will be the free slots?",
  "How much time do I wait for my appointment?",
  "Tell me about hospitals & 24/7 emergency near me",
];

export default function FloatingHelpDesk() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [supportOpen, setSupportOpen] = useState(false);
  const { language: selectedLang, setLanguageAndConfirm, openPreferenceModal } = useLanguage();
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState(
    "Hello! I am your **AI Patient Assistant**.\n\nAsk me about **medicines, symptoms, booking, free slots, waiting times, or hospital details**."
  );
  const [replyTranslated, setReplyTranslated] = useState(false);
  const [history, setHistory] = useState<Array<{ role: string; content: string }>>([]);
  const [isEmergency, setIsEmergency] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleLanguageChange = (code: string) => {
    setLanguageAndConfirm(code);
  };

  const ask = async (question?: string) => {
    const text = (question || message).trim();
    if (!text) return;
    setLoading(true);
    setIsEmergency(false);
    try {
      const result = await api.chatWithAICareAssistant(
        text,
        history.slice(-6),
        { language: selectedLang },
        selectedLang
      );
      setReply(result.reply);
      setReplyTranslated(true);
      setIsEmergency(result.is_emergency);
      setHistory((prev) => [
        ...prev.slice(-6),
        { role: "user", content: text },
        { role: "assistant", content: result.reply },
      ]);
    } catch {
      setReply(
        "I am here to guide your care. Use the Hospital Booking section to view free slots, check **My Appointments** for live queue tracking, or call **108** in an emergency."
      );
    } finally {
      setLoading(false);
      setMessage("");
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void ask();
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      <div
        className={`mb-3 w-[min(27rem,calc(100vw-2.5rem))] overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl transition-all ${
          open ? "block" : "hidden"
        }`}
      >
        {/* Top Header */}
        <div className="flex items-center justify-between gap-2 bg-slate-900 px-4 py-3.5 text-white">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-teal-500/20 text-teal-300 flex items-center justify-center border border-teal-500/30 shrink-0">
              <Bot className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-black uppercase tracking-wider text-teal-300 truncate">
                AI PATIENT ASSISTANT
              </p>
              <p className="text-[10px] text-slate-300 truncate">
                Health, Medicines &amp; Hospital Help
              </p>
            </div>
          </div>
          <button
            onClick={() => setOpen(false)}
            aria-label="Close help"
            className="text-slate-400 hover:text-white shrink-0"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Language Picker */}
        <div data-no-translate="true" className="flex items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2">
          <button
            type="button"
            onClick={openPreferenceModal}
            className="inline-flex items-center gap-1.5 text-[11px] font-bold text-sky-700 hover:underline"
          >
            <Globe className="h-3.5 w-3.5 text-teal-600" /> Language Preference:
          </button>
          <select
            value={selectedLang}
            onChange={(e) => handleLanguageChange(e.target.value)}
            aria-label="Select AI Help language"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 outline-none max-w-[200px]"
          >
            {INDIAN_LANGUAGES.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.nativeName} · {lang.name}
              </option>
            ))}
          </select>
        </div>

        {/* Content */}
        <div className="space-y-3 p-4 max-h-[400px] overflow-y-auto">
          {isEmergency && (
            <div className="p-3 rounded-xl bg-rose-100 border border-rose-300 text-rose-900 text-xs font-bold flex items-center justify-between gap-2">
              <span>Critical emergency triage triggered</span>
              <a
                href="tel:108"
                className="px-2.5 py-1 rounded-lg bg-rose-600 text-white text-[11px] font-bold shrink-0"
              >
                Call 108
              </a>
            </div>
          )}

          <div
            data-no-translate={replyTranslated ? "true" : undefined}
            className="text-xs leading-relaxed text-slate-700 bg-slate-50 p-3.5 rounded-2xl border border-slate-200"
          >
            <AIMarkdownContent content={reply} darkMode={false} />
          </div>

          <div className="flex flex-wrap gap-1.5">
            {starters.map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => void ask(item)}
                className="rounded-xl bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-teal-50 hover:text-teal-900 transition-colors"
              >
                {item}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="flex gap-2 pt-1">
            <input
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Ask about hospitals, slots, wait times..."
              className="min-w-0 flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-xs outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
            />
            <button
              disabled={loading || !message.trim()}
              className="rounded-xl bg-teal-500 hover:bg-teal-400 px-3.5 text-slate-950 font-bold transition disabled:opacity-50"
            >
              {loading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </button>
          </form>

          <div className="pt-1 flex items-center justify-between border-t border-slate-100 text-xs">
            <button
              onClick={() => router.push("/emergency")}
              className="font-bold text-rose-600 hover:underline flex items-center gap-1"
            >
              <PhoneCall className="w-3 h-3" /> Emergency Center
            </button>
            <span className="text-[10px] text-slate-400">Hospital & Medical AI Guide</span>
          </div>
        </div>
      </div>

      {/* Quick Complaint & Support Drawer */}
      {supportOpen && (
        <div className="mb-3 w-[min(27rem,calc(100vw-2.5rem))] overflow-hidden rounded-3xl border border-indigo-200 bg-white shadow-2xl">
          <div className="flex items-center justify-between gap-2 bg-gradient-to-r from-slate-900 to-indigo-950 px-4 py-3.5 text-white">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-xl bg-indigo-500/20 text-indigo-300 flex items-center justify-center border border-indigo-400/30 shrink-0">
                <Headphones className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-black uppercase tracking-wider text-indigo-300 truncate">
                  COMPLAINT &amp; SUPPORT
                </p>
                <p className="text-[10px] text-slate-300 truncate">
                  Raise a ticket or track resolution status
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setSupportOpen(false)}
              aria-label="Close support"
              className="text-slate-400 hover:text-white shrink-0"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="p-4 max-h-[430px] overflow-y-auto space-y-3">
            <ComplaintSupportModule compact={true} />
            <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[11px]">
              <button
                type="button"
                onClick={() => {
                  setSupportOpen(false);
                  router.push("/patient/dashboard?tab=settings#support");
                }}
                className="font-bold text-indigo-700 hover:underline"
              >
                Open Full Support Center →
              </button>
              <a href="tel:112" className="font-bold text-rose-600 hover:underline inline-flex items-center gap-1">
                <PhoneCall className="w-3 h-3" /> Emergency 112
              </a>
            </div>
          </div>
        </div>
      )}

      {/* Side-by-side Floating Action Buttons: Support (Left) + AI HELP (Right) */}
      <div className="flex items-center justify-end gap-2.5">
        <button
          type="button"
          onClick={() => {
            setSupportOpen((value) => !value);
            setOpen(false);
          }}
          className={`flex items-center gap-2 rounded-full px-4 py-3 text-sm font-bold shadow-xl transition border ${
            supportOpen
              ? "bg-indigo-600 text-white border-indigo-500 shadow-indigo-900/30"
              : "bg-white text-slate-900 border-indigo-200 shadow-slate-900/15 hover:bg-indigo-50"
          }`}
        >
          <Headphones className={`h-4 w-4 ${supportOpen ? "text-white" : "text-indigo-600"}`} />
          <span>Support</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setOpen((value) => !value);
            setSupportOpen(false);
          }}
          className="flex items-center gap-2 rounded-full bg-slate-900 px-4 py-3 text-sm font-bold text-white shadow-xl shadow-slate-900/25 hover:bg-slate-800 transition"
        >
          <Bot className="h-5 w-5 text-teal-300" /> AI HELP
        </button>
      </div>
    </div>
  );
}
