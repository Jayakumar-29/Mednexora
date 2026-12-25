"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, Loader2, RefreshCw, ShieldAlert } from "lucide-react";
import { api } from "@/services/api";

export default function AdminEmergenciesModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("ALL");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminPortalEmergencies(statusFilter);
      setData(res);
    } catch (err: any) {
      onNotify(err.message || "Unable to load emergencies.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const notifyStaff = async (ec: any) => {
    try {
      const res = await api.notifyAdminEmergencyStaff(ec.id);
      onNotify(`Operational alert sent to ${res.notified} hospital clinician(s) for ${ec.case_id}.`);
    } catch (err: any) {
      onNotify(err.message || "Failed to notify hospital staff.");
    }
  };

  const cases: any[] = data?.emergencies || [];
  const stats = data?.stats || {};
  const hospMetrics: any[] = data?.hospital_metrics || [];

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-900">
        Operational Emergency Monitor: Clinical triage and treatment decisions remain strictly with licensed doctors via the Doctor Portal.
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><p className="text-[10px] font-bold text-slate-500 uppercase">Active Cases</p><p className="text-xl font-black text-rose-700 mt-0.5">{stats.active ?? 0}</p></div>
        <div className="rounded-2xl border border-amber-200 bg-amber-50/40 p-3.5"><p className="text-[10px] font-bold text-amber-800 uppercase">Pending Ack</p><p className="text-xl font-black text-amber-900 mt-0.5">{stats.pending_acknowledgement ?? 0}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><p className="text-[10px] font-bold text-slate-500 uppercase">Acknowledged</p><p className="text-xl font-black text-sky-700 mt-0.5">{stats.acknowledged ?? 0}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><p className="text-[10px] font-bold text-slate-500 uppercase">Completed</p><p className="text-xl font-black text-emerald-700 mt-0.5">{stats.completed ?? 0}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><p className="text-[10px] font-bold text-slate-500 uppercase">Cancelled</p><p className="text-xl font-black text-slate-700 mt-0.5">{stats.cancelled ?? 0}</p></div>
      </div>

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-rose-600" />
            <div>
              <h2 className="text-base font-black text-slate-900">Network-Wide Emergency Monitoring ({cases.length})</h2>
              <p className="text-xs text-slate-500">Hospital-wise emergency oversight, pending acknowledgements &amp; response timeline</p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
              <option value="ALL">All Statuses</option><option value="REQUESTED">Requested</option><option value="ACKNOWLEDGED">Acknowledged</option>
              <option value="UNDER_ASSESSMENT">Under Assessment</option><option value="ACCEPTED">Accepted</option>
              <option value="IN_TREATMENT">In Treatment</option><option value="TRANSFERRED">Transferred</option>
              <option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option>
            </select>
            <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-rose-600" : ""}`} /></button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {loading ? (
            <div className="md:col-span-2 py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-rose-600" /></div>
          ) : cases.length === 0 ? (
            <p className="md:col-span-2 text-xs text-slate-500 py-8 text-center">No emergency cases match this filter.</p>
          ) : (
            cases.map((ec) => (
              <div key={ec.id} className="rounded-2xl border border-rose-200/80 bg-rose-50/20 p-4 space-y-2 text-xs">
                <div className="flex justify-between items-start">
                  <div>
                    <span className="px-2 py-0.5 rounded bg-rose-600 text-white text-[10px] font-black mr-2">{ec.case_id}</span>
                    <b className="text-slate-900">{ec.patient_name}</b>
                    <p className="text-[11px] text-slate-500 mt-0.5">{ec.hospital_name} · {ec.emergency_category || "Emergency"} · Team: {ec.assigned_doctor_name}</p>
                  </div>
                  <span className="px-2 py-0.5 rounded-full bg-slate-900 text-white text-[10px] font-bold">{ec.status || ec.arrival_status}</span>
                </div>
                <p className="text-slate-700 bg-white rounded-xl p-2 border border-rose-100">{ec.patient_symptoms}</p>
                <div className="flex justify-between items-center pt-1">
                  <span className="text-[10px] text-slate-400">{ec.created_at} · Priority {ec.priority} · Ack: {ec.acknowledged ? "Yes" : "Pending"}</span>
                  <button type="button" onClick={() => notifyStaff(ec)} className="inline-flex items-center gap-1 px-3 py-1 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold">
                    <Bell className="w-3 h-3" /> Notify Staff
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {hospMetrics.length > 0 && (
          <div className="pt-3 border-t border-slate-100">
            <h3 className="text-xs font-black uppercase text-slate-500 mb-2">Hospital Response Metrics</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
              {hospMetrics.map((hm) => (
                <div key={hm.hospital_name} className="rounded-xl bg-slate-50 border border-slate-200 p-2.5">
                  <p className="font-bold text-slate-900 truncate">{hm.hospital_name}</p>
                  <p className="text-[11px] text-slate-600">Total: {hm.total} · Active: {hm.active} · Pending Ack: {hm.pending_ack} · Done: {hm.completed}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
