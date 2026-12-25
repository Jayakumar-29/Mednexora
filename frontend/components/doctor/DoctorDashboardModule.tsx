"use client";

import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Calendar,
  CalendarCheck2,
  CheckCircle2,
  Clock,
  FileText,
  FlaskConical,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Star,
  Stethoscope,
  Users,
  XCircle,
  ArrowRight,
  Bell,
} from "lucide-react";

interface DoctorDashboardModuleProps {
  data: any;
  loading: boolean;
  onRefresh: () => void;
  onNavigateModule: (moduleId: string) => void;
  onQuickAction: (appointmentId: number, action: string) => void;
  onOpenRx: (appointment: any) => void;
}

export default function DoctorDashboardModule({
  data,
  loading,
  onRefresh,
  onNavigateModule,
  onQuickAction,
  onOpenRx,
}: DoctorDashboardModuleProps) {
  const [statsPeriod, setStatsPeriod] = useState<"daily" | "weekly" | "monthly">("daily");

  const kpis = data?.kpis || {};
  const avail = data?.availability || {};
  const periodBucket = data?.period_stats?.[statsPeriod] || {};
  const queue = data?.todays_queue || [];
  const activities = data?.recent_activities || [];
  const doc = data?.doctor || {};

  const kpiCards = [
    { label: "Total Patients", value: kpis.total_patients ?? 0, icon: Users, color: "text-sky-600", bg: "bg-sky-50" },
    { label: "Today's Patients", value: kpis.todays_patients ?? 0, icon: Calendar, color: "text-teal-600", bg: "bg-teal-50" },
    { label: "Upcoming", value: kpis.upcoming_appointments ?? 0, icon: CalendarCheck2, color: "text-indigo-600", bg: "bg-indigo-50" },
    { label: "Completed", value: kpis.completed_appointments ?? 0, icon: CheckCircle2, color: "text-emerald-600", bg: "bg-emerald-50" },
    { label: "Cancelled", value: kpis.cancelled_appointments ?? 0, icon: XCircle, color: "text-rose-600", bg: "bg-rose-50" },
    { label: "Waiting Queue", value: kpis.waiting_patients ?? 0, icon: Clock, color: "text-amber-600", bg: "bg-amber-50" },
    { label: "Emergency Cases", value: kpis.emergency_cases ?? 0, icon: ShieldAlert, color: "text-rose-700", bg: "bg-rose-100" },
    { label: "Follow-Ups", value: kpis.follow_up_appointments ?? 0, icon: RefreshCw, color: "text-cyan-600", bg: "bg-cyan-50" },
    { label: "Pending Rx", value: kpis.pending_prescriptions ?? 0, icon: FileText, color: "text-violet-600", bg: "bg-violet-50" },
    { label: "Pending Reports", value: kpis.pending_medical_reports ?? 0, icon: FlaskConical, color: "text-orange-600", bg: "bg-orange-50" },
    { label: "Avg Wait Time", value: `${kpis.avg_waiting_time_minutes ?? 0}m`, icon: Clock, color: "text-sky-700", bg: "bg-sky-50" },
    { label: "Avg Consult Dur", value: `${kpis.avg_consultation_duration_minutes ?? 0}m`, icon: Stethoscope, color: "text-emerald-700", bg: "bg-emerald-50" },
  ];

  return (
    <div className="space-y-6">
      {/* AI Workload Summary & Doctor Availability Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-3xl bg-gradient-to-br from-slate-900 via-teal-950 to-slate-900 text-white p-6 shadow-lg border border-teal-500/20">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-teal-300">
              <Sparkles className="w-4 h-4" />
              <span>AI-Generated Daily Workload Summary (Live DB)</span>
            </div>
            <span className="px-3 py-1 rounded-full text-[11px] font-black bg-teal-500/20 border border-teal-400/30 text-teal-200">
              {data?.workload_band || "Light"} Workload · {data?.workload_percent ?? 0}% Capacity
            </span>
          </div>
          <p className="mt-3 text-sm text-slate-100 leading-relaxed">
            {data?.ai_workload_summary || "Synchronizing real-time clinical queue telemetry..."}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigateModule("ai_waiting_time")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-extrabold transition"
            >
              <span>Inspect AI Queue Predictions</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onNavigateModule("emergencies")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-extrabold transition"
            >
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>Emergency Console ({kpis.emergency_cases ?? 0})</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigateModule("notifications")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-bold transition"
            >
              <Bell className="w-3.5 h-3.5 text-amber-300" />
              <span>Alerts ({kpis.unread_notifications ?? 0} unread)</span>
            </button>
          </div>
        </div>

        <div className="lg:col-span-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-black uppercase tracking-wider text-slate-500">Availability &amp; Rating</span>
              <button
                type="button"
                onClick={onRefresh}
                className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600"
                title="Refresh Live Dashboard"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-teal-600" : ""}`} />
              </button>
            </div>
            <div className="mt-3 flex items-center justify-between">
              <div>
                <p className="text-lg font-black text-slate-900">{(avail.status || "AVAILABLE").replaceAll("_", " ")}</p>
                <p className="text-xs text-slate-500">
                  Shift: {avail.start_time || "09:00"} – {avail.end_time || "17:00"} ({avail.consultation_minutes || 20}m/slot)
                </p>
              </div>
              <div className="text-right">
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-amber-50 border border-amber-200 text-xs font-black text-amber-800">
                  <Star className={`w-3.5 h-3.5 ${(doc.review_count ?? 0) > 0 ? "fill-amber-400 text-amber-500" : "text-slate-400"}`} />
                  {Number(doc.rating ?? 0).toFixed(1)}
                </span>
                <p className="text-[10px] text-slate-500 mt-0.5">{doc.review_count ?? 0} reviews</p>
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigateModule("schedule")}
            className="mt-4 w-full py-2 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-xs font-extrabold transition"
          >
            Manage Schedule &amp; Breaks
          </button>
        </div>
      </div>

      {/* 12 Live KPI Tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">{c.label}</span>
                <span className={`p-1.5 rounded-xl ${c.bg} ${c.color}`}>
                  <Icon className="w-4 h-4" />
                </span>
              </div>
              <p className="mt-2.5 text-2xl font-black text-slate-900">{c.value}</p>
            </div>
          );
        })}
      </div>

      {/* Period Stats Switcher + Today's Real-Time Queue + Recent Activities */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Today's Live Queue + Daily/Weekly/Monthly Stats */}
        <div className="lg:col-span-7 space-y-5">
          <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-black text-slate-900">Clinical Activity Statistics</h3>
                <p className="text-xs text-slate-500">Live aggregated database metrics across timeframes</p>
              </div>
              <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-bold">
                {(["daily", "weekly", "monthly"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => setStatsPeriod(p)}
                    className={`px-3 py-1 rounded-lg capitalize transition ${
                      statsPeriod === p ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-4 grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-center">
              {[
                ["Total", periodBucket.total ?? 0, "text-slate-900"],
                ["Completed", periodBucket.completed ?? 0, "text-emerald-700"],
                ["Upcoming/Wait", periodBucket.waiting_or_upcoming ?? 0, "text-sky-700"],
                ["Cancelled", periodBucket.cancelled ?? 0, "text-rose-700"],
                ["No-Show", periodBucket.no_show ?? 0, "text-amber-700"],
              ].map(([lbl, val, cls]) => (
                <div key={String(lbl)} className="rounded-2xl bg-slate-50 border border-slate-100 p-3">
                  <p className="text-[10px] font-bold uppercase text-slate-500">{lbl}</p>
                  <p className={`text-xl font-black mt-1 ${cls}`}>{val}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-3">
              <div>
                <h3 className="text-sm font-black text-slate-900">Today&apos;s Active Patient Queue ({queue.length})</h3>
                <p className="text-xs text-slate-500">Real-time synchronization with Patient Portal tokens &amp; AI ETA</p>
              </div>
              <button
                type="button"
                onClick={() => onNavigateModule("appointments")}
                className="text-xs font-bold text-teal-700 hover:underline"
              >
                Open Full Appointments →
              </button>
            </div>
            {queue.length === 0 ? (
              <p className="text-xs text-slate-500 py-6 text-center bg-slate-50 rounded-2xl border border-slate-100">
                No appointments scheduled for today yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {queue.slice(0, 6).map((item: any) => (
                  <div key={item.id} className="rounded-2xl border border-slate-200/80 p-3.5 flex flex-wrap items-center justify-between gap-3 hover:border-teal-300 transition">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="px-2 py-0.5 rounded-lg bg-slate-900 text-white text-[11px] font-black">{item.token}</span>
                        <span className="text-xs font-extrabold text-slate-900">{item.patient_name}</span>
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200">
                          {item.status_label}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 mt-1">
                        {item.scheduled_time} · {item.appointment_type} · AI Est Wait: <b>~{item.estimated_wait_minutes}m</b>
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {item.status === "CONFIRMED" && (
                        <button
                          type="button"
                          onClick={() => onQuickAction(item.id, "ARRIVED")}
                          className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold"
                        >
                          Arrived
                        </button>
                      )}
                      {(item.status === "CONFIRMED" || item.status === "WAITING") && (
                        <button
                          type="button"
                          onClick={() => onQuickAction(item.id, "START")}
                          className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-bold inline-flex items-center gap-1"
                        >
                          <Play className="w-3 h-3" /> Start
                        </button>
                      )}
                      {item.status === "IN_CONSULTATION" && (
                        <button
                          type="button"
                          onClick={() => onQuickAction(item.id, "COMPLETE")}
                          className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-bold"
                        >
                          Complete
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => onOpenRx(item)}
                        className="px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-teal-800 border border-teal-200 text-[11px] font-bold"
                      >
                        e-Rx
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right: Recent Patient Activities */}
        <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3 mb-3">
            <Activity className="w-4 h-4 text-teal-600" />
            <h3 className="text-sm font-black text-slate-900">Recent Patient &amp; Queue Activities</h3>
          </div>
          <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
            {activities.length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">No recent clinical activity recorded.</p>
            ) : (
              activities.map((act: any) => (
                <div key={act.id} className="rounded-2xl border border-slate-100 bg-slate-50/70 p-3 flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-extrabold text-slate-900">{act.title}</p>
                    <p className="text-[11px] text-slate-600 mt-0.5">{act.detail}</p>
                  </div>
                  <span className="text-[10px] font-semibold text-slate-400 shrink-0">{act.time}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
