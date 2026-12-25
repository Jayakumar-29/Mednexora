"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Brain,
  Send,
  Loader2,
  AlertTriangle,
  PhoneCall,
  ChevronRight,
  RefreshCw,
  User,
  Bot,
  Globe,
} from "lucide-react";
import { api } from "@/services/api";
import AIMarkdownContent from "@/components/AIMarkdownContent";
import { useLanguage } from "@/components/LanguageProvider";
import { INDIAN_LANGUAGES } from "@/lib/indianLanguages";

interface ChatMessage {
  id: string;
  sender: "user" | "ai";
  text: string;
  timestamp: string;
  isEmergency?: boolean;
  suggestedActions?: string[];
  languageLabel?: string;
  providerLabel?: string;
}

interface AICareAssistantProps {
  currentLocation?: string;
  userLat?: number;
  userLon?: number;
  onSearchSymptom?: (symptom: string) => void;
}

const AI_STARTERS = [
  "How do I book an appointment step by step?",
  "When will be the free slots for doctors?",
  "How much time do I have to wait for my appointment?",
  "Tell me about hospitals, departments, facilities & fees near me",
  "How do I reschedule or cancel my booked appointment?",
  "I have a high fever with chills and severe body ache",
];

export default function AICareAssistant({
  currentLocation,
  userLat,
  userLon,
  onSearchSymptom,
}: AICareAssistantProps) {
  const [isMounted, setIsMounted] = useState(false);
  const { language: selectedLang, languageMeta: activeLangMeta, setLanguageAndConfirm, openPreferenceModal } = useLanguage();
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      sender: "ai",
      text:
        "Hello! I am your **MedNexora AI Hospital & Medical Concierge**.\n\n" +
        "Ask me anything from the hospital's point of view — **step-by-step appointment booking, live free doctor slots, exact waiting time & token status, rescheduling/cancelling, hospital facilities & treatment fees, or symptom guidance**.\n\n" +
        "Choose any of the **29 languages of India** above to receive a complete understandable explanation in your language along with **Key Points in English**.",
      timestamp: "Just now",
      suggestedActions: [
        "How to Book Appointment",
        "Show Free Slots",
        "Check Waiting Time",
        "Show Hospital Details",
      ],
    },
  ]);
  const [inputText, setInputText] = useState("");
  const [loading, setLoading] = useState(false);
  const chatContainerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setIsMounted(true);
  }, []);

  useEffect(() => {
    if (messages.length > 1 && chatContainerRef.current) {
      chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
    }
  }, [messages]);

  const handleLanguageChange = (code: string) => {
    setLanguageAndConfirm(code);
  };

  const handleSendMessage = async (textToSend?: string, overrideLang?: string) => {
    const text = (textToSend || inputText).trim();
    if (!text || loading) return;

    const langCode = overrideLang || selectedLang;
    const langObj =
      INDIAN_LANGUAGES.find((l) => l.code === langCode) || activeLangMeta;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: "user",
      text,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputText("");
    setLoading(true);

    try {
      const history = messages.slice(-8).map((m) => ({
        role: m.sender === "user" ? "user" : "assistant",
        content: m.text,
      }));

      const response = await api.chatWithAICareAssistant(
        text,
        history,
        {
          location: currentLocation,
          latitude: userLat,
          longitude: userLon,
          language: langCode,
        },
        langCode
      );

      const aiMsg: ChatMessage = {
        id: `ai-${Date.now()}`,
        sender: "ai",
        text: response.reply,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        isEmergency: response.is_emergency,
        suggestedActions: response.suggested_actions,
        languageLabel: `${response.language_native || langObj.nativeName} · ${response.language_name || langObj.name}`,
        providerLabel:
          response.provider === "openai_gpt" ? "ChatGPT Live" : "MedNexora Hospital AI",
      };

      setMessages((prev) => [...prev, aiMsg]);
    } catch (err: any) {
      console.error("AI Assistant request error:", err);
      const fallbackMsg: ChatMessage = {
        id: `ai-err-${Date.now()}`,
        sender: "ai",
        text:
          "I couldn't reach the live server right now, but you can use the **Booking Calendar** above to view verified hospitals and free slots, check **My Appointments** for live queue tracking, or call **108** in an emergency.",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        suggestedActions: ["How to Book Appointment", "Call Emergency 108"],
      };
      setMessages((prev) => [...prev, fallbackMsg]);
    } finally {
      setLoading(false);
    }
  };

  const handleActionClick = (action: string) => {
    const lower = action.toLowerCase();
    if (action.includes("108") || lower.includes("call 108")) {
      window.location.href = "tel:108";
      return;
    }
    if (lower === "search symptoms" && onSearchSymptom) {
      const lastUserText =
        [...messages].reverse().find((m) => m.sender === "user")?.text || "General Consultation";
      onSearchSymptom(lastUserText);
      return;
    }
    void handleSendMessage(action);
  };

  return (
    <section className="rounded-3xl bg-slate-900 border border-slate-800 text-white shadow-2xl overflow-hidden">
      {/* Header */}
      <div className="bg-gradient-to-r from-slate-900 via-sky-950 to-slate-900 px-6 py-5 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="w-11 h-11 rounded-2xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center text-teal-300 shadow-lg shadow-teal-500/10">
            <Brain className="w-6 h-6" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-black uppercase tracking-wider text-teal-400">
                AI PATIENT CARE ASSISTANT
              </span>
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-500/20 text-teal-300 border border-teal-500/30">
                Complete Hospital & Medical ChatGPT · 29 Indian Languages
              </span>
            </div>
            <h2 className="text-xl font-extrabold text-white">
              Instant Medical & Scheduling Guidance
            </h2>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* 29 Indian Languages Selector */}
          <div data-no-translate="true" className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800/90 border border-slate-700 px-3 py-1.5 text-xs text-slate-200">
            <Globe className="w-3.5 h-3.5 text-teal-300 shrink-0" />
            <select
              value={selectedLang}
              onChange={(e) => handleLanguageChange(e.target.value)}
              aria-label="Select Indian language for app and AI guidance"
              className="bg-transparent text-xs font-semibold text-white outline-none cursor-pointer max-w-[175px]"
            >
              {INDIAN_LANGUAGES.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-slate-900 text-white">
                  {lang.nativeName} · {lang.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={openPreferenceModal}
              className="ml-1 rounded-md bg-white/10 hover:bg-white/20 px-1.5 py-0.5 text-[10px] font-bold text-teal-300"
              title="Open all 29 languages preference dialog"
            >
              29
            </button>
          </div>

          <button
            type="button"
            onClick={() => {
              setMessages([
                {
                  id: "welcome-reset",
                  sender: "ai",
                  text:
                    `Session refreshed in **${activeLangMeta.nativeName} (${activeLangMeta.name})** + **Key Points in English**.\n\n` +
                    `Ask me anything about hospitals, free doctor slots, waiting times, booking, or symptoms in **${currentLocation || "your location"}**.`,
                  timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
                  suggestedActions: [
                    "How to Book Appointment",
                    "Show Free Slots",
                    "Check Waiting Time",
                  ],
                },
              ]);
            }}
            title="Reset conversation"
            className="p-2 rounded-xl bg-white/10 hover:bg-white/15 text-slate-300 transition-colors"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          <a
            href="tel:108"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold transition-all shadow-lg shadow-rose-900/30"
          >
            <PhoneCall className="w-3.5 h-3.5" /> Emergency 108
          </a>
        </div>
      </div>

      {/* Chat Messages Body */}
      <div
        ref={chatContainerRef}
        className="p-6 space-y-4 max-h-[500px] overflow-y-auto scrollbar-thin scrollbar-thumb-slate-700"
      >
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex gap-3 ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
          >
            {msg.sender === "ai" && (
              <div className="w-8 h-8 rounded-xl bg-teal-500/20 text-teal-300 flex items-center justify-center shrink-0 mt-1 border border-teal-500/30">
                <Bot className="w-4 h-4" />
              </div>
            )}

            <div
              className={`max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3.5 text-xs sm:text-sm leading-relaxed ${
                msg.sender === "user"
                  ? "bg-teal-500 text-slate-950 font-medium ml-auto"
                  : msg.isEmergency
                  ? "bg-rose-950/90 text-rose-100 border-2 border-rose-500"
                  : "bg-slate-800/90 text-slate-200 border border-slate-700/80"
              }`}
            >
              {msg.isEmergency && (
                <div className="flex items-center gap-2 mb-2 pb-2 border-b border-rose-500/40 text-rose-300 font-bold text-xs uppercase tracking-wider">
                  <AlertTriangle className="w-4 h-4 text-rose-400" />
                  <span>Clinical Emergency Detected</span>
                </div>
              )}

              {msg.sender === "ai" && msg.languageLabel && (
                <div data-no-translate="true" className="mb-2 flex flex-wrap items-center gap-1.5 text-[10px]">
                  <span className="px-2 py-0.5 rounded-full bg-teal-500/15 text-teal-300 border border-teal-500/30 font-bold">
                    {msg.languageLabel} + English Key Points
                  </span>
                  {msg.providerLabel && (
                    <span className="px-2 py-0.5 rounded-full bg-white/5 text-slate-300 border border-white/10 font-semibold">
                      {msg.providerLabel}
                    </span>
                  )}
                </div>
              )}

              {msg.sender === "ai" ? (
                <div data-no-translate={msg.id === "welcome" ? undefined : "true"}>
                  <AIMarkdownContent content={msg.text} darkMode={true} />
                </div>
              ) : (
                <div className="whitespace-pre-line">{msg.text}</div>
              )}

              {msg.suggestedActions && msg.suggestedActions.length > 0 && (
                <div className="mt-3 pt-2.5 border-t border-white/10 flex flex-wrap gap-1.5">
                  {msg.suggestedActions.map((action, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => handleActionClick(action)}
                      className={`text-[11px] px-2.5 py-1 rounded-lg font-bold transition-all flex items-center gap-1 ${
                        action.includes("108") || action.includes("Emergency")
                          ? "bg-rose-600 hover:bg-rose-500 text-white"
                          : "bg-white/10 hover:bg-teal-400 hover:text-slate-950 text-slate-300"
                      }`}
                    >
                      <span>{action}</span>
                      <ChevronRight className="w-3 h-3 opacity-70" />
                    </button>
                  ))}
                </div>
              )}

              <span suppressHydrationWarning className="block text-[10px] text-right mt-1.5 opacity-60">
                {isMounted ? msg.timestamp : "Just now"}
              </span>
            </div>

            {msg.sender === "user" && (
              <div className="w-8 h-8 rounded-xl bg-teal-400 text-slate-950 flex items-center justify-center shrink-0 mt-1 font-bold text-xs">
                <User className="w-4 h-4" />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex gap-3 items-center text-slate-400 text-xs">
            <div className="w-8 h-8 rounded-xl bg-teal-500/20 text-teal-300 flex items-center justify-center shrink-0 border border-teal-500/30">
              <Loader2 className="w-4 h-4 animate-spin" />
            </div>
            <div className="bg-slate-800 px-4 py-2.5 rounded-2xl flex items-center gap-2 border border-slate-700">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-400" />
              <span>
                Checking live hospital schedules & preparing {activeLangMeta.name} guidance...
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Suggested Quick Inquiries */}
      <div className="px-6 py-2.5 bg-slate-950/60 border-t border-slate-800/80 flex items-center gap-2 overflow-x-auto scrollbar-none">
        <span className="text-[11px] font-semibold text-slate-400 shrink-0">
          Try asking:
        </span>
        {AI_STARTERS.map((starter, idx) => (
          <button
            key={idx}
            type="button"
            onClick={() => handleSendMessage(starter)}
            disabled={loading}
            className="text-[11px] px-3 py-1 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 border border-white/5 hover:border-teal-500/30 transition-all shrink-0 whitespace-nowrap"
          >
            {starter}
          </button>
        ))}
      </div>

      {/* Input Box Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void handleSendMessage();
        }}
        className="p-4 bg-slate-950 border-t border-slate-800 flex gap-2.5 items-center"
      >
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder={`Ask anything about hospitals, free slots, wait times, or symptoms (${activeLangMeta.nativeName})...`}
          disabled={loading}
          className="flex-1 bg-slate-900 border border-slate-700 focus:border-teal-400 focus:ring-2 focus:ring-teal-400/20 rounded-2xl px-4 py-3 text-xs sm:text-sm text-white placeholder-slate-500 outline-none transition-all"
        />

        <button
          type="submit"
          disabled={loading || !inputText.trim()}
          className="px-5 py-3 rounded-2xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-bold text-xs sm:text-sm transition-all duration-200 flex items-center justify-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed shadow-lg shadow-teal-500/20"
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin text-slate-950" />
          ) : (
            <>
              <span>Send</span>
              <Send className="w-3.5 h-3.5" />
            </>
          )}
        </button>
      </form>
    </section>
  );
}
