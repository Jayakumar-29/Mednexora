"use client";

import React from "react";
import {
  Bell,
  Calendar,
  CalendarCheck2,
  Clock,
  Plus,
  ShieldAlert,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";

export default function ReceptionistDashboardModule({
  data,
  onNavigate,
  onQuickCheckIn,
}: {
  data: any;
  onNavigate: (moduleId: string, subTab?: string) => void;
  onQuickCheckIn: (appointmentId: number) => void;
}) {
  const k = data?.kpis || {};
  const rec = data?.receptionist || {};

  const cards = [
    { label: "Total Today", value: k.total_appointments_today ?? 0, tone: "bg-white border-slate-200 text-slate-900" },
    { label: "Online Bookings", value: k.online_appointments ?? 0, tone: "bg-sky-50/70 border-sky-200 text-sky-900" },
    { label: "Offline Bookings", value: k.offline_appointments ?? 0, tone: "bg-cyan-50/70 border-cyan-200 text-cyan-900" },
    { label: "Walk-In Patients", value: k.walk_in_patients ?? 0, tone: "bg-teal-50/70 border-teal-200 text-teal-900" },
    { label: "Urgent Cases", value: k.urgent_appointments ?? 0, tone: "bg-amber-50/70 border-amber-200 text-amber-900" },
    { label: "Pending", value: k.pending_appointments ?? 0, tone: "bg-indigo-50/70 border-indigo-200 text-indigo-900" },
    { label: "Confirmed", value: k.confirmed_appointments ?? 0, tone: "bg-emerald-50/70 border-emerald-200 text-emerald-900" },
    { label: "Waiting Now", value: k.patients_waiting ?? 0, tone: "bg-amber-100/60 border-amber-300 text-amber-950" },
    { label: "Completed", value: k.completed_appointments ?? 0, tone: "bg-slate-50 border-slate-200 text-slate-800" },
    { label: "Cancelled", value: k.cancelled_appointments ?? 0, tone: "bg-rose-50/70 border-rose-200 text-rose-900" },
    { label: "Doctors Available", value: k.doctors_available ?? 0, tone: "bg-emerald-50/70 border-emerald-200 text-emerald-900" },
    { label: "Consulting", value: k.doctors_consulting ?? 0, tone: "bg-teal-50/70 border-teal-200 text-teal-900" },
    { label: "Doctors Unavailable", value: k.doctors_unavailable ?? 0, tone: "bg-slate-100 border-slate-200 text-slate-700" },
    { label: "Active Emergencies", value: k.active_emergencies ?? 0, tone: "bg-rose-100/70 border-rose-300 text-rose-950" },
  ];

  return (
    <div className="space-y-5">
      {/* Header Banner + Quick Booking Action */}
      <div className="rounded-3xl bg-gradient-to-r from-cyan-900 via-slate-900 to-teal-900 text-white p-5 sm:p-6 shadow-lg flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-[10px] font-black uppercase tracking-[0.2em] text-cyan-300">
            {rec.hospital_name || "Hospital Front Desk"} · {rec.counter_number || "Counter 1"}
          </p>
          <h2 className="text-xl sm:text-2xl font-black mt-1">
            Welcome, {rec.full_name || "Receptionist"}
          </h2>
          <p className="text-xs text-slate-300 mt-0.5">
            {rec.department || "OPD Front Desk"} · {rec.shift || "Day Shift"} · {k.pending_urgent_approvals ?? 0} Urgent Request(s) awaiting doctor review
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <button
            type="button"
            onClick={() => onNavigate("appointments", "OFFLINE")}
            className="px-4 py-2.5 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-black inline-flex items-center gap-1.5 shadow-md"
          >
            <Plus className="w-4 h-4" /> Quick Offline Booking
          </button>
          <button
            type="button"
            onClick={() => onNavigate("appointments", "WALK_IN")}
            className="px-4 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-bold inline-flex items-center gap-1.5"
          >
            <UserCheck className="w-4 h-4" /> Walk-In Token
          </button>
          <button
            type="button"
            onClick={() => onNavigate("emergencies")}
            className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-black inline-flex items-center gap-1.5"
          >
            <ShieldAlert className="w-4 h-4" /> ER Coordination ({k.active_emergencies ?? 0})
          </button>
        </div>
      </div>

      {/* 14 KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        {cards.map((c) => (
          <div key={c.label} className={`rounded-2xl border p-3.5 shadow-2xs ${c.tone}`}>
            <p className="text-[10px] font-bold uppercase tracking-wider opacity-75">{c.label}</p>
            <p className="text-2xl font-black mt-1">{c.value}</p>
          </div>
        ))}
      </div>

      {/* Live Queue + Upcoming + Doctor Availability */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <Clock className="w-4 h-4 text-cyan-700" /> Live Patient Queue ({(data?.live_queue || []).length})
            </h3>
            <button type="button" onClick={() => onNavigate("queue")} className="text-xs font-bold text-cyan-700 hover:underline">
              Open Full Queue
            </button>
          </div>
          <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
            {(data?.live_queue || []).length === 0 ? (
              <p className="text-slate-500 py-8 text-center">No patients currently waiting today.</p>
            ) : (
              (data?.live_queue || []).map((q: any) => (
                <div key={q.id} className="rounded-2xl border border-slate-200 bg-slate-50/60 p-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded-lg bg-slate-900 text-white text-[10px] font-black">{q.token}</span>
                      <b className="text-slate-900">{q.patient_name}</b>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-cyan-100 text-cyan-800 font-bold">{q.booking_source}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Dr. {q.doctor_name} · {q.scheduled_label} · AI Wait: <b>{q.estimated_wait_minutes} mins</b>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-black">{q.queue_stage}</span>
                    {q.status === "CONFIRMED" && (
                      <button type="button" onClick={() => onQuickCheckIn(q.id)} className="px-2.5 py-1 rounded-xl bg-cyan-700 text-white font-bold">
                        Check In
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <Stethoscope className="w-4 h-4 text-emerald-600" /> Hospital Doctor Status
            </h3>
            <button type="button" onClick={() => onNavigate("availability")} className="text-xs font-bold text-cyan-700 hover:underline">
              View Slots
            </button>
          </div>
          <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
            {(data?.doctor_availability || []).map((d: any) => (
              <div key={d.doctor_id} className="rounded-2xl border border-slate-200 p-3 flex items-center justify-between gap-2">
                <div>
                  <b className="text-slate-900">{d.full_name}</b>
                  <p className="text-[11px] text-slate-500">{d.specialization} · {d.start_time}-{d.end_time}</p>
                </div>
                <div className="text-right">
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-black block">{d.status}</span>
                  <span className="text-[10px] text-slate-500">{d.waiting_count} queued</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Activities + Notifications */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 text-xs">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
            <Calendar className="w-4 h-4 text-sky-600" /> Today&apos;s Appointments Overview ({(data?.todays_appointments || []).length})
          </h3>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {(data?.todays_appointments || []).map((a: any) => (
              <div key={a.id} className="rounded-xl bg-slate-50 border border-slate-200 p-2.5 flex justify-between items-center">
                <div>
                  <b className="text-slate-900">{a.patient_name}</b> <span className="font-mono text-slate-500">({a.appointment_code})</span>
                  <p className="text-[11px] text-slate-500">{a.booking_source} · Dr. {a.doctor_name} · {a.scheduled_label}</p>
                </div>
                <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-black">{a.status}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
            <Bell className="w-4 h-4 text-rose-600" /> Recent Activities &amp; Desk Alerts
          </h3>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {(data?.notifications || []).slice(0, 5).map((n: any) => (
              <div key={`n-${n.id}`} className="rounded-xl bg-rose-50/40 border border-rose-200 p-2.5">
                <p className="font-bold text-slate-900">{n.title}</p>
                <p className="text-[11px] text-slate-600">{n.message}</p>
              </div>
            ))}
            {(data?.recent_activities || []).slice(0, 5).map((act: any) => (
              <div key={`a-${act.id}`} className="rounded-xl bg-slate-50 border border-slate-200 p-2.5 flex justify-between">
                <span><b>{act.action}</b>: {act.detail}</span>
                <span className="text-slate-400 shrink-0 ml-2">{act.created_at}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
