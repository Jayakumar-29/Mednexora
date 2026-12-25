"use client";

import React, { useEffect, useState } from "react";
import { BookOpen, Loader2, Send, ShieldCheck, Sparkles, Stethoscope } from "lucide-react";
import { api } from "@/services/api";

interface DoctorAIAssistantModuleProps {
  initialPatientId?: number | null;
}

const MODES = [
  { id: "CLINICAL_QUERY", label: "Clinical Guideline & Query" },
  { id: "PATIENT_SUMMARY", label: "Summarize Patient History" },
  { id: "DIFFERENTIAL", label: "Differential Diagnosis Ref" },
  { id: "DRUG_INTERACTION", label: "Medicine & Drug Interactions" },
  { id: "CONSULTATION_NOTE", label: "Draft SOAP Consultation Note" },
  { id: "DISCHARGE_SUMMARY", label: "Draft Discharge Summary" },
  { id: "TERMINOLOGY", label: "Terminology Explanation" },
];

export default function DoctorAIAssistantModule({ initialPatientId = null }: DoctorAIAssistantModuleProps) {
  const [patients, setPatients] = useState<any[]>([]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>(initialPatientId ? String(initialPatientId) : "");
  const [mode, setMode] = useState("CLINICAL_QUERY");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getDoctorPatients(undefined, "ALL")
      .then((res) => setPatients(res.patients || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (initialPatientId) {
      setSelectedPatientId(String(initialPatientId));
      setMode("PATIENT_SUMMARY");
    }
  }, [initialPatientId]);

  const handleSubmit = async (e?: React.FormEvent, overrideQuery?: string) => {
    if (e) e.preventDefault();
    const qText = (overrideQuery ?? query).trim();
    if (!qText) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.askDoctorAICopilot({
        query: qText,
        mode,
        patient_id: selectedPatientId ? Number(selectedPatientId) : undefined,
      });
      setResponse(res);
    } catch (err: any) {
      setError(err.message || "AI Clinical Copilot request failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-3xl bg-gradient-to-br from-slate-900 via-sky-950 to-teal-950 text-white p-6 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-teal-300">
              <Sparkles className="w-4 h-4" />
              <span>RAG-GROUNDED AI MEDICAL ASSISTANT FOR PHYSICIANS</span>
            </div>
            <h2 className="text-xl font-black mt-1">Clinician Decision Support &amp; Documentation Copilot</h2>
            <p className="text-xs text-slate-300">
              Retrieves authorized patient EHR charts + 433-Issue Clinical Reference + Medicine Safety Guide with verified citations.
            </p>
          </div>
          <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-white/10 border border-white/20 text-[11px] font-bold text-teal-200">
            <ShieldCheck className="w-3.5 h-3.5" /> Decision Support Only
          </span>
        </div>

        <form onSubmit={(e) => handleSubmit(e)} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              className="rounded-xl bg-white/10 border border-white/20 px-3 py-2 text-xs font-bold text-white"
            >
              {MODES.map((m) => (
                <option className="text-slate-900" key={m.id} value={m.id}>{m.label}</option>
              ))}
            </select>
            <select
              value={selectedPatientId}
              onChange={(e) => setSelectedPatientId(e.target.value)}
              className="rounded-xl bg-white/10 border border-white/20 px-3 py-2 text-xs font-bold text-white"
            >
              <option className="text-slate-900" value="">No specific patient chart (Knowledge RAG only)</option>
              {patients.map((p) => (
                <option className="text-slate-900" key={p.patient_id} value={p.patient_id}>
                  EHR Context: {p.full_name} ({p.last_diagnosis || "Authorized"})
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about differentials, drug interactions, guidelines, or paste findings to draft consultation/discharge note..."
              className="flex-1 rounded-xl bg-white/10 border border-white/20 px-4 py-2.5 text-xs text-white placeholder-slate-400 focus:outline-hidden"
            />
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="px-5 py-2.5 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 font-black text-xs inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              <span>{loading ? "Synthesizing..." : "Query Copilot"}</span>
            </button>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {[
              "Summarize patient history and medications",
              "Chest tightness differential and red-flag workup",
              "Paracetamol + NSAID safety and gastric protection",
              "Draft SOAP consultation note for persistent fever",
            ].map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => { setQuery(q); handleSubmit(undefined, q); }}
                className="text-[11px] px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-teal-100 border border-white/15"
              >
                {q}
              </button>
            ))}
          </div>
        </form>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-bold text-rose-800">{error}</div>
      )}

      {response && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-8 rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Stethoscope className="w-4 h-4 text-teal-600" />
                <h3 className="text-sm font-black text-slate-900">
                  {response.matched_issue || "Clinical Decision Support Output"}
                </h3>
              </div>
              <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
                {response.provider} · {response.department}
              </span>
            </div>

            <pre className="whitespace-pre-wrap font-sans text-xs text-slate-800 leading-relaxed bg-slate-50 p-4 rounded-2xl border border-slate-100">
              {response.reply}
            </pre>

            {response.differentials?.length > 0 && (
              <div>
                <p className="text-[11px] font-black uppercase text-slate-600 mb-1.5">Related Differential References</p>
                <div className="flex flex-wrap gap-1.5">
                  {response.differentials.map((d: string, i: number) => (
                    <span key={i} className="px-2.5 py-1 rounded-lg bg-sky-50 border border-sky-200 text-[11px] font-semibold text-sky-900">{d}</span>
                  ))}
                </div>
              </div>
            )}

            <p className="text-[11px] font-semibold text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">
              {response.disclaimer}
            </p>
          </div>

          <div className="lg:col-span-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5">
              <BookOpen className="w-4 h-4 text-indigo-600" />
              <h3 className="text-sm font-black text-slate-900">Verified Citations ({response.citations?.length || 0})</h3>
            </div>
            <div className="space-y-2.5">
              {(response.citations || []).map((c: any, idx: number) => (
                <div key={idx} className="rounded-2xl border border-slate-200 bg-slate-50 p-3 space-y-1">
                  <p className="text-[11px] font-black text-indigo-800">[Ref {idx + 1}] {c.source}</p>
                  <p className="text-[11px] font-bold text-slate-900">{c.reference}</p>
                  <p className="text-[11px] text-slate-600">{c.snippet}</p>
                </div>
              ))}
            </div>
            {response.follow_up_suggestion && (
              <div className="rounded-2xl border border-teal-200 bg-teal-50 p-3 text-[11px] text-teal-900">
                <b>Follow-Up Guidance:</b> {response.follow_up_suggestion}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
