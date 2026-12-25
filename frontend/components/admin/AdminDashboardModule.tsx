"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Building2,
  Calendar,
  CheckCircle2,
  Cpu,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Stethoscope,
  Users,
  XCircle,
} from "lucide-react";
import { api } from "@/services/api";

interface AdminDashboardModuleProps {
  hospitals: any[];
  onNavigateModule: (id: string) => void;
}

export default function AdminDashboardModule({ hospitals, onNavigateModule }: AdminDashboardModuleProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [dateRange, setDateRange] = useState("MONTH");
  const [city, setCity] = useState("ALL");
  const [hospitalId, setHospitalId] = useState<string>("");
  const [department, setDepartment] = useState("ALL");

  const load = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.getAdminPortalDashboard({
        dateRange,
        city,
        hospitalId: hospitalId ? Number(hospitalId) : undefined,
        department,
      });
      setData(res);
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to load admin dashboard.");
    } finally {
      setLoading(false);
    }
  }, [dateRange, city, hospitalId, department]);

  useEffect(() => {
    load();
  }, [load]);

  const m = data?.metrics || {};
  const aptTrend: any[] = data?.trends?.appointments || [];
  const maxTrend = Math.max(1, ...aptTrend.map((t) => t.count || 0));

  const metricCards = [
    { label: "Total Hospitals", value: m.total_hospitals ?? 0, sub: `${m.active_hospitals ?? 0} active · ${m.pending_hospitals ?? 0} pending`, icon: Building2, color: "text-sky-600", bg: "bg-sky-50" },
    { label: "Doctors", value: m.total_doctors ?? 0, sub: `${m.active_doctors ?? 0} active · ${m.pending_doctor_verifications ?? 0} pending verify`, icon: Stethoscope, color: "text-indigo-600", bg: "bg-indigo-50" },
    { label: "Registered Patients", value: m.total_patients ?? 0, sub: `+${m.new_patients ?? 0} in period`, icon: Users, color: "text-teal-600", bg: "bg-teal-50" },
    { label: "Appointments", value: m.total_appointments ?? 0, sub: `${m.today_appointments ?? 0} today · ${m.pending_appointments ?? 0} active`, icon: Calendar, color: "text-violet-600", bg: "bg-violet-50" },
    { label: "Completed / Cancelled", value: `${m.completed_appointments ?? 0} / ${m.cancelled_appointments ?? 0}`, sub: "Period outcomes", icon: CheckCircle2, color: "text-emerald-600", bg: "bg-emerald-50" },
    { label: "Emergency Cases", value: m.emergency_cases ?? 0, sub: `${m.active_emergencies ?? 0} active triage`, icon: ShieldAlert, color: "text-rose-600", bg: "bg-rose-50" },
    { label: "Verified Beds", value: m.verified_hospital_beds ?? 0, sub: "Verified hospitals", icon: BedDouble, color: "text-cyan-600", bg: "bg-cyan-50" },
    { label: "AI Wait Model MAE", value: m.ai_model_mae != null ? `${m.ai_model_mae}m` : "N/A", sub: `${m.ai_active_model || "HYBRID"} · R² ${m.ai_model_r2 ?? "—"}`, icon: Cpu, color: "text-amber-600", bg: "bg-amber-50" },
  ];

  return (
    <div className="space-y-6">
      {/* Filters Bar */}
      <div className="rounded-3xl border border-slate-200 bg-white p-4 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {(["TODAY", "WEEK", "MONTH", "ALL"] as const).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setDateRange(r)}
              className={`px-3 py-1.5 rounded-xl font-bold border ${dateRange === r ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-700 border-slate-200"}`}
            >
              {r}
            </button>
          ))}
          <select value={city} onChange={(e) => setCity(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Cities</option>
            {(data?.filters?.cities || []).map((c: string) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold max-w-[210px]">
            <option value="">All Hospitals</option>
            {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
          </select>
          <select value={department} onChange={(e) => setDepartment(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Departments</option>
            {(data?.filters?.departments || []).map((d: string) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>

        <button type="button" onClick={load} className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 hover:bg-slate-50">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-violet-600" : ""}`} /> Sync Metrics
        </button>
      </div>

      {loading && !data ? (
        <div className="py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div>
      ) : (
        <>
          {/* 8 Primary Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {metricCards.map((c) => {
              const Icon = c.icon;
              return (
                <div key={c.label} className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wide text-slate-500">{c.label}</span>
                    <span className={`p-2 rounded-xl ${c.bg} ${c.color}`}><Icon className="w-4 h-4" /></span>
                  </div>
                  <p className="mt-3 text-2xl font-black text-slate-900">{c.value}</p>
                  <p className="mt-1 text-[11px] font-semibold text-slate-500">{c.sub}</p>
                </div>
              );
            })}
          </div>

          {/* Trends + Notifications + Audit */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <h3 className="text-sm font-black text-slate-900">Appointment Activity Trend</h3>
                <button type="button" onClick={() => onNavigateModule("reports")} className="text-xs font-bold text-violet-700 hover:underline">Full Reports →</button>
              </div>
              {aptTrend.length === 0 ? (
                <p className="text-xs text-slate-500 py-8 text-center">No appointments in the selected filter range.</p>
              ) : (
                <div className="flex items-end gap-2 h-36 pt-3 overflow-x-auto">
                  {aptTrend.map((t) => (
                    <div key={t.date} className="flex-1 min-w-[42px] flex flex-col items-center gap-1">
                      <span className="text-[10px] font-bold text-slate-700">{t.count}</span>
                      <div className="w-full max-w-[30px] h-24 bg-slate-100 rounded-t-lg flex items-end overflow-hidden">
                        <div className="w-full bg-violet-600 rounded-t-lg" style={{ height: `${Math.max(8, Math.round((t.count / maxTrend) * 100))}%` }} />
                      </div>
                      <span className="text-[9px] text-slate-500">{t.date.slice(5)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <h3 className="text-sm font-black text-slate-900 flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-rose-600" /> Critical System Alerts
                </h3>
                <button type="button" onClick={() => onNavigateModule("notifications")} className="text-xs font-bold text-violet-700 hover:underline">Manage →</button>
              </div>
              <div className="space-y-2 max-h-[180px] overflow-y-auto pr-1">
                {(data?.critical_notifications || []).length === 0 ? (
                  <p className="text-xs text-slate-500 py-4 text-center">No critical alerts currently.</p>
                ) : (
                  data.critical_notifications.map((n: any) => (
                    <div key={n.id} className="rounded-2xl border border-rose-100 bg-rose-50/50 p-2.5 text-xs">
                      <div className="flex justify-between font-bold text-rose-900">
                        <span>{n.title}</span>
                        <span className="text-[10px] text-slate-500">{n.created_at}</span>
                      </div>
                      <p className="text-[11px] text-slate-600 truncate">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Hospital-wise & Doctor-wise Activity Tables */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex justify-between items-center border-b border-slate-100 pb-3 mb-3">
                <h3 className="text-sm font-black text-slate-900">Hospital-Wise Activity</h3>
                <button type="button" onClick={() => onNavigateModule("hospitals")} className="text-xs font-bold text-violet-700">Open Directory →</button>
              </div>
              <div className="overflow-x-auto max-h-[260px]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Hospital</th><th className="px-3 py-2">Doctors</th><th className="px-3 py-2">Beds</th><th className="px-3 py-2">Appts</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(data?.hospital_activity || []).map((h: any) => (
                      <tr key={h.hospital_id}>
                        <td className="px-3 py-2 font-bold text-slate-900">{h.hospital_name}<span className="block text-[10px] font-normal text-slate-500">{h.city} · {h.verification_status}</span></td>
                        <td className="px-3 py-2">{h.doctors}</td>
                        <td className="px-3 py-2">{h.beds}</td>
                        <td className="px-3 py-2 font-black text-violet-800">{h.appointments}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex justify-between items-center border-b border-slate-100 pb-3 mb-3">
                <h3 className="text-sm font-black text-slate-900">Doctor-Wise Appointment Stats</h3>
                <button type="button" onClick={() => onNavigateModule("doctors")} className="text-xs font-bold text-violet-700">Manage Doctors →</button>
              </div>
              <div className="overflow-x-auto max-h-[260px]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Doctor</th><th className="px-3 py-2">Appts</th><th className="px-3 py-2">Completed</th><th className="px-3 py-2">Rating</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(data?.doctor_stats || []).map((d: any) => (
                      <tr key={d.doctor_id}>
                        <td className="px-3 py-2 font-bold text-slate-900">{d.full_name}<span className="block text-[10px] font-normal text-slate-500">{d.specialization}</span></td>
                        <td className="px-3 py-2 font-bold">{d.appointments}</td>
                        <td className="px-3 py-2 text-emerald-700 font-bold">{d.completed}</td>
                        <td className="px-3 py-2 font-black text-amber-700">{Number(d.rating ?? 0).toFixed(1)} ★</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
