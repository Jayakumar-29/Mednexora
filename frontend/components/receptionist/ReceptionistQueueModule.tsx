"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, Clock, Loader2, RefreshCw, UserCheck, UserX } from "lucide-react";
import { api } from "@/services/api";

export default function ReceptionistQueueModule({
  onNotify,
  onGlobalRefresh,
}: {
  onNotify: (msg: string) => void;
  onGlobalRefresh: () => void;
}) {
  const [queue, setQueue] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getReceptionistQueue();
      setQueue(res.queue || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load queue.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleQueueAction = async (appointmentId: number, action: string) => {
    let note: string | undefined = undefined;
    if (action === "COORDINATE_DELAY") {
      note = window.prompt("Delay notification message to patient:") || "Doctor is attending an urgent case; your queue time has been updated.";
    }
    try {
      await api.updateReceptionistQueueStatus(appointmentId, { action, note });
      onNotify(`Queue status updated (${action}) & synced with AI Waiting-Time model.`);
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Queue update failed.");
    }
  };

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4 text-xs">
      <div className="flex flex-wrap justify-between items-center gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <Clock className="w-5 h-5 text-cyan-700" />
          <div>
            <h2 className="text-base font-black text-slate-900">Live Patient Queue &amp; AI Waiting-Time Prediction ({queue.length})</h2>
            <p className="text-slate-500">Powered by MedNexora Hybrid ML/DL Waiting-Time Engine · Real-time check-in &amp; arrival alerts</p>
          </div>
        </div>
        <button type="button" onClick={load} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold inline-flex items-center gap-1">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh Queue
        </button>
      </div>

      <div className="overflow-x-auto border border-slate-100 rounded-2xl">
        <table className="w-full min-w-[920px] text-left">
          <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
            <tr><th className="px-4 py-2.5">Token / Apt ID</th><th className="px-4 py-2.5">Patient &amp; Type</th><th className="px-4 py-2.5">Doctor</th><th className="px-4 py-2.5">Scheduled / Arrival</th><th className="px-4 py-2.5">Queue Status</th><th className="px-4 py-2.5">AI Est. Wait</th><th className="px-4 py-2.5">Desk Actions</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr><td colSpan={7} className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></td></tr>
            ) : queue.length === 0 ? (
              <tr><td colSpan={7} className="py-10 text-center text-slate-500">No appointments in today&apos;s queue yet.</td></tr>
            ) : (
              queue.map((q) => (
                <tr key={q.id}>
                  <td className="px-4 py-2.5">
                    <span className="px-2.5 py-0.5 rounded-lg bg-slate-900 text-white font-black mr-1.5">{q.token}</span>
                    <span className="font-mono text-[11px]">{q.appointment_code}</span>
                  </td>
                  <td className="px-4 py-2.5"><b>{q.patient_name}</b><p className="text-[11px] text-slate-500">{q.booking_source} · {q.appointment_type}</p></td>
                  <td className="px-4 py-2.5 font-semibold">Dr. {q.doctor_name}</td>
                  <td className="px-4 py-2.5"><span>{q.scheduled_label}</span><p className="text-[11px] text-slate-500">Arrived: {q.arrival_time || "Not yet"}</p></td>
                  <td className="px-4 py-2.5"><span className="px-2.5 py-0.5 rounded-full bg-cyan-50 border border-cyan-200 text-cyan-900 font-black text-[10px]">{q.queue_stage}</span></td>
                  <td className="px-4 py-2.5 font-black text-amber-800">{q.estimated_wait_minutes} mins</td>
                  <td className="px-4 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {!q.arrival_time && !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(q.status) && (
                        <button type="button" onClick={() => handleQueueAction(q.id, "CHECK_IN")} className="px-2.5 py-1 rounded-lg bg-cyan-700 text-white font-bold inline-flex items-center gap-1">
                          <UserCheck className="w-3 h-3" /> Check In
                        </button>
                      )}
                      {["WAITING", "CONFIRMED", "CHECKED_IN"].includes(q.status) && (
                        <>
                          <button type="button" onClick={() => handleQueueAction(q.id, "NOTIFY_READY")} className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-bold inline-flex items-center gap-1">
                            <Bell className="w-3 h-3" /> Notify Ready
                          </button>
                          <button type="button" onClick={() => handleQueueAction(q.id, "COORDINATE_DELAY")} className="px-2.5 py-1 rounded-lg bg-amber-100 text-amber-900 font-bold">
                            Delay Notice
                          </button>
                          <button type="button" onClick={() => handleQueueAction(q.id, "MARK_NO_SHOW")} className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 font-bold inline-flex items-center gap-1">
                            <UserX className="w-3 h-3" /> No Show
                          </button>
                        </>
                      )}
                    </div>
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
