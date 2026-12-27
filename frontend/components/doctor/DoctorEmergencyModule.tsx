"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRightLeft,
  Building2,
  CheckCircle2,
  Clock,
  HeartPulse,
  Loader2,
  Lock,
  PhoneCall,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  UserCheck,
  X,
  XCircle,
} from "lucide-react";
import { api } from "@/services/api";

const EMERGENCY_STATUSES = [
  "REQUESTED",
  "ACKNOWLEDGED",
  "UNDER_ASSESSMENT",
  "ACCEPTED",
  "IN_TREATMENT",
  "TRANSFERRED",
  "COMPLETED",
  "CANCELLED",
  "New",
  "Under Triage",
  "Assigned",
  "Under Treatment",
  "Stabilized",
  "Transferred",
  "Completed",
];

const QUICK_DECLINE_REASONS = [
  "Outside my clinical specialization",
  "Currently in active surgery / critical procedure",
  "At maximum emergency caseload capacity",
  "Shift ending — immediate on-call handoff needed",
  "Requires dedicated Trauma / ICU specialist",
];

type QueueTab = "ACTIVE" | "IN_TREATMENT" | "DECLINED_TRANSFERRED" | "ALL";

interface TransferDoctor {
  id: number;
  full_name: string;
  specialization: string;
  qualification: string;
  status: string;
  is_available: boolean;
  experience_years: number;
}

const STEP_ORDER = ["REQUESTED", "ACKNOWLEDGED", "ACCEPTED", "IN_TREATMENT", "COMPLETED"];

function statusStepIndex(status?: string): number {
  const s = (status || "").toUpperCase();
  if (s === "COMPLETED" || s === "DISCHARGED") return 4;
  if (s === "IN_TREATMENT" || s === "UNDER TREATMENT" || s === "STABILIZED" || s === "ADMITTED") return 3;
  if (s === "ACCEPTED" || s === "ASSIGNED") return 2;
  if (s === "ACKNOWLEDGED" || s === "UNDER_ASSESSMENT" || s === "UNDER TRIAGE" || s === "TRIAGED" || s === "ARRIVED") return 1;
  return 0;
}

export default function DoctorEmergencyModule({ onSyncTrigger }: { onSyncTrigger?: () => void }) {
  const [emergencies, setEmergencies] = useState<any[]>([]);
  const [resources, setResources] = useState<any>(null);
  const [hospitalDoctors, setHospitalDoctors] = useState<TransferDoctor[]>([]);
  const [transferHospitalName, setTransferHospitalName] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<QueueTab>("ACTIVE");
  const [actionBusyId, setActionBusyId] = useState<number | null>(null);

  const [showIntake, setShowIntake] = useState(false);
  const [editingCase, setEditingCase] = useState<any>(null);
  const [declineCase, setDeclineCase] = useState<any>(null);
  const [declineReason, setDeclineReason] = useState("");
  const [transferCase, setTransferCase] = useState<any>(null);
  const [selectedTransferDocId, setSelectedTransferDocId] = useState<number | null>(null);
  const [transferNotes, setTransferNotes] = useState("");
  const [transferSearch, setTransferSearch] = useState("");

  const [notice, setNotice] = useState<{ type: "ok" | "err" | "warn"; text: string } | null>(null);

  const [intake, setIntake] = useState({
    patient_name: "",
    patient_phone: "",
    patient_symptoms: "",
    priority: "CRITICAL",
    allergies: "",
    medical_history: "",
    triage_assessment: "",
    specialist_coordination: "",
    bp: "110/70",
    hr: "105",
    spo2: "94%",
    temp: "99.1°F",
    recalculate_queue: true,
  });

  const [triageForm, setTriageForm] = useState({
    arrival_status: "Under Treatment",
    priority: "CRITICAL",
    triage_assessment: "",
    allergies: "",
    medical_history: "",
    specialist_coordination: "",
    resolution_notes: "",
    recalculate_queue: true,
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [emgRes, docRes] = await Promise.all([
        api.getDoctorEmergenciesPortal(true),
        api.getDoctorEmergencyTransferDoctors().catch(() => ({
          hospital_id: null,
          hospital_name: null,
          doctors: [],
        })),
      ]);
      setEmergencies(emgRes.emergencies || []);
      setResources(emgRes.hospital_resources || null);
      setHospitalDoctors(docRes.doctors || []);
      setTransferHospitalName(docRes.hospital_name || emgRes.hospital_resources?.hospital_name || "Current Hospital");
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Failed to load emergency command center." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const counts = useMemo(() => {
    let active = 0;
    let inTreatment = 0;
    let declinedTransferred = 0;
    for (const ec of emergencies) {
      const st = (ec.status || ec.arrival_status || "").toUpperCase();
      const closed = ["COMPLETED", "CANCELLED", "DISCHARGED"].includes(st);
      if (ec.declined_by_current_doctor || ec.transferred_out_by_current_doctor || st === "TRANSFERRED") {
        declinedTransferred += 1;
      } else if (["ACCEPTED", "IN_TREATMENT"].includes(st)) {
        inTreatment += 1;
      } else if (!closed) {
        active += 1;
      }
    }
    return { active, inTreatment, declinedTransferred, total: emergencies.length };
  }, [emergencies]);

  const visibleCases = useMemo(() => {
    return emergencies.filter((ec) => {
      const st = (ec.status || ec.arrival_status || "").toUpperCase();
      const closed = ["COMPLETED", "CANCELLED", "DISCHARGED"].includes(st);
      const isDeclinedOrOut = Boolean(ec.declined_by_current_doctor || ec.transferred_out_by_current_doctor || st === "TRANSFERRED");

      if (activeTab === "ACTIVE") return !closed && !isDeclinedOrOut && !["ACCEPTED", "IN_TREATMENT"].includes(st);
      if (activeTab === "IN_TREATMENT") return !closed && !isDeclinedOrOut && ["ACCEPTED", "IN_TREATMENT"].includes(st);
      if (activeTab === "DECLINED_TRANSFERRED") return isDeclinedOrOut;
      return true;
    });
  }, [emergencies, activeTab]);

  const filteredTransferDoctors = useMemo(() => {
    const q = transferSearch.trim().toLowerCase();
    if (!q) return hospitalDoctors;
    return hospitalDoctors.filter(
      (d) =>
        d.full_name.toLowerCase().includes(q) ||
        d.specialization.toLowerCase().includes(q) ||
        d.qualification.toLowerCase().includes(q)
    );
  }, [hospitalDoctors, transferSearch]);

  const handleIntakeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.intakeDoctorEmergency({
        patient_name: intake.patient_name,
        patient_phone: intake.patient_phone,
        patient_symptoms: intake.patient_symptoms,
        priority: intake.priority,
        allergies: intake.allergies || undefined,
        medical_history: intake.medical_history || undefined,
        triage_assessment: intake.triage_assessment || undefined,
        specialist_coordination: intake.specialist_coordination || undefined,
        vital_signs: { bp: intake.bp, hr: intake.hr, spo2: intake.spo2, temp: intake.temp },
        recalculate_queue: intake.recalculate_queue,
      });
      setNotice({ type: "ok", text: res.message });
      setShowIntake(false);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Emergency intake failed." });
    }
  };

  const openTriage = (ec: any) => {
    setEditingCase(ec);
    setTriageForm({
      arrival_status: EMERGENCY_STATUSES.includes(ec.arrival_status) ? ec.arrival_status : "Under Triage",
      priority: ec.priority || "CRITICAL",
      triage_assessment: ec.triage_assessment || "",
      allergies: ec.allergies || "",
      medical_history: ec.medical_history || "",
      specialist_coordination: ec.specialist_coordination || "",
      resolution_notes: ec.resolution_notes || "",
      recalculate_queue: true,
    });
  };

  const handleTriageSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCase) return;
    try {
      const res = await api.updateDoctorEmergencyStatus(editingCase.id, triageForm);
      setNotice({
        type: "ok",
        text: `Emergency ${res.case_id} updated to ${res.arrival_status}. Recalculated ${res.recalculated_count} wait estimate(s) & notified ${res.patients_notified} patient(s).`,
      });
      setEditingCase(null);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Failed to update emergency triage." });
    }
  };

  const runDirectAction = async (ec: any, action: string) => {
    setActionBusyId(ec.id);
    try {
      const res = await api.performDoctorEmergencyAction(ec.id, {
        action,
        recalculate_queue: true,
      });
      setNotice({ type: "ok", text: res.message || `Updated emergency ${ec.case_id}` });
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Emergency action failed." });
    } finally {
      setActionBusyId(null);
    }
  };

  const submitDecline = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!declineCase || declineReason.trim().length < 3) {
      setNotice({ type: "warn", text: "Please select or enter a clinical reason (min 3 characters)." });
      return;
    }
    setActionBusyId(declineCase.id);
    try {
      const res = await api.performDoctorEmergencyAction(declineCase.id, {
        action: "DECLINE",
        reason: declineReason.trim(),
        recalculate_queue: true,
      });
      setNotice({
        type: "warn",
        text: res.message || `Case ${declineCase.case_id} declined and moved to Declined / Transferred history.`,
      });
      setDeclineCase(null);
      setDeclineReason("");
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Decline action failed." });
    } finally {
      setActionBusyId(null);
    }
  };

  const submitTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transferCase || !selectedTransferDocId) {
      setNotice({ type: "warn", text: "Please choose a doctor from the same hospital." });
      return;
    }
    setActionBusyId(transferCase.id);
    try {
      const res = await api.performDoctorEmergencyAction(transferCase.id, {
        action: "TRANSFER",
        target_doctor_id: selectedTransferDocId,
        transfer_notes: transferNotes.trim() || "Transferred for immediate specialist emergency evaluation",
        recalculate_queue: true,
      });
      setNotice({
        type: "ok",
        text: res.message || `Case ${transferCase.case_id} transferred within ${transferHospitalName}.`,
      });
      setTransferCase(null);
      setSelectedTransferDocId(null);
      setTransferNotes("");
      setTransferSearch("");
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Transfer failed." });
    } finally {
      setActionBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Live Feedback Banner */}
      {notice && (
        <div
          className={`rounded-2xl border px-4 py-3 text-xs font-bold flex items-center justify-between gap-3 shadow-sm ${
            notice.type === "ok"
              ? "border-emerald-300 bg-emerald-50 text-emerald-950"
              : notice.type === "warn"
              ? "border-amber-300 bg-amber-50 text-amber-950"
              : "border-rose-300 bg-rose-50 text-rose-950"
          }`}
        >
          <span className="inline-flex items-center gap-2">
            {notice.type === "ok" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
            )}
            {notice.text}
          </span>
          <button type="button" onClick={() => setNotice(null)} className="underline text-[11px] shrink-0">
            Dismiss
          </button>
        </div>
      )}

      {/* Futuristic Emergency Command Center Banner */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-950 via-[#1f0a16] to-slate-950 text-white p-6 shadow-2xl border border-rose-500/30">
        <div className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-rose-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -left-24 h-64 w-64 rounded-full bg-cyan-500/15 blur-3xl" />

        <div className="relative flex flex-wrap items-center justify-between gap-5">
          <div className="space-y-2.5">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-rose-500/15 border border-rose-400/30 text-[10px] font-black uppercase tracking-[0.18em] text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-400 animate-pulse" />
              <span>Emergency Command Center · Live Sync</span>
            </div>
            <h2 className="text-xl sm:text-2xl font-black tracking-tight flex items-center gap-2.5">
              <ShieldAlert className="w-6 h-6 text-rose-400" />
              {resources?.hospital_name || "Hospital Emergency Command"}
            </h2>
            <div className="flex flex-wrap gap-2 text-[11px] font-bold">
              <span className="px-2.5 py-1 rounded-xl bg-white/10 border border-white/10 backdrop-blur-sm">
                ER Bay: {resources?.emergency_available !== false ? "24/7 Active" : "Verify"}
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-white/10 border border-white/10">
                ICU: {resources?.icu_available !== false ? "Ready" : "On Call"}
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-white/10 border border-white/10">
                Ambulance: {resources?.ambulance_available !== false ? "Standby" : "External"}
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-white/10 border border-white/10">
                Blood Bank: {resources?.blood_bank_available !== false ? "Available" : "Referral"}
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-cyan-500/15 border border-cyan-400/30 text-cyan-200 inline-flex items-center gap-1">
                <Lock className="w-3 h-3" /> {hospitalDoctors.length} Same-Hospital Doctors
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-white/10 border border-white/10">
                Beds: {resources?.total_beds ?? "—"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setShowIntake(true)}
              className="px-4 py-2.5 rounded-2xl bg-gradient-to-r from-rose-600 to-pink-600 hover:from-rose-500 hover:to-pink-500 text-white text-xs font-black inline-flex items-center gap-1.5 shadow-lg shadow-rose-900/40 transition-all"
            >
              <Plus className="w-4 h-4" /> Admit Emergency Case
            </button>
            <button
              type="button"
              onClick={load}
              className="p-2.5 rounded-2xl bg-white/10 hover:bg-white/20 border border-white/15 transition-all"
              title="Refresh Emergency Command Center"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Live Telemetry Counters & Queue Tabs */}
        <div className="relative mt-5 pt-4 border-t border-white/10 flex flex-wrap gap-2">
          {[
            { id: "ACTIVE", label: "Incoming / Action Needed", count: counts.active, dot: "bg-rose-400" },
            { id: "IN_TREATMENT", label: "Accepted & Active Care", count: counts.inTreatment, dot: "bg-emerald-400" },
            { id: "DECLINED_TRANSFERRED", label: "Declined / Transferred", count: counts.declinedTransferred, dot: "bg-amber-400" },
            { id: "ALL", label: "All Hospital Cases", count: counts.total, dot: "bg-cyan-400" },
          ].map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as QueueTab)}
                className={`px-3.5 py-2 rounded-2xl text-xs font-extrabold inline-flex items-center gap-2 transition-all border ${
                  active
                    ? "bg-white text-slate-950 border-white shadow-lg"
                    : "bg-white/5 text-slate-200 border-white/15 hover:bg-white/10"
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${tab.dot}`} />
                <span>{tab.label}</span>
                <span
                  className={`px-1.5 py-0.5 rounded-lg text-[10px] font-black ${
                    active ? "bg-slate-900 text-white" : "bg-white/15 text-white"
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Cases Board */}
      <div className="rounded-3xl border border-slate-200/90 bg-gradient-to-b from-slate-900/[0.03] to-white p-5 shadow-sm space-y-4">
        {loading ? (
          <div className="py-16 text-center space-y-2">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-rose-600" />
            <p className="text-xs font-bold text-slate-500">Synchronizing live emergency telemetry...</p>
          </div>
        ) : visibleCases.length === 0 ? (
          <div className="py-14 text-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/70 space-y-1">
            <ShieldCheck className="w-8 h-8 mx-auto text-emerald-500" />
            <p className="text-sm font-black text-slate-800">
              {activeTab === "ACTIVE"
                ? "All incoming emergency cases are handled."
                : activeTab === "DECLINED_TRANSFERRED"
                ? "No declined or transferred cases recorded."
                : "No emergency cases in this queue."}
            </p>
            <p className="text-xs text-slate-500">
              {activeTab === "ACTIVE"
                ? "Cases you decline or transfer automatically move to the Declined / Transferred tab."
                : "Use the tabs above to inspect other queues."}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {visibleCases.map((ec) => {
              const st = (ec.status || ec.arrival_status || "REQUESTED").toUpperCase();
              const isCritical = (ec.priority || "").toUpperCase() === "CRITICAL";
              const isDeclinedByMe = Boolean(ec.declined_by_current_doctor);
              const isTransferredOut = Boolean(ec.transferred_out_by_current_doctor);
              const stepIdx = statusStepIndex(st);
              const busy = actionBusyId === ec.id;

              return (
                <div
                  key={ec.id}
                  className={`group relative overflow-hidden rounded-3xl border bg-slate-950 text-white p-5 shadow-xl transition-all hover:-translate-y-0.5 ${
                    isDeclinedByMe || isTransferredOut
                      ? "border-amber-500/40"
                      : isCritical
                      ? "border-rose-500/50 shadow-rose-950/20"
                      : "border-cyan-500/30"
                  }`}
                >
                  {/* Luminous top accent bar */}
                  <div
                    className={`absolute inset-x-0 top-0 h-1 ${
                      isDeclinedByMe || isTransferredOut
                        ? "bg-gradient-to-r from-amber-500 via-orange-400 to-amber-500"
                        : isCritical
                        ? "bg-gradient-to-r from-rose-500 via-pink-500 to-red-500"
                        : "bg-gradient-to-r from-cyan-400 via-teal-400 to-emerald-400"
                    }`}
                  />

                  <div className="space-y-3.5">
                    {/* Header Row */}
                    <div className="flex items-start justify-between gap-3">
                      <div className="space-y-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="px-2.5 py-0.5 rounded-lg bg-gradient-to-r from-rose-600 to-pink-600 text-white text-[10px] font-black tracking-wider font-mono">
                            {ec.case_id}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-black border ${
                              isCritical
                                ? "bg-rose-500/15 text-rose-300 border-rose-400/40"
                                : "bg-amber-500/15 text-amber-300 border-amber-400/40"
                            }`}
                          >
                            {ec.priority || "EMERGENCY"}
                          </span>
                          {isDeclinedByMe && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-amber-500/20 text-amber-200 border border-amber-400/40">
                              DECLINED BY YOU
                            </span>
                          )}
                          {isTransferredOut && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-cyan-500/20 text-cyan-200 border border-cyan-400/40">
                              TRANSFERRED
                            </span>
                          )}
                        </div>
                        <h3 className="text-base font-black tracking-tight text-white truncate">
                          {ec.patient_name}
                        </h3>
                        <p className="text-[11px] text-slate-400 flex flex-wrap items-center gap-2">
                          <span className="inline-flex items-center gap-1">
                            <PhoneCall className="w-3 h-3 text-cyan-400" /> {ec.patient_phone}
                          </span>
                          <span>·</span>
                          <span className="inline-flex items-center gap-1">
                            <Clock className="w-3 h-3 text-slate-500" /> {ec.created_at}
                          </span>
                        </p>
                      </div>

                      <div className="text-right shrink-0 space-y-1">
                        <span className="inline-block px-3 py-1 rounded-xl bg-white/10 border border-white/15 text-[10px] font-black tracking-wider uppercase text-cyan-200">
                          {st.replace(/_/g, " ")}
                        </span>
                        {ec.assigned_doctor_name && (
                          <p className="text-[10px] text-emerald-300 font-bold">
                            Assigned: Dr. {ec.assigned_doctor_name.replace(/^Dr\.?\s*/i, "")}
                          </p>
                        )}
                      </div>
                    </div>

                    {/* Futuristic 5-Step Progress Track */}
                    {!isDeclinedByMe && (
                      <div className="grid grid-cols-5 gap-1">
                        {STEP_ORDER.map((label, i) => (
                          <div key={label} className="space-y-1">
                            <div
                              className={`h-1.5 rounded-full transition-all ${
                                i <= stepIdx
                                  ? "bg-gradient-to-r from-cyan-400 to-emerald-400 shadow-[0_0_8px_rgba(45,212,191,0.5)]"
                                  : "bg-white/10"
                              }`}
                            />
                            <p className={`text-[8px] font-black tracking-wider text-center uppercase truncate ${i <= stepIdx ? "text-teal-300" : "text-slate-600"}`}>
                              {label.replace("_", " ")}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Category & Departments */}
                    <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-bold">
                      {ec.emergency_category && (
                        <span className="px-2.5 py-0.5 rounded-lg bg-rose-500/15 border border-rose-400/25 text-rose-200">
                          {ec.emergency_category}
                        </span>
                      )}
                      {(ec.relevant_departments || []).map((d: string) => (
                        <span key={d} className="px-2 py-0.5 rounded-lg bg-white/5 border border-white/10 text-slate-300">
                          {d}
                        </span>
                      ))}
                    </div>

                    {/* Chief Complaint / Symptoms */}
                    <div className="rounded-2xl bg-white/[0.06] border border-white/10 p-3 text-xs text-slate-200">
                      <span className="text-[10px] font-black uppercase tracking-wider text-rose-300 block mb-0.5">
                        Chief Complaint / Symptoms
                      </span>
                      {ec.patient_symptoms}
                    </div>

                    {/* Vital Telemetry Grid */}
                    {ec.vital_signs && Object.keys(ec.vital_signs).length > 0 && (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                        {Object.entries(ec.vital_signs).map(([k, v]) => (
                          <div key={k} className="rounded-xl bg-white/[0.05] border border-white/10 px-2.5 py-1.5 text-[10px]">
                            <span className="text-slate-400 uppercase font-bold flex items-center gap-1">
                              <HeartPulse className="w-3 h-3 text-rose-400" /> {k}
                            </span>
                            <b className="text-xs text-white font-mono">{String(v)}</b>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Alerts / Notes */}
                    {(ec.allergies || ec.triage_assessment || ec.my_decline_reason || ec.my_transfer_note || ec.reception_notes) && (
                      <div className="space-y-1.5 text-[11px]">
                        {ec.allergies && (
                          <div className="rounded-xl bg-rose-500/15 border border-rose-400/30 px-3 py-1.5 text-rose-200 font-bold">
                            Allergy Alert: {ec.allergies}
                          </div>
                        )}
                        {ec.reception_notes && (
                          <div className="rounded-xl bg-sky-500/15 border border-sky-400/30 px-3 py-1.5 text-sky-200">
                            <b>Front Desk:</b> {ec.reception_notes}
                          </div>
                        )}
                        {ec.triage_assessment && (
                          <div className="rounded-xl bg-white/5 border border-white/10 px-3 py-1.5 text-slate-300">
                            <b>Triage:</b> {ec.triage_assessment}
                          </div>
                        )}
                        {ec.my_decline_reason && (
                          <div className="rounded-xl bg-amber-500/15 border border-amber-400/30 px-3 py-1.5 text-amber-200">
                            <b>Your Decline Reason:</b> {ec.my_decline_reason}
                          </div>
                        )}
                        {ec.my_transfer_note && (
                          <div className="rounded-xl bg-cyan-500/15 border border-cyan-400/30 px-3 py-1.5 text-cyan-200">
                            <b>Transfer Handoff:</b> {ec.my_transfer_note}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Futuristic Command Actions */}
                    <div className="pt-2 border-t border-white/10 flex flex-wrap gap-2 justify-end">
                      {!isDeclinedByMe && !isTransferredOut && !["COMPLETED", "CANCELLED", "TRANSFERRED"].includes(st) && (
                        <>
                          {["REQUESTED", "ACKNOWLEDGED", "UNDER_ASSESSMENT"].includes(st) && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => runDirectAction(ec, "ACCEPT")}
                              className="px-3.5 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-slate-950 text-xs font-black inline-flex items-center gap-1.5 shadow-lg shadow-emerald-950/40 disabled:opacity-50 transition-all"
                            >
                              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                              Accept Case
                            </button>
                          )}

                          {["REQUESTED", "ACKNOWLEDGED", "UNDER_ASSESSMENT", "ACCEPTED"].includes(st) && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setDeclineCase(ec);
                                setDeclineReason("");
                              }}
                              className="px-3.5 py-2 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-400/40 text-amber-200 text-xs font-black inline-flex items-center gap-1.5 disabled:opacity-50 transition-all"
                            >
                              <XCircle className="w-3.5 h-3.5" />
                              Decline
                            </button>
                          )}

                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => {
                              setTransferCase(ec);
                              setSelectedTransferDocId(null);
                              setTransferNotes("");
                              setTransferSearch("");
                            }}
                            className="px-3.5 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/40 text-cyan-200 text-xs font-black inline-flex items-center gap-1.5 disabled:opacity-50 transition-all"
                          >
                            <ArrowRightLeft className="w-3.5 h-3.5" />
                            Transfer Doctor
                          </button>

                          {st === "ACCEPTED" && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => runDirectAction(ec, "IN_TREATMENT")}
                              className="px-3.5 py-2 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 text-xs font-black inline-flex items-center gap-1.5 transition-all"
                            >
                              <Activity className="w-3.5 h-3.5" /> Start Treatment
                            </button>
                          )}

                          {st === "IN_TREATMENT" && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => runDirectAction(ec, "COMPLETE")}
                              className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-200 text-slate-950 text-xs font-black inline-flex items-center gap-1.5 transition-all"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" /> Complete Case
                            </button>
                          )}

                          <button
                            type="button"
                            onClick={() => openTriage(ec)}
                            className="px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-white text-xs font-bold"
                          >
                            Triage &amp; Notes
                          </button>
                        </>
                      )}

                      {isDeclinedByMe && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => runDirectAction(ec, "ACCEPT")}
                          className="px-3.5 py-2 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-400/40 text-emerald-200 text-xs font-black inline-flex items-center gap-1.5"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Re-Accept Case
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* SLEEK DECLINE MODAL */}
      {declineCase && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-md flex items-center justify-center p-4">
          <form
            onSubmit={submitDecline}
            className="w-full max-w-lg rounded-3xl border border-amber-500/40 bg-slate-950 text-white p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1.5 text-[10px] font-black uppercase tracking-wider text-amber-400">
                  <XCircle className="w-3.5 h-3.5" /> Decline Emergency Assignment
                </span>
                <h3 className="text-lg font-black mt-0.5">
                  {declineCase.case_id} · {declineCase.patient_name}
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  This case will immediately leave your Active Queue and alert on-call doctors at {transferHospitalName}.
                </p>
              </div>
              <button type="button" onClick={() => setDeclineCase(null)} className="p-1.5 rounded-xl bg-white/10 hover:bg-white/20">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2">
              <span className="text-[10px] font-black uppercase tracking-wider text-slate-400">Quick Clinical Reasons</span>
              <div className="flex flex-wrap gap-1.5">
                {QUICK_DECLINE_REASONS.map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setDeclineReason(r)}
                    className={`px-2.5 py-1.5 rounded-xl text-[11px] font-bold border transition-all ${
                      declineReason === r
                        ? "bg-amber-400 text-slate-950 border-amber-300"
                        : "bg-white/5 text-slate-300 border-white/10 hover:bg-white/10"
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="text-[10px] font-black uppercase tracking-wider text-slate-400 block mb-1">
                Clinical Decline Reason (Required)
              </label>
              <textarea
                required
                rows={3}
                value={declineReason}
                onChange={(e) => setDeclineReason(e.target.value)}
                placeholder="Explain why you cannot accept this emergency case..."
                className="w-full rounded-2xl border border-white/15 bg-white/5 px-3.5 py-2.5 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-amber-400"
              />
            </div>

            <div className="flex gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => setDeclineCase(null)}
                className="flex-1 py-2.5 rounded-2xl border border-white/15 bg-white/5 hover:bg-white/10 text-xs font-bold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={declineReason.trim().length < 3 || actionBusyId === declineCase.id}
                className="flex-1 py-2.5 rounded-2xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-400 hover:to-orange-400 text-slate-950 text-xs font-black disabled:opacity-40"
              >
                {actionBusyId === declineCase.id ? "Declining..." : "Confirm Decline & Alert Team"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* SLEEK SAME-HOSPITAL DOCTOR TRANSFER MODAL */}
      {transferCase && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-md flex items-center justify-center p-4">
          <form
            onSubmit={submitTransfer}
            className="w-full max-w-2xl rounded-3xl border border-cyan-500/40 bg-slate-950 text-white p-6 space-y-4 shadow-2xl max-h-[90vh] flex flex-col"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="inline-flex items-center gap-1.5 text-[10px] font-black uppercase tracking-wider text-cyan-400">
                    <ArrowRightLeft className="w-3.5 h-3.5" /> Transfer Emergency Case
                  </span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-400/30 text-[10px] font-black text-emerald-300">
                    <Lock className="w-2.5 h-2.5" /> Same Hospital Only
                  </span>
                </div>
                <h3 className="text-lg font-black mt-0.5">
                  {transferCase.case_id} · {transferCase.patient_name}
                </h3>
                <p className="text-xs text-slate-400 inline-flex items-center gap-1.5 mt-0.5">
                  <Building2 className="w-3.5 h-3.5 text-cyan-400" />
                  Showing doctors strictly inside <b className="text-white">{transferHospitalName}</b> ({hospitalDoctors.length})
                </p>
              </div>
              <button type="button" onClick={() => setTransferCase(null)} className="p-1.5 rounded-xl bg-white/10 hover:bg-white/20">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
              <input
                type="text"
                value={transferSearch}
                onChange={(e) => setTransferSearch(e.target.value)}
                placeholder="Search same-hospital doctor by name or specialization..."
                className="w-full rounded-2xl border border-white/15 bg-white/5 pl-10 pr-4 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-cyan-400"
              />
            </div>

            {/* Doctor Selection Grid */}
            <div className="flex-1 overflow-y-auto pr-1 grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-[280px]">
              {filteredTransferDoctors.length === 0 ? (
                <div className="col-span-full py-10 text-center text-xs text-slate-400 border border-dashed border-white/15 rounded-2xl">
                  No other active doctors found in {transferHospitalName}.
                </div>
              ) : (
                filteredTransferDoctors.map((doc) => {
                  const selected = selectedTransferDocId === doc.id;
                  return (
                    <button
                      key={doc.id}
                      type="button"
                      onClick={() => setSelectedTransferDocId(doc.id)}
                      className={`text-left rounded-2xl border p-3.5 transition-all space-y-1 ${
                        selected
                          ? "border-cyan-400 bg-cyan-500/20 shadow-[0_0_20px_rgba(34,211,238,0.2)]"
                          : "border-white/10 bg-white/[0.04] hover:bg-white/[0.09]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-xs font-black text-white truncate flex items-center gap-1.5">
                            <Stethoscope className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                            <span>{doc.full_name}</span>
                          </p>
                          <p className="text-[11px] text-cyan-300 font-bold truncate">{doc.specialization}</p>
                        </div>
                        {selected ? (
                          <UserCheck className="w-4 h-4 text-cyan-300 shrink-0" />
                        ) : (
                          <span
                            className={`h-2 w-2 rounded-full mt-1 shrink-0 ${
                              doc.is_available ? "bg-emerald-400" : "bg-amber-400"
                            }`}
                          />
                        )}
                      </div>
                      <p className="text-[10px] text-slate-400">
                        {doc.qualification || "MBBS"} · {doc.experience_years} yrs ·{" "}
                        <span className={doc.is_available ? "text-emerald-300 font-bold" : "text-amber-300 font-bold"}>
                          {doc.is_available ? "Available" : doc.status}
                        </span>
                      </p>
                    </button>
                  );
                })
              )}
            </div>

            <div>
              <label className="text-[10px] font-black uppercase tracking-wider text-slate-400 block mb-1">
                Handoff Summary / Clinical Notes
              </label>
              <textarea
                rows={2}
                value={transferNotes}
                onChange={(e) => setTransferNotes(e.target.value)}
                placeholder="Vitals trend, preliminary findings, reason for internal handoff..."
                className="w-full rounded-2xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-cyan-400"
              />
            </div>

            <div className="flex gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => setTransferCase(null)}
                className="flex-1 py-2.5 rounded-2xl border border-white/15 bg-white/5 hover:bg-white/10 text-xs font-bold"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!selectedTransferDocId || actionBusyId === transferCase.id}
                className="flex-1 py-2.5 rounded-2xl bg-gradient-to-r from-cyan-500 to-teal-500 hover:from-cyan-400 hover:to-teal-400 text-slate-950 text-xs font-black disabled:opacity-40"
              >
                {actionBusyId === transferCase.id ? "Transferring..." : "Confirm Same-Hospital Transfer"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Emergency Intake Modal */}
      {showIntake && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleIntakeSubmit} className="bg-white rounded-3xl max-w-lg w-full p-6 space-y-3 shadow-2xl max-h-[90vh] overflow-y-auto">
            <h3 className="text-base font-black text-rose-700 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5" /> Admit &amp; Triage Emergency Patient
            </h3>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <input required type="text" placeholder="Patient Name" value={intake.patient_name} onChange={(e) => setIntake({ ...intake, patient_name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <input required type="text" placeholder="Phone Number" value={intake.patient_phone} onChange={(e) => setIntake({ ...intake, patient_phone: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
            </div>
            <textarea required rows={2} placeholder="Emergency symptoms & chief complaint" value={intake.patient_symptoms} onChange={(e) => setIntake({ ...intake, patient_symptoms: e.target.value })} className="w-full rounded-xl border border-slate-300 p-2.5 text-xs" />
            <div className="grid grid-cols-4 gap-2 text-xs">
              <input type="text" placeholder="BP" value={intake.bp} onChange={(e) => setIntake({ ...intake, bp: e.target.value })} className="rounded-xl border border-slate-300 px-2 py-1.5" />
              <input type="text" placeholder="HR" value={intake.hr} onChange={(e) => setIntake({ ...intake, hr: e.target.value })} className="rounded-xl border border-slate-300 px-2 py-1.5" />
              <input type="text" placeholder="SpO2" value={intake.spo2} onChange={(e) => setIntake({ ...intake, spo2: e.target.value })} className="rounded-xl border border-slate-300 px-2 py-1.5" />
              <input type="text" placeholder="Temp" value={intake.temp} onChange={(e) => setIntake({ ...intake, temp: e.target.value })} className="rounded-xl border border-slate-300 px-2 py-1.5" />
            </div>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <select value={intake.priority} onChange={(e) => setIntake({ ...intake, priority: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 font-bold">
                <option value="CRITICAL">CRITICAL (Level 1)</option>
                <option value="EMERGENCY">EMERGENCY (Level 2)</option>
                <option value="URGENT">URGENT (Level 3)</option>
              </select>
              <input type="text" placeholder="Known Allergies" value={intake.allergies} onChange={(e) => setIntake({ ...intake, allergies: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
            </div>
            <input type="text" placeholder="Relevant Medical History" value={intake.medical_history} onChange={(e) => setIntake({ ...intake, medical_history: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <input type="text" placeholder="Clinical Triage Assessment & Specialist Coordination" value={intake.triage_assessment} onChange={(e) => setIntake({ ...intake, triage_assessment: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <label className="flex items-center gap-2 text-xs font-bold text-slate-800">
              <input type="checkbox" checked={intake.recalculate_queue} onChange={(e) => setIntake({ ...intake, recalculate_queue: e.target.checked })} />
              Automatically recalculate AI waiting times &amp; notify affected waiting patients
            </label>
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setShowIntake(false)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-rose-600 text-white text-xs font-black">Admit &amp; Recalculate Queue</button>
            </div>
          </form>
        </div>
      )}

      {/* Triage Update Modal */}
      {editingCase && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleTriageSave} className="bg-white rounded-3xl max-w-lg w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Clinical Triage Update · {editingCase.case_id}</h3>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <label className="font-bold text-slate-600">
                Emergency Status
                <select value={triageForm.arrival_status} onChange={(e) => setTriageForm({ ...triageForm, arrival_status: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
                  {EMERGENCY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </label>
              <label className="font-bold text-slate-600">
                Triage Priority
                <select value={triageForm.priority} onChange={(e) => setTriageForm({ ...triageForm, priority: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="EMERGENCY">EMERGENCY</option>
                  <option value="URGENT">URGENT</option>
                </select>
              </label>
            </div>
            <input type="text" placeholder="Allergies" value={triageForm.allergies} onChange={(e) => setTriageForm({ ...triageForm, allergies: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <textarea rows={2} placeholder="Emergency assessment & treatment documentation" value={triageForm.triage_assessment} onChange={(e) => setTriageForm({ ...triageForm, triage_assessment: e.target.value })} className="w-full rounded-xl border border-slate-300 p-2.5 text-xs" />
            <input type="text" placeholder="Specialist coordination / transfer hospital notes" value={triageForm.specialist_coordination} onChange={(e) => setTriageForm({ ...triageForm, specialist_coordination: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <label className="flex items-center gap-2 text-xs font-bold text-slate-800">
              <input type="checkbox" checked={triageForm.recalculate_queue} onChange={(e) => setTriageForm({ ...triageForm, recalculate_queue: e.target.checked })} />
              Trigger AI waiting-time recalculation &amp; patient notifications
            </label>
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setEditingCase(null)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-slate-900 text-white text-xs font-black">Save Clinical Triage</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
