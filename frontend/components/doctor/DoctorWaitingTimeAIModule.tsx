"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Brain,
  Clock,
  Cpu,
  History,
  Loader2,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { api } from "@/services/api";

export default function DoctorWaitingTimeAIModule({ onSyncTrigger }: { onSyncTrigger?: () => void }) {
  const [data, setData] = useState<any>(null);
  const [model, setModel] = useState("HYBRID_ENSEMBLE");
  const [loading, setLoading] = useState(true);
  const [recalcing, setRecalcing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorAIWaitingTime(model);
      setData(res);
    } catch (err: any) {
      setNotice(err.message || "Failed to load AI waiting-time telemetry.");
    } finally {
      setLoading(false);
    }
  }, [model]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRecalculate = async () => {
    setRecalcing(true);
    try {
      const res = await api.recalculateDoctorQueueAI("Doctor triggered dynamic AI recalculation", true);
      setNotice(`${res.message} Notified ${res.patients_notified || 0} waiting patient(s).`);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Recalculation error.");
    } finally {
      setRecalcing(false);
    }
  };

  const preds: any[] = data?.patient_predictions || [];
  const comparisons: any[] = data?.actual_vs_predicted || [];
  const history: any[] = data?.prediction_history || [];
  const registered: any[] = data?.registered_models || [];

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-bold text-teal-900 flex justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      {/* Top Engine Header */}
      <div className="rounded-3xl bg-gradient-to-r from-slate-950 via-sky-950 to-teal-950 text-white p-6 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="p-1.5 rounded-xl bg-teal-500/20 text-teal-300 border border-teal-400/30">
                <Brain className="w-4 h-4" />
              </span>
              <span className="text-xs font-black uppercase tracking-wider text-teal-300">
                INTEGRATED TRAINED AI WAITING-TIME ENGINE (READ-ONLY WEIGHTS)
              </span>
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-200 border border-emerald-400/30 inline-flex items-center gap-1">
                <ShieldCheck className="w-3 h-3" /> Protected Model Weights Preserved
              </span>
            </div>
            <h2 className="text-xl font-black mt-1">Dynamic Queue Prediction, Emergency Impact &amp; Accuracy Telemetry</h2>
            <p className="text-xs text-slate-300 mt-0.5">
              Powered by existing Random Forest, Gradient Boosting, LSTM &amp; GRU sequence pipeline (`HybridWaitingTimeEngine`).
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="rounded-xl bg-white/10 border border-white/20 px-3 py-2 text-xs font-bold text-white"
            >
              <option className="text-slate-900" value="HYBRID_ENSEMBLE">Hybrid Ensemble (Active)</option>
              <option className="text-slate-900" value="GRADIENT_BOOSTING">Gradient Boosting ML</option>
              <option className="text-slate-900" value="RANDOM_FOREST">Random Forest ML</option>
              <option className="text-slate-900" value="LSTM">PyTorch LSTM Sequence</option>
              <option className="text-slate-900" value="GRU">PyTorch GRU Sequence</option>
            </select>
            <button
              type="button"
              disabled={recalcing}
              onClick={handleRecalculate}
              className="px-4 py-2 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 text-xs font-black transition disabled:opacity-60 inline-flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${recalcing ? "animate-spin" : ""}`} />
              <span>{recalcing ? "Recalculating..." : "Recalculate & Sync Patients"}</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {[
            ["Active Queue", data?.queue_count ?? 0, "Patients queued"],
            ["Avg Predicted Wait", `${data?.avg_predicted_wait ?? 0}m`, "Live forecast"],
            ["Max Queue Delay", `${data?.max_predicted_wait ?? 0}m`, "Tail wait ETA"],
            ["Emergency Impact", `+${data?.emergency_impact_estimated_delay_mins ?? 0}m`, `${data?.active_emergency_count ?? 0} active emergency`],
            ["Live Model MAE", data?.live_mae_minutes != null ? `${data.live_mae_minutes}m` : "Awaiting actuals", "Actual vs Predicted"],
          ].map(([k, v, sub]) => (
            <div key={String(k)} className="rounded-2xl bg-white/10 border border-white/15 p-3">
              <p className="text-[10px] font-bold uppercase text-teal-200">{k}</p>
              <p className="text-2xl font-black mt-0.5">{v}</p>
              <p className="text-[10px] text-slate-300">{sub}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Per-Patient Live AI Predictions */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <Clock className="w-4 h-4 text-sky-600" />
            <h3 className="text-sm font-black text-slate-900">Individual Patient Waiting-Time Predictions ({preds.length})</h3>
          </div>
          <button type="button" onClick={load} className="text-xs font-bold text-slate-600 hover:text-slate-900">
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-teal-600" /></div>
        ) : preds.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center bg-slate-50 rounded-2xl">No active waiting or upcoming patients in queue.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {preds.map((p) => (
              <div key={p.appointment_id} className="rounded-2xl border border-slate-200 p-4 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded-lg bg-slate-900 text-white text-[10px] font-black">{p.token}</span>
                      <b className="text-xs text-slate-900">{p.patient_name}</b>
                      <span className="text-[10px] font-bold text-sky-700 bg-sky-50 px-2 py-0.5 rounded-full">{p.status}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-1">
                      {p.patients_ahead} patient(s) ahead · Model: <b>{p.model_type}</b> ({p.model_version})
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-xl font-black text-sky-800">~{p.predicted_wait_minutes}m</p>
                    <p className="text-[10px] text-slate-500">CI {p.confidence_interval_low}–{p.confidence_interval_high}m</p>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-50 rounded-xl p-2.5 border border-slate-100">
                  <div>
                    <span className="text-slate-500">Expected Start:</span>{" "}
                    <b className="text-slate-900">{new Date(p.expected_start_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</b>
                  </div>
                  <div>
                    <span className="text-slate-500">Expected Done:</span>{" "}
                    <b className="text-slate-900">{new Date(p.expected_completion_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</b>
                  </div>
                </div>
                {p.top_factors?.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {p.top_factors.map((f: string, idx: number) => (
                      <span key={idx} className="text-[10px] px-2 py-0.5 rounded bg-teal-50 text-teal-800 border border-teal-200">{f}</span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Actual vs Predicted Comparison + Prediction History */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3 mb-3">
            <TrendingUp className="w-4 h-4 text-emerald-600" />
            <h3 className="text-sm font-black text-slate-900">Actual vs Predicted Waiting-Time Comparison</h3>
          </div>
          {comparisons.length === 0 ? (
            <p className="text-xs text-slate-500 py-8 text-center">Complete consultations to record ground-truth actual wait vs AI prediction errors.</p>
          ) : (
            <div className="overflow-x-auto max-h-[300px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Appt #</th>
                    <th className="px-3 py-2">Scheduled</th>
                    <th className="px-3 py-2">Predicted Wait</th>
                    <th className="px-3 py-2">Actual Wait</th>
                    <th className="px-3 py-2">Abs Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comparisons.map((c, idx) => (
                    <tr key={idx}>
                      <td className="px-3 py-2 font-bold">#{c.appointment_id}</td>
                      <td className="px-3 py-2 text-slate-600">{c.scheduled_time}</td>
                      <td className="px-3 py-2 font-bold text-sky-700">{c.predicted_wait != null ? `${c.predicted_wait}m` : "—"}</td>
                      <td className="px-3 py-2 font-bold text-slate-900">{c.actual_wait}m</td>
                      <td className="px-3 py-2 font-black text-emerald-700">{c.absolute_error != null ? `±${c.absolute_error}m` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div>
            <div className="flex items-center gap-2 border-b border-slate-100 pb-2.5 mb-2.5">
              <History className="w-4 h-4 text-indigo-600" />
              <h3 className="text-sm font-black text-slate-900">Prediction History ({history.length})</h3>
            </div>
            <div className="space-y-2 max-h-[160px] overflow-y-auto pr-1">
              {history.length === 0 ? (
                <p className="text-xs text-slate-500 py-4 text-center">No persisted predictions yet.</p>
              ) : (
                history.map((h) => (
                  <div key={h.id} className="flex justify-between items-center text-xs bg-slate-50 rounded-xl px-3 py-2">
                    <span>Appt #{h.appointment_id} · <b>{h.model_type}</b></span>
                    <span className="font-black text-sky-800">{h.predicted_wait_minutes}m</span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div>
            <div className="flex items-center gap-2 border-b border-slate-100 pb-2 mb-2">
              <Cpu className="w-4 h-4 text-violet-600" />
              <h4 className="text-xs font-black uppercase text-slate-700">Trained Model Registry (Protected)</h4>
            </div>
            <div className="space-y-1.5">
              {registered.map((m) => (
                <div key={m.model_name} className="flex justify-between text-[11px] bg-slate-50 px-3 py-1.5 rounded-lg">
                  <span className="font-bold text-slate-800">{m.model_name} ({m.version})</span>
                  <span className="text-slate-600">MAE {m.mae}m · R² {m.r2}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
