"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Calendar, Loader2, RefreshCw, Search } from "lucide-react";
import { api } from "@/services/api";

export default function AdminAppointmentsModule({
  hospitals,
  doctors,
  canManageAppointments,
  onNotify,
  onGlobalRefresh,
}: {
  hospitals: any[];
  doctors: any[];
  canManageAppointments: boolean;
  onNotify: (msg: string) => void;
  onGlobalRefresh: () => void;
}) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [codeQuery, setCodeQuery] = useState("");
  const [patientQuery, setPatientQuery] = useState("");
  const [hospitalId, setHospitalId] = useState("");
  const [doctorId, setDoctorId] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminPortalAppointments({
        appointmentCode: codeQuery || undefined,
        patientQuery: patientQuery || undefined,
        hospitalId: hospitalId ? Number(hospitalId) : undefined,
        doctorId: doctorId ? Number(doctorId) : undefined,
        targetDate: targetDate || undefined,
        statusFilter,
      });
      setData(res);
    } catch (err: any) {
      onNotify(err.message || "Unable to load appointments.");
    } finally {
      setLoading(false);
    }
  }, [codeQuery, patientQuery, hospitalId, doctorId, targetDate, statusFilter]);

  useEffect(() => {
    load();
  }, [statusFilter, hospitalId, doctorId, targetDate]);

  const handleCorrect = async (apt: any, nextStatus: string) => {
    if (!nextStatus) return;
    if (!window.confirm(`Synchronize status of ${apt.appointment_code} to ${nextStatus}? Both Patient & Doctor Portals will be notified.`)) return;
    try {
      await api.correctAdminAppointment(apt.id, { status: nextStatus, note: "Authorized administrative portal correction." });
      onNotify(`Appointment ${apt.appointment_code} updated to ${nextStatus}.`);
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to update appointment.");
    }
  };

  const appts: any[] = data?.appointments || [];
  const stats = data?.stats || {};

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <Calendar className="w-5 h-5 text-violet-600" />
          <div>
            <h2 className="text-base font-black text-slate-900">Cross-Hospital Appointment Monitoring ({appts.length})</h2>
            <p className="text-xs text-slate-500">Filter across hospitals, doctors, patients &amp; dates; authorized corrections sync to Patient &amp; Doctor Portals</p>
          </div>
        </div>
        <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200 text-slate-600">
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-violet-600" : ""}`} />
        </button>
      </div>

      {/* Booking Metrics */}
      <div className="grid grid-cols-3 sm:grid-cols-7 gap-2 text-center text-xs">
        {[
          ["Confirmed", stats.confirmed ?? 0],
          ["Waiting", stats.waiting ?? 0],
          ["In Consult", stats.in_consultation ?? 0],
          ["Completed", stats.completed ?? 0],
          ["Cancelled", stats.cancelled ?? 0],
          ["No-Show", stats.no_show ?? 0],
          ["Conflicts", stats.conflicts ?? 0],
        ].map(([lbl, val]) => (
          <div key={String(lbl)} className="rounded-xl bg-slate-50 border border-slate-200 p-2">
            <p className="text-[10px] font-bold uppercase text-slate-500">{lbl}</p>
            <p className="text-base font-black text-slate-900">{val}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-xs">
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
          <input placeholder="Appointment Code" value={codeQuery} onChange={(e) => setCodeQuery(e.target.value)} className="w-full pl-8 pr-2 py-2 rounded-xl border border-slate-200" />
        </div>
        <input placeholder="Patient name or ID" value={patientQuery} onChange={(e) => setPatientQuery(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200" />
        <select value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="px-2.5 py-2 rounded-xl border border-slate-200">
          <option value="">All Hospitals</option>
          {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
        </select>
        <select value={doctorId} onChange={(e) => setDoctorId(e.target.value)} className="px-2.5 py-2 rounded-xl border border-slate-200">
          <option value="">All Doctors</option>
          {doctors.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
        </select>
        <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="px-2.5 py-2 rounded-xl border border-slate-200" />
        <div className="flex gap-1.5">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="flex-1 px-2 py-2 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Statuses</option><option value="CONFIRMED">Confirmed</option><option value="WAITING">Waiting</option>
            <option value="IN_CONSULTATION">In Consult</option><option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option><option value="NO_SHOW">No Show</option>
          </select>
          <button type="button" onClick={load} className="px-3 py-2 rounded-xl bg-slate-900 text-white font-bold">Go</button>
        </div>
      </div>

      <div className="overflow-x-auto border border-slate-100 rounded-2xl max-h-[460px]">
        <table className="w-full min-w-[860px] text-left text-xs">
          <thead className="bg-slate-50 text-[10px] uppercase text-slate-500 border-b border-slate-100">
            <tr>
              <th className="px-4 py-3">Code &amp; Token</th>
              <th className="px-4 py-3">Patient</th>
              <th className="px-4 py-3">Hospital &amp; Doctor</th>
              <th className="px-4 py-3">Scheduled</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Authorized Correction</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr><td colSpan={6} className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-violet-600" /></td></tr>
            ) : (
              appts.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-bold text-slate-900">
                    {a.appointment_code}
                    {a.token && <span className="block text-[10px] text-teal-700">Token {a.token}</span>}
                    {a.conflict_flag && <span className="inline-flex items-center gap-0.5 text-[10px] text-rose-700"><AlertTriangle className="w-3 h-3" /> Conflict</span>}
                  </td>
                  <td className="px-4 py-3 font-semibold">{a.patient_name}</td>
                  <td className="px-4 py-3">{a.hospital_name}<span className="block text-[11px] text-slate-500">{a.doctor_name} · {a.department}</span></td>
                  <td className="px-4 py-3 text-slate-600">{new Date(a.scheduled_at).toLocaleString()}</td>
                  <td className="px-4 py-3"><span className="px-2 py-0.5 rounded-full bg-slate-100 font-bold">{a.status}</span></td>
                  <td className="px-4 py-3 text-right">
                    <select disabled={!canManageAppointments} value="" onChange={(e) => handleCorrect(a, e.target.value)} className="rounded-lg border border-slate-300 px-2 py-1 text-xs disabled:bg-slate-100">
                      <option value="">{canManageAppointments ? "Correct Status..." : "Read-Only"}</option>
                      <option value="CONFIRMED">Confirmed</option><option value="WAITING">Waiting</option>
                      <option value="IN_CONSULTATION">In Consultation</option><option value="COMPLETED">Completed</option>
                      <option value="NO_SHOW">No Show</option><option value="CANCELLED">Cancelled</option>
                    </select>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
