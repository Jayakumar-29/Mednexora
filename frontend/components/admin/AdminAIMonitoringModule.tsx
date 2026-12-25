"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Database, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import { api } from "@/services/api";
import AdminFeedbackTelemetry from "@/components/AdminFeedbackTelemetry";

export default function AdminAIMonitoringModule({ feedbackTelemetry, onRefreshFeedback }: { feedbackTelemetry: any; onRefreshFeedback: () => void }) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminAIMonitoring();
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const perf = data?.live_performance || {};
  const models: any[] = data?.models || [];
  const errs = perf.error_distribution || {};

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-bold text-emerald-900 flex items-center justify-between gap-2">
        <span className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-700 shrink-0" />
          <span>{data?.read_only_notice || "Trained waiting-time AI/ML/DL weights, architecture, and preprocessing are preserved read-only."}</span>
        </span>
        <button type="button" onClick={load} className="inline-flex items-center gap-1 px-3 py-1 rounded-xl bg-white border border-emerald-200 text-emerald-900">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {loading && !data ? (
        <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[
              ["Predictions Logged", perf.total_predictions_logged ?? 0],
              ["Actuals Evaluated", perf.actuals_evaluated ?? 0],
              ["Live Actual MAE", perf.live_mae != null ? `${perf.live_mae}m` : "N/A"],
              ["Emergency Recalcs", perf.emergency_recalculations ?? 0],
              ["AI Assistant Queries", perf.llm_queries_total ?? 0],
            ].map(([k, v]) => (
              <div key={String(k)} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
                <p className="text-[10px] font-bold uppercase text-slate-500">{k}</p>
                <p className="text-2xl font-black text-slate-900 mt-1">{v}</p>
              </div>
            ))}
          </div>

          {/* Registered Trained Models Table (Read-Only) */}
          <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-violet-700" />
              <h3 className="text-sm font-black text-slate-900">Registered Waiting-Time Models (Read-Only Inspection)</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr><th className="px-4 py-2.5">Model</th><th className="px-4 py-2.5">Version</th><th className="px-4 py-2.5">MAE</th><th className="px-4 py-2.5">RMSE</th><th className="px-4 py-2.5">R² Score</th><th className="px-4 py-2.5">Samples</th><th className="px-4 py-2.5">Status</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {models.map((m) => (
                    <tr key={m.model_name}>
                      <td className="px-4 py-2.5 font-extrabold text-slate-900">{m.model_name}</td>
                      <td className="px-4 py-2.5">{m.version}</td>
                      <td className="px-4 py-2.5 font-black text-sky-800">{m.mae}m</td>
                      <td className="px-4 py-2.5">{m.rmse}</td>
                      <td className="px-4 py-2.5 font-bold">{m.r2}</td>
                      <td className="px-4 py-2.5">{m.training_samples}</td>
                      <td className="px-4 py-2.5"><span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${m.is_active ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>{m.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <h3 className="text-sm font-black text-slate-900">Prediction Error Distribution &amp; Actuals</h3>
              <div className="grid grid-cols-4 gap-2 text-center text-xs">
                {Object.entries(errs).map(([bucket, cnt]) => (
                  <div key={bucket} className="rounded-xl bg-slate-50 border border-slate-200 p-2.5">
                    <p className="text-[10px] font-bold text-slate-500">{bucket}</p>
                    <p className="text-lg font-black text-slate-900">{String(cnt)}</p>
                  </div>
                ))}
              </div>
              <div className="max-h-[200px] overflow-y-auto space-y-1.5 text-xs">
                {(data?.actual_vs_predicted || []).map((a: any, i: number) => (
                  <div key={i} className="flex justify-between bg-slate-50 px-3 py-1.5 rounded-lg">
                    <span>Appt #{a.appointment_id} · Actual {a.actual_wait}m</span>
                    <span className="font-bold text-sky-800">Error: {a.prediction_error != null ? `${a.prediction_error}m` : "—"}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <h3 className="text-sm font-black text-slate-900 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-indigo-600" /> Hospital / Doctor Prediction Volume &amp; Emergency Shifts
              </h3>
              <div className="max-h-[120px] overflow-y-auto space-y-1 text-xs">
                {(data?.hospital_prediction_counts || []).map((h: any) => (
                  <div key={h.hospital_id} className="flex justify-between bg-slate-50 px-3 py-1.5 rounded-lg">
                    <span>{h.hospital_name}</span><b>{h.count}</b>
                  </div>
                ))}
              </div>
              <div className="max-h-[120px] overflow-y-auto space-y-1 text-xs border-t pt-2">
                {(data?.emergency_impact_events || []).map((e: any) => (
                  <div key={e.id} className="flex justify-between bg-rose-50 px-3 py-1.5 rounded-lg text-rose-900">
                    <span>{e.event_type} (Dr #{e.doctor_id})</span><span>{e.timestamp}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}

      {/* Existing Neural Care Resonance Telemetry & Averaged Doctor Ratings preserved here */}
      <AdminFeedbackTelemetry telemetry={feedbackTelemetry} onRefresh={onRefreshFeedback} />
    </div>
  );
}
