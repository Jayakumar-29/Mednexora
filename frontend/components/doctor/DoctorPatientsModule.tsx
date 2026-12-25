"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Activity,
  AlertTriangle,
  Calendar,
  ClipboardList,
  FileText,
  FlaskConical,
  HeartPulse,
  Loader2,
  Pill,
  Plus,
  Search,
  ShieldCheck,
  Stethoscope,
  User,
} from "lucide-react";
import { api } from "@/services/api";

interface DoctorPatientsModuleProps {
  onOpenAIAssistant?: (patientId: number) => void;
}

export default function DoctorPatientsModule({ onOpenAIAssistant }: DoctorPatientsModuleProps) {
  const [patients, setPatients] = useState<any[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [search, setSearch] = useState("");
  const [filterStatus, setFilterStatus] = useState("ALL");

  const [selectedPatientId, setSelectedPatientId] = useState<number | null>(null);
  const [chart, setChart] = useState<any>(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [chartTab, setChartTab] = useState<
    "TIMELINE" | "VITALS" | "CONSULTATIONS" | "PRESCRIPTIONS" | "ALLERGIES" | "LABS"
  >("TIMELINE");

  // Add clinical record form
  const [showAddForm, setShowAddForm] = useState(false);
  const [recType, setRecType] = useState("VITAL_SIGNS");
  const [recTitle, setRecTitle] = useState("");
  const [recSummary, setRecSummary] = useState("");
  const [recCritical, setRecCritical] = useState(false);
  const [vitalsMeta, setVitalsMeta] = useState({ bp: "120/80 mmHg", hr: "76 bpm", temp: "98.6°F", spo2: "99%" });
  const [savingRecord, setSavingRecord] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadPatients = useCallback(async () => {
    setLoadingList(true);
    try {
      const res = await api.getDoctorPatients(search || undefined, filterStatus);
      const list = res.patients || [];
      setPatients(list);
      if (list.length > 0 && !selectedPatientId) {
        setSelectedPatientId(list[0].patient_id);
      }
    } catch (err: any) {
      setNotice(err.message || "Unable to fetch authorized patients.");
    } finally {
      setLoadingList(false);
    }
  }, [search, filterStatus, selectedPatientId]);

  useEffect(() => {
    loadPatients();
  }, [filterStatus]);

  const loadChart = useCallback(async (pid: number) => {
    setLoadingChart(true);
    try {
      const res = await api.getDoctorPatientDetail(pid);
      setChart(res);
    } catch (err: any) {
      setNotice(err.message || "Unable to load patient clinical chart.");
      setChart(null);
    } finally {
      setLoadingChart(false);
    }
  }, []);

  useEffect(() => {
    if (selectedPatientId) {
      loadChart(selectedPatientId);
    }
  }, [selectedPatientId, loadChart]);

  const handleSaveRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPatientId || !recTitle.trim()) return;
    setSavingRecord(true);
    try {
      await api.addDoctorPatientRecord(selectedPatientId, {
        record_type: recType,
        title: recTitle.trim(),
        summary: recSummary.trim() || undefined,
        data: recType === "VITAL_SIGNS" ? vitalsMeta : {},
        is_critical: recCritical,
      });
      setNotice("Clinical record saved & audited.");
      setRecTitle("");
      setRecSummary("");
      setRecCritical(false);
      setShowAddForm(false);
      await loadChart(selectedPatientId);
      await loadPatients();
    } catch (err: any) {
      setNotice(err.message || "Failed to save clinical record.");
    } finally {
      setSavingRecord(false);
    }
  };

  return (
    <div className="space-y-4">
      {notice && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-bold text-teal-900 flex items-center justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Authorized Patient Directory */}
        <aside className="lg:col-span-4 rounded-3xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-black text-slate-900">Authorized Patients ({patients.length})</h2>
              <p className="text-[11px] text-slate-500">Scoped to your appointments &amp; assigned cases</p>
            </div>
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
          </div>

          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && loadPatients()}
                placeholder="Search name, phone, diagnosis..."
                className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-hidden focus:ring-2 focus:ring-teal-500/30"
              />
            </div>
            <button
              type="button"
              onClick={loadPatients}
              className="px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold"
            >
              Find
            </button>
          </div>

          <div className="flex gap-1.5 flex-wrap">
            {["ALL", "ACTIVE", "COMPLETED", "ALLERGY", "FOLLOW_UP"].map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilterStatus(f)}
                className={`px-2.5 py-1 rounded-lg text-[10px] font-black border ${
                  filterStatus === f
                    ? "bg-teal-600 text-white border-teal-600"
                    : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                }`}
              >
                {f.replace("_", " ")}
              </button>
            ))}
          </div>

          <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
            {loadingList ? (
              <div className="py-10 text-center text-slate-400">
                <Loader2 className="w-5 h-5 animate-spin mx-auto" />
              </div>
            ) : patients.length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">No authorized patients match this filter.</p>
            ) : (
              patients.map((p) => (
                <button
                  key={p.patient_id}
                  type="button"
                  onClick={() => setSelectedPatientId(p.patient_id)}
                  className={`w-full text-left p-3 rounded-2xl border transition-all ${
                    selectedPatientId === p.patient_id
                      ? "border-teal-500 bg-teal-50/70 shadow-xs"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-extrabold text-slate-900">{p.full_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {p.age ? `${p.age}y` : "Age N/A"} · {p.gender || "Patient"} · {p.blood_group || "BG N/A"}
                      </p>
                    </div>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                      {p.total_visits} visit{p.total_visits === 1 ? "" : "s"}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5 flex-wrap">
                    {p.has_allergy_alert && (
                      <span className="text-[10px] font-black px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 border border-rose-200">
                        Allergy Alert
                      </span>
                    )}
                    {p.last_diagnosis && (
                      <span className="text-[10px] text-teal-800 font-semibold truncate max-w-[190px]">
                        {p.last_diagnosis}
                      </span>
                    )}
                  </div>
                </button>
              ))
            )}
          </div>
        </aside>

        {/* Right: Complete Longitudinal EHR Viewer */}
        <section className="lg:col-span-8 rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-sm">
          {loadingChart ? (
            <div className="py-20 text-center text-slate-400">
              <Loader2 className="w-6 h-6 animate-spin mx-auto text-teal-600" />
              <p className="text-xs mt-2 font-semibold">Loading authorized EHR chart...</p>
            </div>
          ) : !chart ? (
            <div className="py-20 text-center text-slate-500 text-xs">
              Select an authorized patient on the left to inspect their longitudinal health chart.
            </div>
          ) : (
            <div className="space-y-5">
              {/* Patient Header */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
                <div className="flex items-start gap-3">
                  <div className="w-12 h-12 rounded-2xl bg-slate-900 text-teal-300 flex items-center justify-center shrink-0">
                    <User className="w-6 h-6" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-lg font-black text-slate-900">{chart.profile.full_name}</h3>
                      {chart.profile.blood_group && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-50 text-rose-700 border border-rose-200">
                          {chart.profile.blood_group}
                        </span>
                      )}
                      {chart.allergies?.length > 0 && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-rose-600 text-white">
                          {chart.allergies.length} Allergy Record(s)
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">
                      {chart.profile.age ? `${chart.profile.age} yrs` : "Age N/A"} · {chart.profile.gender || "Gender N/A"} · Mobile: {chart.profile.mobile_number || "N/A"} · {chart.profile.location || "Location N/A"}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  {onOpenAIAssistant && (
                    <button
                      type="button"
                      onClick={() => onOpenAIAssistant(chart.profile.id)}
                      className="px-3 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold"
                    >
                      AI Summarize Chart
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setShowAddForm(!showAddForm)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-xs font-bold"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Clinical Entry
                  </button>
                </div>
              </div>

              {/* Add Clinical Entry Form */}
              {showAddForm && (
                <form onSubmit={handleSaveRecord} className="rounded-2xl border border-teal-200 bg-teal-50/40 p-4 space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <select
                      value={recType}
                      onChange={(e) => setRecType(e.target.value)}
                      className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold"
                    >
                      <option value="VITAL_SIGNS">Vital Signs</option>
                      <option value="ALLERGY">Allergy Record</option>
                      <option value="MEDICAL_HISTORY">Medical History</option>
                      <option value="LAB_REPORT">Laboratory Report</option>
                      <option value="DOCUMENT">Medical Document</option>
                      <option value="CONSULTATION_NOTE">Consultation Note</option>
                      <option value="FOLLOW_UP">Follow-Up Plan</option>
                    </select>
                    <input
                      type="text"
                      required
                      value={recTitle}
                      onChange={(e) => setRecTitle(e.target.value)}
                      placeholder="Entry title (e.g. Penicillin Allergy / CBC Lab)"
                      className="sm:col-span-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
                    />
                  </div>
                  {recType === "VITAL_SIGNS" && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      {(["bp", "hr", "temp", "spo2"] as const).map((vk) => (
                        <input
                          key={vk}
                          type="text"
                          value={vitalsMeta[vk]}
                          onChange={(e) => setVitalsMeta((prev) => ({ ...prev, [vk]: e.target.value }))}
                          placeholder={vk.toUpperCase()}
                          className="rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      ))}
                    </div>
                  )}
                  <textarea
                    rows={2}
                    value={recSummary}
                    onChange={(e) => setRecSummary(e.target.value)}
                    placeholder="Detailed clinical findings, units, or follow-up guidance..."
                    className="w-full rounded-xl border border-slate-300 bg-white p-2.5 text-xs"
                  />
                  <div className="flex items-center justify-between">
                    <label className="inline-flex items-center gap-2 text-xs font-bold text-rose-700">
                      <input
                        type="checkbox"
                        checked={recCritical}
                        onChange={(e) => setRecCritical(e.target.checked)}
                      />
                      Mark Critical / High-Priority Alert
                    </label>
                    <div className="flex gap-2">
                      <button type="button" onClick={() => setShowAddForm(false)} className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold">Cancel</button>
                      <button type="submit" disabled={savingRecord} className="px-4 py-1.5 rounded-xl bg-teal-600 text-white text-xs font-bold disabled:opacity-50">
                        {savingRecord ? "Saving..." : "Save Record"}
                      </button>
                    </div>
                  </div>
                </form>
              )}

              {/* Chart Sub-Tabs */}
              <div className="flex gap-1.5 overflow-x-auto pb-1">
                {[
                  { id: "TIMELINE", label: `Health Timeline (${chart.health_timeline?.length || 0})`, icon: Activity },
                  { id: "CONSULTATIONS", label: `Consultations & Dx (${chart.consultations?.length || 0})`, icon: Stethoscope },
                  { id: "PRESCRIPTIONS", label: `Prescriptions & Meds (${chart.prescriptions?.length || 0})`, icon: Pill },
                  { id: "ALLERGIES", label: `Allergies & History (${(chart.allergies?.length || 0) + (chart.medical_history?.length || 0)})`, icon: AlertTriangle },
                  { id: "VITALS", label: `Vitals (${chart.vital_signs?.length || 0})`, icon: HeartPulse },
                  { id: "LABS", label: `Labs & Docs (${(chart.lab_reports?.length || 0) + (chart.documents?.length || 0)})`, icon: FlaskConical },
                ].map((t) => {
                  const Icon = t.icon;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setChartTab(t.id as any)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap border ${
                        chartTab === t.id
                          ? "bg-slate-900 text-white border-slate-900"
                          : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span>{t.label}</span>
                    </button>
                  );
                })}
              </div>

              {/* Tab Bodies */}
              <div className="space-y-3 max-h-[460px] overflow-y-auto pr-1">
                {chartTab === "TIMELINE" && (
                  (chart.health_timeline || []).map((t: any) => (
                    <div key={t.id} className="border-l-2 border-teal-500 pl-3.5 py-1.5 space-y-0.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-extrabold text-slate-900">{t.title}</span>
                        <span className="text-[10px] font-semibold text-slate-400">{t.date_label}</span>
                      </div>
                      <p className="text-xs text-slate-600">{t.detail}</p>
                    </div>
                  ))
                )}

                {chartTab === "CONSULTATIONS" && (
                  (chart.consultations || []).map((c: any) => (
                    <div key={c.id} className="rounded-2xl border border-slate-200 p-3.5 space-y-1">
                      <div className="flex justify-between text-xs">
                        <b className="text-slate-900">{c.appointment_code} · {c.appointment_type}</b>
                        <span className="text-slate-500">{c.scheduled_date} {c.scheduled_time}</span>
                      </div>
                      <p className="text-xs text-teal-800 font-semibold">Diagnosis: {c.diagnosis || "Pending evaluation"}</p>
                      {c.symptoms && <p className="text-xs text-slate-600">Symptoms: {c.symptoms}</p>}
                      {c.consultation_instructions && <p className="text-xs text-sky-700">Instructions: {c.consultation_instructions}</p>}
                    </div>
                  ))
                )}

                {chartTab === "PRESCRIPTIONS" && (
                  (chart.prescriptions || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-6 text-center">No digital prescriptions recorded yet.</p>
                  ) : (
                    chart.prescriptions.map((rx: any) => (
                      <div key={rx.appointment_id} className="rounded-2xl border border-slate-200 p-3.5 space-y-2">
                        <div className="flex justify-between text-xs">
                          <b className="text-slate-900">{rx.prescription_id} · {rx.diagnosis}</b>
                          <span className="text-slate-500">{rx.date}</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {(rx.medications || []).map((m: any, idx: number) => (
                            <span key={idx} className="px-2.5 py-1 rounded-xl bg-teal-50 border border-teal-200 text-[11px] font-bold text-teal-900">
                              {m.name} ({m.dosage} · {m.frequency} · {m.duration})
                            </span>
                          ))}
                        </div>
                      </div>
                    ))
                  )
                )}

                {chartTab === "ALLERGIES" && (
                  [...(chart.allergies || []), ...(chart.medical_history || []), ...(chart.consultation_notes || [])].length === 0 ? (
                    <p className="text-xs text-slate-500 py-6 text-center">No allergy, history, or clinical notes recorded yet.</p>
                  ) : (
                    [...(chart.allergies || []), ...(chart.medical_history || []), ...(chart.consultation_notes || [])].map((r: any) => (
                      <div key={r.id} className={`rounded-2xl border p-3.5 ${r.record_type === "ALLERGY" ? "border-rose-200 bg-rose-50/60" : "border-slate-200 bg-white"}`}>
                        <div className="flex justify-between text-xs">
                          <b className="text-slate-900">[{r.record_type.replace("_", " ")}] {r.title}</b>
                          <span className="text-slate-400">{r.created_at}</span>
                        </div>
                        <p className="text-xs text-slate-600 mt-1">{r.summary}</p>
                      </div>
                    ))
                  )
                )}

                {chartTab === "VITALS" && (
                  (chart.vital_signs || []).length === 0 ? (
                    <p className="text-xs text-slate-500 py-6 text-center">No vital sign records saved yet.</p>
                  ) : (
                    chart.vital_signs.map((v: any) => (
                      <div key={v.id} className="rounded-2xl border border-slate-200 p-3.5 space-y-1.5">
                        <div className="flex justify-between text-xs">
                          <b className="text-slate-900">{v.title}</b>
                          <span className="text-slate-400">{v.created_at}</span>
                        </div>
                        <div className="flex flex-wrap gap-2 text-xs">
                          {Object.entries(v.data || {}).map(([k, val]) => (
                            <span key={k} className="px-2.5 py-1 rounded-lg bg-slate-100 font-bold text-slate-800">
                              {k.toUpperCase()}: {String(val)}
                            </span>
                          ))}
                        </div>
                        {v.summary && <p className="text-xs text-slate-600">{v.summary}</p>}
                      </div>
                    ))
                  )
                )}

                {chartTab === "LABS" && (
                  [...(chart.lab_reports || []), ...(chart.documents || []), ...(chart.follow_ups || [])].length === 0 ? (
                    <p className="text-xs text-slate-500 py-6 text-center">No lab reports, documents, or follow-ups recorded yet.</p>
                  ) : (
                    [...(chart.lab_reports || []), ...(chart.documents || []), ...(chart.follow_ups || [])].map((item: any, idx: number) => (
                      <div key={idx} className="rounded-2xl border border-slate-200 p-3.5">
                        <div className="flex justify-between text-xs">
                          <b className="text-slate-900">{item.title || `Follow-Up (${item.follow_up_date})`}</b>
                          <span className="text-slate-400">{item.created_at || item.status}</span>
                        </div>
                        <p className="text-xs text-slate-600 mt-1">{item.summary || item.notes}</p>
                      </div>
                    ))
                  )
                )}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
