"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, Loader2, RefreshCw, ShieldAlert } from "lucide-react";
import { api } from "@/services/api";

export default function ReceptionistEmergencyModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [emergencies, setEmergencies] = useState<any[]>([]);
  const [noticeText, setNoticeText] = useState("");
  const [loading, setLoading] = useState(true);
  const [coordCase, setCoordCase] = useState<any>(null);
  const [coordNotes, setCoordNotes] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getReceptionistEmergencies();
      setEmergencies(res.emergencies || []);
      setNoticeText(res.safety_notice || "");
    } catch (err: any) {
      onNotify(err.message || "Unable to load emergencies.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const notifyTeam = async (ec: any) => {
    const res = await api.notifyReceptionistEmergencyStaff(ec.id);
    onNotify(`Alert dispatched to ${res.notified} hospital doctor(s) for ${ec.case_id}.`);
  };

  const saveCoordination = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!coordCase || !coordNotes.trim()) return;
    await api.updateReceptionistEmergencyCoordination(coordCase.id, { reception_notes: coordNotes.trim() });
    onNotify(`Updated arrival coordination notes for ${coordCase.case_id}.`);
    setCoordCase(null);
    setCoordNotes("");
    await load();
  };

  return (
    <div className="space-y-4 text-xs">
      <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 font-semibold text-rose-950">
        {noticeText || "Receptionists coordinate arrival & alert staff, but clinical triage/acceptance remains strictly with licensed doctors."}
      </div>

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex justify-between items-center border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-rose-600" />
            <div>
              <h2 className="text-base font-black text-slate-900">Hospital Emergency Coordination Board ({emergencies.length})</h2>
              <p className="text-slate-500">Coordinate ambulance gate arrival, notify on-call trauma staff &amp; track clinician acknowledgement</p>
            </div>
          </div>
          <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200">
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-rose-600" : ""}`} />
          </button>
        </div>

        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-rose-600" /></div>
        ) : emergencies.length === 0 ? (
          <p className="py-8 text-center text-slate-500">No emergency requests recorded for this hospital.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {emergencies.map((ec) => (
              <div key={ec.id} className="rounded-2xl border border-rose-200 bg-rose-50/25 p-4 space-y-2">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="px-2 py-0.5 rounded bg-rose-600 text-white text-[10px] font-black mr-2">{ec.case_id}</span>
                    <b className="text-slate-900">{ec.patient_name}</b>
                    <p className="text-[11px] text-slate-500 mt-0.5">{ec.emergency_category} · {ec.patient_phone}</p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-slate-900 text-white text-[10px] font-black">{ec.status || ec.arrival_status}</span>
                </div>
                <p className="bg-white rounded-xl border border-rose-100 p-2 text-slate-700">{ec.patient_symptoms}</p>
                <p className="text-[11px] text-slate-600">
                  <b>Ack Status:</b> {ec.acknowledged ? "Acknowledged by medical staff" : "Awaiting clinician acknowledgement"} ·{" "}
                  <b>Assigned Team:</b> {ec.assigned_doctor_name || "On-Call Team"}
                </p>
                {ec.reception_notes && (
                  <p className="text-[11px] bg-sky-50 border border-sky-200 rounded-xl p-2 text-sky-900">
                    <b>Reception Notes:</b> {ec.reception_notes}
                  </p>
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <button type="button" onClick={() => notifyTeam(ec)} className="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold inline-flex items-center gap-1">
                    <Bell className="w-3 h-3" /> Notify Emergency Team
                  </button>
                  <button type="button" onClick={() => { setCoordCase(ec); setCoordNotes(ec.reception_notes || ""); }} className="px-3 py-1.5 rounded-xl border border-slate-300 bg-white font-bold">
                    Update Arrival Notes
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {coordCase && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={saveCoordination} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black">Arrival Coordination · {coordCase.case_id}</h3>
            <p className="text-slate-500">Add non-clinical arrival coordination notes (wheelchair bay, stretcher gate, attendant contact):</p>
            <textarea required rows={3} value={coordNotes} onChange={(e) => setCoordNotes(e.target.value)} className="w-full rounded-xl border border-slate-300 p-3" />
            <div className="flex gap-2">
              <button type="button" onClick={() => setCoordCase(null)} className="flex-1 py-2 rounded-xl border font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-cyan-700 text-white font-black">Save Coordination Notes</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
