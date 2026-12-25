"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calendar, Clock, Loader2, RefreshCw, Stethoscope } from "lucide-react";
import { api } from "@/services/api";

export default function ReceptionistAvailabilityModule({
  onSelectBook,
}: {
  onSelectBook?: () => void;
}) {
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [department, setDepartment] = useState("ALL");
  const [doctors, setDoctors] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getReceptionistDoctorAvailability(targetDate, department);
      setDoctors(res.doctors || []);
    } catch {
      setDoctors([]);
    } finally {
      setLoading(false);
    }
  }, [targetDate, department]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4 text-xs">
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap justify-between items-center gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <Calendar className="w-5 h-5 text-cyan-700" />
            <div>
              <h2 className="text-base font-black text-slate-900">Doctor Availability &amp; Slot Capacity ({doctors.length})</h2>
              <p className="text-slate-500">Live working hours, break windows, leave locks, booked vs available slots</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold" />
            <input placeholder="Filter specialty..." value={department === "ALL" ? "" : department} onChange={(e) => setDepartment(e.target.value || "ALL")} className="px-3 py-1.5 rounded-xl border border-slate-200" />
            <button type="button" onClick={load} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold inline-flex items-center gap-1">
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-cyan-700" /></div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {doctors.map((d) => (
              <div key={d.doctor_id} className="rounded-2xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
                <div className="flex justify-between items-start">
                  <div>
                    <b className="text-sm text-slate-900 flex items-center gap-1.5"><Stethoscope className="w-4 h-4 text-emerald-600" /> {d.full_name}</b>
                    <p className="text-slate-500">{d.department} · ID: {d.doctor_code} · Fee: ₹{d.consultation_fee}</p>
                  </div>
                  <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-black ${d.status === "AVAILABLE" ? "bg-emerald-100 text-emerald-800" : d.status === "ON_LEAVE" ? "bg-rose-100 text-rose-800" : "bg-amber-100 text-amber-900"}`}>
                    {d.status}
                  </span>
                </div>

                <div className="flex flex-wrap gap-2 text-[11px] font-bold">
                  <span className="px-2 py-0.5 rounded bg-white border"><Clock className="w-3 h-3 inline mr-1" />{d.working_hours}</span>
                  <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800">Open Slots: {d.available_slots_count}</span>
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700">Booked: {d.booked_slots_count}</span>
                  <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700">Blocked: {d.blocked_slots_count}</span>
                  <span className="px-2 py-0.5 rounded bg-sky-50 text-sky-800">Cap Remaining: {d.remaining_capacity}</span>
                </div>

                {d.breaks?.length > 0 && (
                  <p className="text-[11px] text-slate-500">
                    Breaks: {d.breaks.map((b: any) => `${b.label} (${b.start_time}-${b.end_time})`).join(", ")}
                  </p>
                )}
                {d.leave_reason && <p className="text-rose-700 font-bold">Leave Note: {d.leave_reason}</p>}

                <div className="flex flex-wrap gap-1">
                  {(d.slots || []).slice(0, 14).map((s: any) => (
                    <span
                      key={s.id}
                      className={`px-2 py-0.5 rounded-lg text-[10px] font-bold ${
                        s.status === "AVAILABLE" ? "bg-emerald-100 text-emerald-900" : s.status === "BOOKED" ? "bg-slate-200 text-slate-500" : "bg-rose-100 text-rose-700"
                      }`}
                    >
                      {s.start_time}
                    </span>
                  ))}
                </div>
                {onSelectBook && d.available_slots_count > 0 && (
                  <button type="button" onClick={onSelectBook} className="px-3 py-1.5 rounded-xl bg-cyan-700 text-white font-bold">
                    Allocate Appointment Slot
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
