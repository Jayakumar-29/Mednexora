"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CalendarPlus,
  Download,
  FileCheck2,
  Loader2,
  MessageSquarePlus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "@/services/api";
import { DirectoryDoctor } from "@/types";
import AIMarkdownContent from "@/components/AIMarkdownContent";

interface PersonalHealthAssistantModuleProps {
  consentEnabled: boolean;
  onUpdateConsent: (enabled: boolean) => Promise<void>;
  onSelectBookingHospital?: (hospitalId: number, doctorId?: number) => void;
}

const QUICK_LANGUAGES = [
  { code: "en", label: "English" },
  { code: "te", label: "తెలుగు (Telugu)" },
  { code: "ta", label: "தமிழ் (Tamil)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
];

export default function PersonalHealthAssistantModule({
  consentEnabled,
  onUpdateConsent,
  onSelectBookingHospital,
}: PersonalHealthAssistantModuleProps) {
  const [conversations, setConversations] = useState<any[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [suggested, setSuggested] = useState<string[]>([]);
  const [language, setLanguage] = useState<string>("en");
  const [useContext, setUseContext] = useState<boolean>(consentEnabled);
  const [input, setInput] = useState<string>("");
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // "Prepare for My Consultation" state
  const [prepOpen, setPrepOpen] = useState(false);
  const [prepConcerns, setPrepConcerns] = useState("");
  const [prepSummary, setPrepSummary] = useState<any | null>(null);
  const [prepLoading, setPrepLoading] = useState(false);
  const [doctors, setDoctors] = useState<DirectoryDoctor[]>([]);
  const [shareDoctorId, setShareDoctorId] = useState<string>("");

  const loadConversations = useCallback(async () => {
    setLoading(true);
    try {
      const [convRes, docRes] = await Promise.all([
        api.getAssistantConversations(),
        api.getDoctorsDirectory().catch(() => ({ doctors: [] })),
      ]);
      setConversations(convRes.conversations || []);
      setSuggested(convRes.suggested_questions || []);
      setUseContext(Boolean(convRes.consent_ai_history));
      setDoctors(docRes.doctors || []);
      if ((convRes.conversations || []).length > 0 && !activeConvId) {
        const firstId = convRes.conversations[0].id;
        setActiveConvId(firstId);
        const detail = await api.getAssistantConversationDetail(firstId);
        setMessages(detail.messages || []);
      }
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to load assistant conversations.");
    } finally {
      setLoading(false);
    }
  }, [activeConvId]);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  const selectConversation = async (id: number) => {
    setActiveConvId(id);
    setErrorMsg(null);
    try {
      const detail = await api.getAssistantConversationDetail(id);
      setMessages(detail.messages || []);
      if (detail.language) setLanguage(detail.language);
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to open conversation.");
    }
  };

  const handleNewConversation = async () => {
    setActiveConvId(null);
    setMessages([]);
    setErrorMsg(null);
  };

  const handleDeleteConversation = async (id: number) => {
    try {
      await api.deleteAssistantConversation(id);
      if (activeConvId === id) {
        setActiveConvId(null);
        setMessages([]);
      }
      await loadConversations();
    } catch (err: any) {
      setErrorMsg(err.message || "Could not delete conversation.");
    }
  };

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;
    setSending(true);
    setErrorMsg(null);
    if (!customText) setInput("");

    // Optimistic local user echo
    const optimisticId = Date.now();
    setMessages((prev) => [...prev, { id: optimisticId, role: "user", content: text, created_at: new Date().toISOString() }]);

    try {
      const res = await api.sendPersonalAssistantMessage({
        conversation_id: activeConvId || undefined,
        message: text,
        language,
        use_patient_context: useContext && consentEnabled,
      });
      setActiveConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticId),
        { id: optimisticId, role: "user", content: text, created_at: new Date().toISOString() },
        res.message,
      ]);
      const convRes = await api.getAssistantConversations();
      setConversations(convRes.conversations || []);
    } catch (err: any) {
      setErrorMsg(err.message || "Assistant message failed.");
    } finally {
      setSending(false);
    }
  };

  const handleGeneratePrep = async (share = false) => {
    setPrepLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.prepareConsultationSummary({
        reported_concerns: prepConcerns || undefined,
        conversation_id: activeConvId || undefined,
        share_with_doctor_id: share && shareDoctorId ? Number(shareDoctorId) : undefined,
      });
      setPrepSummary(res);
    } catch (err: any) {
      setErrorMsg(err.message || "Could not prepare consultation summary.");
    } finally {
      setPrepLoading(false);
    }
  };

  const downloadPrepText = () => {
    if (!prepSummary) return;
    const text = [
      prepSummary.title,
      `Generated: ${prepSummary.generated_at}`,
      `Patient: ${prepSummary.patient?.name || "Patient"} (Blood Group: ${prepSummary.patient?.blood_group || "N/A"})`,
      `\nReported Concerns:\n${prepSummary.reported_concerns}`,
      `\nRecommended Specialty Inquiry: ${prepSummary.recommended_department_for_inquiry}`,
      `\nMedical History:\n- Allergies: ${prepSummary.medical_history?.allergies}\n- Chronic Conditions: ${prepSummary.medical_history?.chronic_conditions}\n- Past Surgeries: ${prepSummary.medical_history?.past_surgeries}`,
      `\nCurrent Medicines:\n${(prepSummary.current_prescribed_medicines || []).map((m: string) => `- ${m}`).join("\n")}`,
      `\nQuestions to Ask Your Doctor:\n${(prepSummary.questions_to_ask_doctor || []).map((q: string) => `- ${q}`).join("\n")}`,
      `\nDisclaimer: ${prepSummary.ai_disclaimer}`,
    ].join("\n");
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "Prepare_For_My_Consultation.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      {/* Safety Banner */}
      <div className="rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-950 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <ShieldCheck className="w-4 h-4 text-sky-700 shrink-0 mt-0.5" />
          <div>
            <b>AI Personal Health Assistant</b> — Provides educational symptom guidance, medicine instruction explanations, and hospital suggestions. <b>Not a doctor and never prescribes medication or replaces emergency 112 care.</b>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setPrepOpen((v) => !v)}
          className="px-3.5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-black text-xs inline-flex items-center gap-1.5 shadow-sm"
        >
          <FileCheck2 className="w-3.5 h-3.5" />
          <span>Prepare for My Consultation</span>
        </button>
      </div>

      {/* Consultation Preparation Drawer */}
      {prepOpen && (
        <div className="rounded-3xl border border-teal-200 bg-white p-5 shadow-md space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-black text-slate-900">Prepare for My Consultation</h3>
              <p className="text-xs text-slate-500">Organizes symptoms, allergies, active prescriptions, and questions to share with your doctor.</p>
            </div>
            <button type="button" onClick={() => setPrepOpen(false)} className="text-xs font-bold text-slate-500 hover:text-slate-800">Close</button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <input
              value={prepConcerns}
              onChange={(e) => setPrepConcerns(e.target.value)}
              placeholder="Summarize main concerns (optional if already discussed in chat)"
              className="md:col-span-2 rounded-xl border border-slate-300 px-3 py-2"
            />
            <button
              type="button"
              onClick={() => handleGeneratePrep(false)}
              disabled={prepLoading}
              className="rounded-xl bg-slate-900 text-white font-bold px-4 py-2 flex items-center justify-center gap-1.5"
            >
              {prepLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5 text-teal-300" />}
              <span>Generate Summary</span>
            </button>
          </div>

          {prepSummary && (
            <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <b className="text-slate-900 text-sm">{prepSummary.title}</b>
                <button type="button" onClick={downloadPrepText} className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 font-bold inline-flex items-center gap-1">
                  <Download className="w-3.5 h-3.5" /> Download Summary
                </button>
              </div>
              <p><b>Reported Concerns:</b> {prepSummary.reported_concerns}</p>
              <p><b>Suggested Inquiry Department:</b> {prepSummary.recommended_department_for_inquiry}</p>
              <div>
                <b>Recommended Questions for Your Doctor:</b>
                <ul className="list-disc pl-5 mt-1 space-y-1 text-slate-700">
                  {(prepSummary.questions_to_ask_doctor || []).map((q: string, idx: number) => (
                    <li key={idx}>{q}</li>
                  ))}
                </ul>
              </div>
              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-200">
                <select value={shareDoctorId} onChange={(e) => setShareDoctorId(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white">
                  <option value="">Select authorized doctor to share summary...</option>
                  {doctors.map((d) => (
                    <option key={d.id} value={d.id}>{d.full_name} ({d.specialization} · {d.hospital_name})</option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!shareDoctorId || prepLoading}
                  onClick={() => handleGeneratePrep(true)}
                  className="px-3 py-1.5 rounded-xl bg-teal-600 text-white font-bold disabled:opacity-50"
                >
                  Share With Selected Doctor
                </button>
                {prepSummary.shared_with_doctor && (
                  <span className="text-emerald-700 font-bold">Shared with {prepSummary.shared_with_doctor}</span>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Conversation Sidebar */}
        <aside className="lg:col-span-4 xl:col-span-3 rounded-3xl border border-slate-200 bg-white p-4 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-black uppercase tracking-wider text-slate-600">Conversations</h3>
            <button
              type="button"
              onClick={handleNewConversation}
              className="px-2.5 py-1.5 rounded-xl bg-sky-600 text-white text-xs font-bold inline-flex items-center gap-1"
            >
              <MessageSquarePlus className="w-3.5 h-3.5" /> New
            </button>
          </div>

          {/* Language & Context Consent Controls */}
          <div className="space-y-2.5 bg-slate-50 p-3 rounded-2xl border border-slate-200/80 text-xs">
            <label className="block font-bold text-slate-700">
              Assistant Language
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                {QUICK_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>{l.label}</option>
                ))}
              </select>
            </label>

            <label className="flex items-start gap-2 cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={consentEnabled && useContext}
                onChange={async (e) => {
                  const next = e.target.checked;
                  if (next && !consentEnabled) {
                    await onUpdateConsent(true);
                  }
                  setUseContext(next);
                }}
                className="mt-0.5 rounded border-slate-300 text-teal-600"
              />
              <span className="text-[11px] text-slate-600">
                <b>Patient Context Consent:</b> Include only my profile, Rx, and lab history
              </span>
            </label>
          </div>

          {loading ? (
            <div className="py-8 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-sky-600" /></div>
          ) : (
            <div className="space-y-1.5 max-h-[360px] overflow-y-auto">
              {conversations.length === 0 ? (
                <p className="text-xs text-slate-400 text-center py-6">No saved chats yet. Ask a question to begin.</p>
              ) : (
                conversations.map((c) => (
                  <div
                    key={c.id}
                    className={`flex items-center justify-between gap-2 px-3 py-2 rounded-xl border text-xs cursor-pointer ${
                      activeConvId === c.id ? "bg-sky-50 border-sky-300 font-bold text-sky-950" : "bg-white border-slate-100 hover:bg-slate-50"
                    }`}
                    onClick={() => selectConversation(c.id)}
                  >
                    <span className="truncate">{c.title}</span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteConversation(c.id);
                      }}
                      title="Clear conversation"
                      className="text-slate-400 hover:text-rose-600 shrink-0"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          )}
        </aside>

        {/* Main Chat Pane */}
        <section className="lg:col-span-8 xl:col-span-9 rounded-3xl border border-slate-200 bg-white shadow-xs flex flex-col min-h-[540px]">
          <div className="bg-gradient-to-r from-slate-900 via-sky-950 to-teal-950 text-white px-5 py-4 rounded-t-3xl flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-2xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center">
                <Bot className="w-5 h-5 text-teal-300" />
              </div>
              <div>
                <h3 className="text-sm font-black">MedNexora Personal Health Assistant</h3>
                <p className="text-[11px] text-sky-200">Multilingual Care Knowledge · {useContext && consentEnabled ? "Personalized Context Active" : "General Mode"}</p>
              </div>
            </div>
            {messages.length > 0 && (
              <button
                type="button"
                onClick={handleNewConversation}
                className="text-xs font-bold px-3 py-1 rounded-xl bg-white/10 hover:bg-white/20"
              >
                Clear Screen
              </button>
            )}
          </div>

          <div className="flex-1 p-5 space-y-4 overflow-y-auto max-h-[420px]">
            {errorMsg && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">{errorMsg}</div>
            )}

            {messages.length === 0 ? (
              <div className="py-8 text-center space-y-4">
                <Sparkles className="w-9 h-9 text-teal-600 mx-auto" />
                <div>
                  <p className="text-sm font-bold text-slate-900">Ask anything about symptoms, lab reports, medicines, or hospitals</p>
                  <p className="text-xs text-slate-500 mt-1">Select English, తెలుగు, தமிழ், or हिन्दी on the left.</p>
                </div>
                <div className="flex flex-wrap gap-2 justify-center max-w-2xl mx-auto">
                  {suggested.map((q, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => handleSend(q)}
                      className="text-xs px-3 py-2 rounded-xl bg-slate-100 hover:bg-sky-50 border border-slate-200 text-slate-700 font-medium text-left"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs space-y-2 ${
                      m.role === "user"
                        ? "bg-sky-600 text-white"
                        : m.is_emergency
                        ? "bg-rose-50 border border-rose-300 text-rose-950"
                        : "bg-slate-50 border border-slate-200 text-slate-800"
                    }`}
                  >
                    {m.is_emergency && (
                      <div className="flex items-center gap-1.5 text-rose-700 font-black uppercase text-[10px]">
                        <AlertTriangle className="w-3.5 h-3.5" /> Emergency Symptoms Detected — Call 112 Immediately
                      </div>
                    )}
                    {m.role === "user" ? (
                      <p className="whitespace-pre-wrap">{m.content}</p>
                    ) : (
                      <AIMarkdownContent content={m.content} />
                    )}

                    {/* Recommended Hospitals & Available Doctors from live DB */}
                    {m.recommended_hospitals && m.recommended_hospitals.length > 0 && (
                      <div className="pt-2 border-t border-slate-200/80 space-y-1.5">
                        <p className="text-[10px] font-black uppercase tracking-wider text-teal-800">
                          Matching Specialists &amp; Open Slots ({m.suggested_department || "Care"}):
                        </p>
                        {m.recommended_hospitals.slice(0, 3).map((rec: any, i: number) => (
                          <div key={i} className="flex flex-wrap items-center justify-between gap-2 bg-white px-2.5 py-1.5 rounded-xl border border-slate-200 text-[11px]">
                            <div>
                              <b className="text-slate-900">{rec.doctor_name}</b> · {rec.specialization}
                              <span className="block text-[10px] text-slate-500">
                                {rec.hospital_name} {rec.distance_km != null ? `(${rec.distance_km} km)` : ""} · ₹{rec.consultation_fee}
                                {rec.next_available_slot ? ` · Next: ${rec.next_available_slot.slot_date} ${rec.next_available_slot.start_time}` : ""}
                              </span>
                            </div>
                            {onSelectBookingHospital && (
                              <button
                                type="button"
                                onClick={() => onSelectBookingHospital(rec.hospital_id, rec.doctor_id)}
                                className="px-2.5 py-1 rounded-lg bg-teal-600 text-white font-bold inline-flex items-center gap-1"
                              >
                                <CalendarPlus className="w-3 h-3" /> Book
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-sky-600" /> Preparing grounded response...
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="p-4 border-t border-slate-200 flex items-center gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about symptoms, medicines, lab reports, or specialist availability..."
              className="flex-1 rounded-2xl border border-slate-300 px-4 py-2.5 text-xs focus:outline-none focus:ring-2 focus:ring-sky-500/30"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="px-5 py-2.5 rounded-2xl bg-sky-600 hover:bg-sky-700 disabled:opacity-50 text-white font-black text-xs inline-flex items-center gap-1.5"
            >
              <Send className="w-3.5 h-3.5" /> Send
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
