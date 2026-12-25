"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Download, FileSpreadsheet, Loader2, Printer } from "lucide-react";
import { api } from "@/services/api";
import { getStoredToken } from "@/lib/auth";

export default function AdminReportsModule({ hospitals }: { hospitals: any[] }) {
  const [period, setPeriod] = useState("MONTHLY");
  const [hospitalId, setHospitalId] = useState("");
  const [department, setDepartment] = useState("ALL");
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminReports({
        period,
        hospitalId: hospitalId ? Number(hospitalId) : undefined,
        department,
      });
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [period, hospitalId, department]);

  useEffect(() => {
    load();
  }, [load]);

  const exportFile = async (fmt: "xlsx" | "csv") => {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";
    const token = getStoredToken();
    const res = await fetch(`${apiUrl}/admin/portal/reports/export?format=${fmt}&period=${period}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `mednexora_admin_report_${period.toLowerCase()}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const s = data?.summary || {};
  const byHosp: any[] = data?.by_hospital || [];
  const byDept: any[] = data?.by_department || [];
  const maxH = Math.max(1, ...byHosp.map((x) => x.count || 0));

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-violet-600" />
          <div>
            <h2 className="text-base font-black text-slate-900">Platform Reports &amp; Analytics ({period})</h2>
            <p className="text-xs text-slate-500">Hospital-wise, department-wise, cancellation, no-show &amp; emergency analytics from real DB records</p>
          </div>
        </div>
        <div className="flex gap-2 flex-wrap">
          <button type="button" onClick={() => exportFile("xlsx")} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-bold">
            <FileSpreadsheet className="w-3.5 h-3.5" /> Excel (.xlsx)
          </button>
          <button type="button" onClick={() => exportFile("csv")} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-bold">
            <Download className="w-3.5 h-3.5" /> CSV
          </button>
          <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 text-xs font-bold">
            <Printer className="w-3.5 h-3.5" /> Print / PDF
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 text-xs">
        {(["DAILY", "WEEKLY", "MONTHLY", "ALL"] as const).map((p) => (
          <button key={p} type="button" onClick={() => setPeriod(p)} className={`px-3 py-1.5 rounded-xl font-bold border ${period === p ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-700 border-slate-200"}`}>{p}</button>
        ))}
        <select value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 max-w-[220px]">
          <option value="">All Hospitals</option>
          {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
        </select>
        <input placeholder="Filter department..." value={department === "ALL" ? "" : department} onChange={(e) => setDepartment(e.target.value || "ALL")} className="px-3 py-1.5 rounded-xl border border-slate-200" />
      </div>

      {loading ? <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div> : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              ["Appointments", s.total_appointments ?? 0],
              ["Completion Rate", `${s.completion_rate ?? 0}%`],
              ["Cancellation Rate", `${s.cancellation_rate ?? 0}%`],
              ["No-Show Rate", `${s.no_show_rate ?? 0}%`],
              ["Avg Wait Time", `${s.avg_actual_wait_mins ?? 0}m`],
              ["New Patients", s.new_registrations ?? 0],
              ["Emergencies", s.emergencies ?? 0],
              ["Completed", s.completed ?? 0],
              ["Cancelled", s.cancelled ?? 0],
              ["No-Shows", s.no_show ?? 0],
            ].map(([k, v]) => (
              <div key={String(k)} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
                <p className="text-[10px] font-bold uppercase text-slate-500">{k}</p>
                <p className="text-xl font-black text-slate-900 mt-1">{v}</p>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-2xl border border-slate-200 p-4 space-y-2.5">
              <h3 className="text-xs font-black uppercase text-slate-700">Hospital Activity Breakdown</h3>
              {byHosp.length === 0 ? <p className="text-xs text-slate-500">No data in range.</p> : byHosp.map((h) => (
                <div key={h.hospital} className="space-y-1 text-xs">
                  <div className="flex justify-between font-semibold"><span>{h.hospital}</span><b>{h.count}</b></div>
                  <div className="h-2 rounded-full bg-slate-100 overflow-hidden"><div className="h-full bg-violet-600 rounded-full" style={{ width: `${Math.round((h.count / maxH) * 100)}%` }} /></div>
                </div>
              ))}
            </div>
            <div className="rounded-2xl border border-slate-200 p-4 space-y-2.5">
              <h3 className="text-xs font-black uppercase text-slate-700">Department &amp; Specialty Breakdown</h3>
              {byDept.length === 0 ? <p className="text-xs text-slate-500">No data in range.</p> : byDept.map((d) => (
                <div key={d.department} className="flex justify-between bg-slate-50 px-3 py-2 rounded-xl text-xs">
                  <span className="font-semibold text-slate-800">{d.department}</span><b className="text-violet-800">{d.count}</b>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
