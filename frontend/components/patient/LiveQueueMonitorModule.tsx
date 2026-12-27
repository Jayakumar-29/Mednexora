"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BellRing,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldCheck,
  Ticket,
  Wifi,
} from "lucide-react";
import { Appointment } from "@/types";
import { api } from "@/services/api";

interface LiveQueueMonitorModuleProps {
  appointments: Appointment[];
  onRefresh: () => void;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";

export default function LiveQueueMonitorModule({ appointments, onRefresh }: LiveQueueMonitorModuleProps) {
  const activeApts = appointments.filter((a) =>
    ["CONFIRMED", "CHECKED_IN", "WAITING", "IN_CONSULTATION", "EMERGENCY_DELAYED"].includes(a.status)
  );
  const [selectedId, setSelectedId] = useState<number | null>(activeApts[0]?.id || appointments[0]?.id || null);
  const [liveTelemetry, setLiveTelemetry] = useState<any | null>(null);
  const [streamStatus, setStreamStatus] = useState<"CONNECTING" | "LIVE" | "POLLING">("CONNECTING");
  const [alertThreshold, setAlertThreshold] = useState<number>(2);
  const [checkingIn, setCheckingIn] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedApt = appointments.find((a) => a.id === selectedId) || activeApts[0] || appointments[0] || null;

  useEffect(() => {
    if (!selectedApt) return;
    setSelectedId(selectedApt.id);
    setStreamStatus("CONNECTING");

    let ws: WebSocket | null = null;
    let sse: EventSource | null = null;
    try {
      const wsBase = API_BASE_URL.replace(/^http/i, "ws");
      ws = new WebSocket(`${wsBase}/appointments/ws/${selectedApt.id}`);
      ws.onopen = () => setStreamStatus("LIVE");
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type !== "heartbeat") {
            setLiveTelemetry(data);
          }
        } catch {
          // ignore parse noise
        }
      };
      ws.onerror = () => setStreamStatus("POLLING");
    } catch {
      setStreamStatus("POLLING");
    }

    // Dual SSE fallback subscription
    try {
      sse = new EventSource(`${API_BASE_URL}/appointments/${selectedApt.id}/waiting-time/stream`);
      sse.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          setLiveTelemetry(data);
          setStreamStatus("LIVE");
        } catch {
          // ignore
        }
      };
    } catch {
      // handled gracefully
    }

    return () => {
      if (ws) ws.close();
      if (sse) sse.close();
    };
  }, [selectedApt?.id]);

  const handleOnlineCheckIn = async (aptId: number) => {
    setCheckingIn(true);
    setNotice(null);
    try {
      await api.checkInAppointmentOnline(aptId);
      setNotice("Digital check-in recorded. Please confirm physical arrival at the hospital reception desk upon reaching the clinic.");
      onRefresh();
    } catch (err: any) {
      setNotice(err.message || "Unable to submit online check-in.");
    } finally {
      setCheckingIn(false);
    }
  };

  if (!selectedApt) {
    return (
      <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center text-xs text-slate-500">
        <Ticket className="w-10 h-10 mx-auto mb-2 text-slate-300" />
        No appointments available for live queue tracking yet. Book a slot in Find Hospitals or Find Doctors.
      </div>
    );
  }

  const patientsAhead = liveTelemetry?.patients_ahead ?? selectedApt.patients_ahead ?? 0;
  const estWait = liveTelemetry?.estimated_wait_minutes ?? liveTelemetry?.waiting_time ?? selectedApt.estimated_wait_minutes ?? 0;
  const avgDur = liveTelemetry?.avg_time ?? selectedApt.avg_time ?? 20;
  const token = selectedApt.token || `T-${selectedApt.id + 100}`;
  const isPhysicalVerified = Boolean(selectedApt.physical_arrival_verified);
  const isOnlineChecked = Boolean(selectedApt.patient_checked_in_online);

  return (
    <div className="space-y-5 text-xs">
      <div className="rounded-3xl bg-gradient-to-r from-slate-900 via-sky-950 to-teal-950 p-6 text-white shadow-lg space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-0.5 rounded-full bg-teal-500/20 border border-teal-400/30 text-teal-300 font-black uppercase text-[10px]">
                LIVE HOSPITAL QUEUE MONITOR
              </span>
              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-300">
                <Wifi className="w-3.5 h-3.5" /> {streamStatus === "LIVE" ? "Real-Time WebSocket / SSE Connected" : "Sync Active"}
              </span>
            </div>
            <h3 className="text-xl font-black mt-1">{selectedApt.hospital_name} · {selectedApt.doctor_name}</h3>
            <p className="text-sky-200 text-xs">{selectedApt.appointment_code} · {selectedApt.department}</p>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={selectedApt.id}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              className="rounded-xl bg-slate-900 border border-slate-700 text-white px-3 py-2 text-xs"
            >
              {appointments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.token || a.appointment_code} · {a.doctor_name} ({a.status})
                </option>
              ))}
            </select>
            <button type="button" onClick={onRefresh} className="p-2 rounded-xl bg-white/10 hover:bg-white/20">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rounded-2xl bg-white/10 p-4 border border-white/10">
            <span className="text-[10px] uppercase text-sky-200 font-bold">Your Queue Token</span>
            <p className="text-2xl font-black text-teal-300 mt-1">{token}</p>
            <span className="text-[11px] text-slate-300">Status: {selectedApt.queue_status || selectedApt.status}</span>
          </div>
          <div className="rounded-2xl bg-white/10 p-4 border border-white/10">
            <span className="text-[10px] uppercase text-sky-200 font-bold">Patients Ahead</span>
            <p className="text-2xl font-black mt-1">{patientsAhead}</p>
            <span className="text-[11px] text-slate-300">{patientsAhead <= alertThreshold ? "Your turn is approaching!" : "In active queue"}</span>
          </div>
          <div className="rounded-2xl bg-white/10 p-4 border border-white/10">
            <span className="text-[10px] uppercase text-sky-200 font-bold">Est. Waiting Time</span>
            <p className="text-2xl font-black text-amber-300 mt-1">~{Math.round(estWait)} mins</p>
            <span className="text-[10px] text-slate-300">Approximate ({liveTelemetry?.model_type || "GRADIENT_BOOSTING"})</span>
          </div>
          <div className="rounded-2xl bg-white/10 p-4 border border-white/10">
            <span className="text-[10px] uppercase text-sky-200 font-bold">Avg Consult Time</span>
            <p className="text-2xl font-black mt-1">{Math.round(avgDur)} mins</p>
            <span className="text-[11px] text-slate-300">Estimated — not guaranteed</span>
          </div>
        </div>

        {(selectedApt.status === "EMERGENCY_DELAYED" || selectedApt.priority_level === "URGENT") && (
          <div className="rounded-xl bg-rose-500/20 border border-rose-400/40 px-4 py-2.5 flex items-center gap-2 text-rose-100">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>Clinical priority / emergency adjustments are active in this doctor&apos;s queue; waiting estimates update automatically.</span>
          </div>
        )}
      </div>

      {notice && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-emerald-800 font-bold">{notice}</div>}

      {/* Digital Check-in vs Receptionist Physical Verification */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h4 className="text-sm font-black text-slate-900 flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-teal-600" /> Digital &amp; Physical Arrival Verification</h4>
          <div className="space-y-2">
            <div className="flex items-center justify-between bg-slate-50 p-3 rounded-xl">
              <span>1. Patient Online Check-In</span>
              <span className={`font-black ${isOnlineChecked ? "text-teal-700" : "text-slate-500"}`}>
                {isOnlineChecked ? "CHECKED IN ONLINE" : "NOT CHECKED IN"}
              </span>
            </div>
            <div className="flex items-center justify-between bg-slate-50 p-3 rounded-xl">
              <span>2. Receptionist Physical Desk Verification</span>
              <span className={`font-black ${isPhysicalVerified ? "text-emerald-700" : "text-amber-700"}`}>
                {isPhysicalVerified ? "PHYSICALLY VERIFIED AT HOSPITAL" : "AWAITING FRONT DESK CHECK"}
              </span>
            </div>
          </div>
          {!isOnlineChecked && !["COMPLETED", "CANCELLED", "NO_SHOW"].includes(selectedApt.status) && (
            <button
              type="button"
              disabled={checkingIn}
              onClick={() => handleOnlineCheckIn(selectedApt.id)}
              className="w-full py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-black inline-flex items-center justify-center gap-1.5"
            >
              <CheckCircle2 className="w-4 h-4" /> Submit Digital Check-In (En Route / Arriving)
            </button>
          )}
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h4 className="text-sm font-black text-slate-900 flex items-center gap-2"><BellRing className="w-4 h-4 text-sky-600" /> Turn Alert Preference &amp; Queue Factors</h4>
          <label className="flex items-center justify-between bg-slate-50 p-3 rounded-xl">
            <span>Alert me when patients ahead &le;</span>
            <select value={alertThreshold} onChange={(e) => setAlertThreshold(Number(e.target.value))} className="rounded-lg border border-slate-300 px-2.5 py-1 bg-white font-bold">
              <option value={1}>1 patient ahead</option>
              <option value={2}>2 patients ahead</option>
              <option value={3}>3 patients ahead</option>
              <option value={5}>5 patients ahead</option>
            </select>
          </label>
          <ul className="space-y-1 text-slate-600 pl-4 list-disc">
            {(liveTelemetry?.top_factors || selectedApt.top_factors || ["Queue updates automatically via Doctor & Receptionist portals."]).map((f: string, idx: number) => (
              <li key={idx}>{f}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
