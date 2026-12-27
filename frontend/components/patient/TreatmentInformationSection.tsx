"use client";

import React from "react";
import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  FileText,
  FlaskConical,
  HeartPulse,
  ShieldAlert,
  Stethoscope,
} from "lucide-react";

interface ClinicalEntryRecord {
  id: string;
  raw_id?: number;
  source?: string;
  record_type: string;
  title: string;
  summary?: string | null;
  doctor_name?: string | null;
  doctor_id?: number | null;
  is_critical?: boolean;
  data?: Record<string, any> | null;
  created_at?: string | null;
}

const TYPE_META: Record<
  string,
  { label: string; icon: any; badge: string; border: string; iconBg: string }
> = {
  VITAL_SIGNS: {
    label: "Vital Signs",
    icon: HeartPulse,
    badge: "bg-teal-50 text-teal-800 border-teal-200",
    border: "border-teal-200/80 hover:border-teal-300",
    iconBg: "bg-teal-600 text-white",
  },
  ALLERGY: {
    label: "Allergy Alert",
    icon: ShieldAlert,
    badge: "bg-rose-50 text-rose-800 border-rose-200",
    border: "border-rose-200/90 hover:border-rose-300",
    iconBg: "bg-rose-600 text-white",
  },
  LAB_REPORT: {
    label: "Lab Report",
    icon: FlaskConical,
    badge: "bg-indigo-50 text-indigo-800 border-indigo-200",
    border: "border-indigo-200/80 hover:border-indigo-300",
    iconBg: "bg-indigo-600 text-white",
  },
  MEDICAL_HISTORY: {
    label: "Medical History",
    icon: ClipboardList,
    badge: "bg-slate-100 text-slate-800 border-slate-200",
    border: "border-slate-200 hover:border-slate-300",
    iconBg: "bg-slate-700 text-white",
  },
  CONSULTATION_NOTE: {
    label: "Consultation Note",
    icon: Stethoscope,
    badge: "bg-sky-50 text-sky-800 border-sky-200",
    border: "border-sky-200/80 hover:border-sky-300",
    iconBg: "bg-sky-600 text-white",
  },
  FOLLOW_UP: {
    label: "Follow-Up Plan",
    icon: CalendarClock,
    badge: "bg-amber-50 text-amber-900 border-amber-200",
    border: "border-amber-200/80 hover:border-amber-300",
    iconBg: "bg-amber-600 text-white",
  },
  DOCUMENT: {
    label: "Medical Document",
    icon: FileText,
    badge: "bg-cyan-50 text-cyan-800 border-cyan-200",
    border: "border-cyan-200/80 hover:border-cyan-300",
    iconBg: "bg-cyan-600 text-white",
  },
};

function formatDateLabel(raw?: string | null): string {
  if (!raw) return "Just uploaded";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function TreatmentInformationSection({
  records,
}: {
  records: ClinicalEntryRecord[];
}) {
  // Strictly show ONLY completed clinical entries uploaded by a doctor
  const doctorUploadedEntries = (records || []).filter(
    (r) => r.source === "CLINICAL_RECORD" && Boolean(r.doctor_id || r.doctor_name)
  );

  // If no doctor has completed uploading a clinical entry yet, keep this region hidden
  if (doctorUploadedEntries.length === 0) {
    return null;
  }

  return (
    <section
      id="treatment_information"
      className="rounded-3xl border border-teal-200/80 bg-white shadow-sm overflow-hidden"
    >
      {/* Header matching Patient Dashboard aesthetic */}
      <div className="bg-gradient-to-r from-slate-900 via-teal-950 to-sky-950 px-5 py-4 text-white flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center">
            <Activity className="w-5 h-5 text-teal-300" />
          </div>
          <div>
            <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-teal-300">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>Doctor-Verified Clinical Updates</span>
            </div>
            <h2 className="text-base sm:text-lg font-black tracking-tight">
              Treatment Information
            </h2>
          </div>
        </div>
        <span className="px-3 py-1 rounded-full bg-white/10 border border-white/15 text-[11px] font-extrabold text-teal-200">
          {doctorUploadedEntries.length} Uploaded{" "}
          {doctorUploadedEntries.length === 1 ? "Entry" : "Entries"}
        </span>
      </div>

      {/* Cards Grid */}
      <div className="p-5 grid grid-cols-1 md:grid-cols-2 gap-4 bg-gradient-to-b from-teal-50/30 to-white">
        {doctorUploadedEntries.map((entry) => {
          const meta = TYPE_META[entry.record_type] || {
            label: (entry.record_type || "Clinical Entry").replace(/_/g, " "),
            icon: Activity,
            badge: "bg-slate-100 text-slate-800 border-slate-200",
            border: "border-slate-200",
            iconBg: "bg-slate-800 text-white",
          };
          const Icon = meta.icon;
          const vitalsData =
            entry.record_type === "VITAL_SIGNS" && entry.data && typeof entry.data === "object"
              ? Object.entries(entry.data).filter(([, v]) => String(v || "").trim() !== "")
              : [];

          return (
            <div
              key={entry.id}
              className={`rounded-2xl border bg-white p-4 shadow-2xs transition-all space-y-2.5 ${
                entry.is_critical
                  ? "border-rose-300 ring-1 ring-rose-100"
                  : meta.border
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2.5 min-w-0">
                  <div className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 ${meta.iconBg}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-black uppercase border ${meta.badge}`}>
                        {meta.label}
                      </span>
                      {entry.is_critical && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black uppercase bg-rose-600 text-white">
                          <AlertTriangle className="w-2.5 h-2.5" /> Critical
                        </span>
                      )}
                    </div>
                    <h3 className="text-sm font-black text-slate-900 mt-1 truncate">
                      {entry.title}
                    </h3>
                  </div>
                </div>
                <span className="text-[10px] font-semibold text-slate-400 whitespace-nowrap shrink-0">
                  {formatDateLabel(entry.created_at)}
                </span>
              </div>

              {/* Vital Signs structured chips */}
              {vitalsData.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {vitalsData.map(([k, v]) => (
                    <span
                      key={k}
                      className="px-2.5 py-1 rounded-xl bg-teal-50 border border-teal-200 text-[11px] font-bold text-teal-900"
                    >
                      {k.toUpperCase()}: <b className="text-slate-900">{String(v)}</b>
                    </span>
                  ))}
                </div>
              )}

              {entry.summary && (
                <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 rounded-xl px-3 py-2 border border-slate-100">
                  {entry.summary}
                </p>
              )}

              <div className="pt-1 flex items-center justify-between text-[11px] text-slate-500 border-t border-slate-100">
                <span className="inline-flex items-center gap-1.5 font-bold text-teal-800">
                  <Stethoscope className="w-3.5 h-3.5 text-teal-600" />
                  Uploaded by {entry.doctor_name ? `Dr. ${entry.doctor_name.replace(/^Dr\.?\s*/i, "")}` : "Attending Doctor"}
                </span>
                <span className="text-[10px] font-bold uppercase text-emerald-700 inline-flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3" /> Verified
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
