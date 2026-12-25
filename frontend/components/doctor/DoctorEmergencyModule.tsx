"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Building2,
  HeartPulse,
  Loader2,
  PhoneCall,
  Plus,
  RefreshCw,
  ShieldAlert,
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

export default function DoctorEmergencyModule({ onSyncTrigger }: { onSyncTrigger?: () => void }) {
  const [emergencies, setEmergencies] = useState<any[]>([]);
  const [resources, setResources] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [showIntake, setShowIntake] = useState(false);
  const [editingCase, setEditingCase] = useState<any>(null);
  const [notice, setNotice] = useState<string | null>(null);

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
      const res = await api.getDoctorEmergenciesPortal(true);
      setEmergencies(res.emergencies || []);
      setResources(res.hospital_resources || null);
    } catch (err: any) {
      setNotice(err.message || "Failed to load emergency board.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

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
      setNotice(res.message);
      setShowIntake(false);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Emergency intake failed.");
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
      setNotice(
        `Emergency ${res.case_id} updated to ${res.arrival_status}. ` +
          `Recalculated ${res.recalculated_count} waiting estimate(s) & notified ${res.patients_notified} patient(s).`
      );
      setEditingCase(null);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Failed to update emergency triage.");
    }
  };

  const runQuickEmergencyAction = async (ec: any, action: string) => {
    let reason: string | undefined = undefined;
    if (action === "DECLINE") {
      const input = window.prompt(`Reason for declining emergency ${ec.case_id}:`);
      if (!input || input.trim().length < 3) return;
      reason = input.trim();
    } else if (action === "TRANSFER") {
      reason = window.prompt("Transfer destination / clinical summary:") || "Transferred to higher care unit";
    }
    try {
      const res = await api.performDoctorEmergencyAction(ec.id, {
        action,
        reason,
        transfer_notes: action === "TRANSFER" ? reason : undefined,
        recalculate_queue: true,
      });
      setNotice(res.message || `Updated emergency ${ec.case_id}`);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Emergency action failed.");
    }
  };

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-bold text-rose-900 flex justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      {/* Hospital Resource Availability Strip */}
      {resources && (
        <div className="rounded-3xl border border-rose-200 bg-gradient-to-r from-rose-950 via-slate-900 to-rose-950 text-white p-5 shadow-lg flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-rose-300">
              <Building2 className="w-4 h-4" />
              <span>Hospital Emergency Resources · {resources.hospital_name}</span>
            </div>
            <div className="flex flex-wrap gap-2 text-[11px] font-bold pt-1">
              <span className="px-2.5 py-1 rounded-lg bg-white/10">ER Bay: {resources.emergency_available ? "24/7 Active" : "Verify"}</span>
              <span className="px-2.5 py-1 rounded-lg bg-white/10">ICU: {resources.icu_available ? "Available" : "On Call"}</span>
              <span className="px-2.5 py-1 rounded-lg bg-white/10">Ambulance: {resources.ambulance_available ? "Ready" : "External"}</span>
              <span className="px-2.5 py-1 rounded-lg bg-white/10">Blood Bank: {resources.blood_bank_available ? "Available" : "Referral"}</span>
              <span className="px-2.5 py-1 rounded-lg bg-white/10">Beds: {resources.total_beds}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowIntake(true)}
              className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-black inline-flex items-center gap-1.5 shadow-lg"
            >
              <Plus className="w-4 h-4" /> Admit Emergency Case
            </button>
            <button type="button" onClick={load} className="p-2.5 rounded-xl bg-white/10 hover:bg-white/20">
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>
      )}

      {/* Emergency Cases Board */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-black text-slate-900">Emergency Triage &amp; AI Queue Sync ({emergencies.length})</h2>
            <p className="text-xs text-slate-500">Clinical urgency verified by attending physicians; status updates dynamically recalculate affected patient waits.</p>
          </div>
          <ShieldAlert className="w-5 h-5 text-rose-600" />
        </div>

        {loading ? (
          <div className="py-12 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-rose-600" /></div>
        ) : emergencies.length === 0 ? (
          <p className="text-xs text-slate-500 py-8 text-center">No emergency cases recorded for your hospital.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {emergencies.map((ec) => (
              <div key={ec.id} className="rounded-2xl border border-rose-200/80 bg-rose-50/30 p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="px-2 py-0.5 rounded-lg bg-rose-600 text-white text-[10px] font-black">{ec.case_id}</span>
                      <b className="text-sm text-slate-900">{ec.patient_name}</b>
                      <span className="text-[10px] font-black px-2 py-0.5 rounded-full bg-white border border-rose-300 text-rose-800">
                        {ec.priority}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5 inline-flex items-center gap-1">
                      <PhoneCall className="w-3 h-3" /> {ec.patient_phone} · {ec.created_at}
                    </p>
                  </div>
                  <span className="px-2.5 py-1 rounded-xl bg-slate-900 text-white text-[10px] font-black">
                    {ec.status || ec.arrival_status}
                  </span>
                </div>

                {ec.emergency_category && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-bold">
                    <span className="px-2 py-0.5 rounded-lg bg-rose-100 text-rose-900">{ec.emergency_category}</span>
                    {(ec.relevant_departments || []).map((d: string) => (
                      <span key={d} className="px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700">{d}</span>
                    ))}
                  </div>
                )}

                <p className="text-xs text-slate-800 bg-white rounded-xl p-2.5 border border-rose-100">
                  <b>Symptoms:</b> {ec.patient_symptoms}
                </p>

                {ec.reception_notes && (
                  <p className="text-[11px] bg-sky-50 border border-sky-200 text-sky-900 rounded-xl px-2.5 py-1.5">
                    <b>Front-Desk Coordination:</b> {ec.reception_notes}
                  </p>
                )}

                {ec.vital_signs && Object.keys(ec.vital_signs).length > 0 && (
                  <div className="flex flex-wrap gap-1.5 text-[10px] font-bold">
                    {Object.entries(ec.vital_signs).map(([k, v]) => (
                      <span key={k} className="px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700">
                        <HeartPulse className="w-3 h-3 inline text-rose-500 mr-1" />
                        {k.toUpperCase()}: {String(v)}
                      </span>
                    ))}
                  </div>
                )}

                {(ec.allergies || ec.triage_assessment || ec.specialist_coordination || ec.decline_reason) && (
                  <div className="text-[11px] text-slate-600 space-y-0.5">
                    {ec.allergies && <p className="text-rose-700 font-bold">Allergies: {ec.allergies}</p>}
                    {ec.triage_assessment && <p><b>Triage Assessment:</b> {ec.triage_assessment}</p>}
                    {ec.specialist_coordination && <p><b>Specialist Coordination:</b> {ec.specialist_coordination}</p>}
                    {ec.decline_reason && <p className="text-amber-800"><b>Prior Decline Note:</b> {ec.decline_reason}</p>}
                  </div>
                )}

                <div className="pt-1 flex flex-wrap gap-1.5 justify-end">
                  {!ec.acknowledged && (
                    <button type="button" onClick={() => runQuickEmergencyAction(ec, "ACKNOWLEDGE")} className="px-3 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-extrabold">
                      Acknowledge
                    </button>
                  )}
                  {(ec.status === "REQUESTED" || ec.status === "ACKNOWLEDGED" || ec.status === "UNDER_ASSESSMENT") && (
                    <>
                      <button type="button" onClick={() => runQuickEmergencyAction(ec, "ACCEPT")} className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-extrabold">
                        Accept Case
                      </button>
                      <button type="button" onClick={() => runQuickEmergencyAction(ec, "DECLINE")} className="px-3 py-1.5 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-950 text-xs font-extrabold">
                        Decline
                      </button>
                    </>
                  )}
                  {ec.status === "ACCEPTED" && (
                    <button type="button" onClick={() => runQuickEmergencyAction(ec, "IN_TREATMENT")} className="px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-extrabold">
                      Start Treatment
                    </button>
                  )}
                  {ec.status === "IN_TREATMENT" && (
                    <>
                      <button type="button" onClick={() => runQuickEmergencyAction(ec, "TRANSFER")} className="px-3 py-1.5 rounded-xl bg-purple-600 hover:bg-purple-700 text-white text-xs font-extrabold">
                        Transfer
                      </button>
                      <button type="button" onClick={() => runQuickEmergencyAction(ec, "COMPLETE")} className="px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-extrabold">
                        Complete
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => openTriage(ec)}
                    className="px-3.5 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-extrabold"
                  >
                    Triage / Notes &amp; Sync Queue
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Emergency Intake Modal */}
      {showIntake && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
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
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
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
