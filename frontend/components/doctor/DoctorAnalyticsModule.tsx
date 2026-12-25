"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Download, FileSpreadsheet, Loader2, Printer, Sparkles } from "lucide-react";
import { api } from "@/services/api";
import { getStoredToken } from "@/lib/auth";

export default function DoctorAnalyticsModule() {
  const [period, setPeriod] = useState<"DAILY" | "WEEKLY" | "MONTHLY" | "ALL">("MONTHLY");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorAnalytics(period, startDate || undefined, endDate || undefined);
      setData(res);
    } catch (err: any) {
      setNotice(err.message || "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [period, startDate, endDate]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDownload = async (format: "csv" | "xlsx") => {
    try {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";
      const token = getStoredToken();
      const res = await fetch(`${apiUrl}/doctors/portal/analytics/export?format=${format}&period=${period}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `mednexora_doctor_report_${period.toLowerCase()}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      setNotice(err.message || "Download failed.");
    }
  };

  const s = data?.summary || {};
  const series: any[] = data?.daily_series || [];
  const maxVal = Math.max(1, ...series.map((d) => d.total || 0));

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-bold text-rose-800">{notice}</div>
      )}

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-teal-600" />
            <div>
              <h2 className="text-base font-black text-slate-900">Clinical Reports &amp; AI Performance Analytics</h2>
              <p className="text-xs text-slate-500">Live practice metrics, wait/duration trends, AI prediction MAE &amp; Excel/PDF export</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => handleDownload("xlsx")} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold">
              <FileSpreadsheet className="w-3.5 h-3.5" /> Export Excel (.xlsx)
            </button>
            <button type="button" onClick={() => handleDownload("csv")} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold">
              <Download className="w-3.5 h-3.5" /> Export CSV
            </button>
            <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-bold">
              <Printer className="w-3.5 h-3.5" /> Print / PDF
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(["DAILY", "WEEKLY", "MONTHLY", "ALL"] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => { setPeriod(p); setStartDate(""); setEndDate(""); }}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border ${
                period === p && !startDate ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-700 border-slate-200"
              }`}
            >
              {p}
            </button>
          ))}
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs" />
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs" />
        </div>

        {loading ? (
          <div className="py-12 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-teal-600" /></div>
        ) : (
          <>
            <div className="rounded-2xl bg-slate-900 text-white p-4 space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs font-black uppercase text-teal-300">
                <Sparkles className="w-4 h-4" /> AI-Generated Report Summary
              </div>
              <p className="text-xs text-slate-200 leading-relaxed">{data?.ai_report_summary}</p>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
              {[
                ["Appointments", s.total_appointments ?? 0],
                ["Completion Rate", `${s.completion_rate ?? 0}%`],
                ["Cancellation Rate", `${s.cancellation_rate ?? 0}%`],
                ["No-Show Rate", `${s.no_show_rate ?? 0}%`],
                ["Avg Wait Time", `${s.avg_wait_minutes ?? 0}m`],
                ["Avg Consult", `${s.avg_consultation_minutes ?? 0}m`],
                ["Emergencies", s.emergency_cases ?? 0],
                ["Prescriptions", s.prescriptions_issued ?? 0],
                ["Follow-Ups", s.follow_ups ?? 0],
                ["Patient Rating", `${Number(s.patient_rating ?? 0).toFixed(1)} ★`],
                ["Reviews", s.patient_reviews ?? 0],
                ["AI Pred MAE", s.ai_prediction_mae != null ? `±${s.ai_prediction_mae}m` : "N/A"],
              ].map(([label, val]) => (
                <div key={String(label)} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
                  <p className="text-[10px] font-bold uppercase text-slate-500">{label}</p>
                  <p className="text-xl font-black text-slate-900 mt-1">{val}</p>
                </div>
              ))}
            </div>

            {/* Interactive SVG Trend Chart */}
            <div className="rounded-2xl border border-slate-200 p-4 space-y-3">
              <h3 className="text-xs font-black uppercase text-slate-700">Appointment Volume &amp; Completion Chart</h3>
              {series.length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center">No consultation records in this date range.</p>
              ) : (
                <div className="flex items-end gap-2 h-40 pt-4 overflow-x-auto">
                  {series.map((d) => {
                    const hPct = Math.round(((d.total || 0) / maxVal) * 100);
                    const cPct = Math.round(((d.completed || 0) / maxVal) * 100);
                    return (
                      <div key={d.date} className="flex-1 min-w-[44px] flex flex-col items-center gap-1 group">
                        <span className="text-[10px] font-bold text-slate-600">{d.total}</span>
                        <div className="w-full max-w-[34px] h-24 bg-slate-100 rounded-t-lg relative flex items-end overflow-hidden">
                          <div className="w-full bg-sky-300 transition-all" style={{ height: `${hPct}%` }} />
                          <div className="w-full bg-emerald-600 absolute bottom-0 left-0 transition-all" style={{ height: `${cPct}%` }} />
                        </div>
                        <span className="text-[9px] font-semibold text-slate-500">{d.date.slice(5)}</span>
                      </div>
                    );
                  })}
                </div>
              )}
              <div className="flex gap-4 text-[10px] font-bold text-slate-500">
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-sky-300 inline-block" /> Total</span>
                <span className="inline-flex items-center gap-1"><span className="w-2.5 h-2.5 rounded bg-emerald-600 inline-block" /> Completed</span>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
