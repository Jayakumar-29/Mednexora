"use client";

import React, { useState, useEffect, useMemo } from "react";
import {
  Activity,
  Users,
  Sparkles,
  CheckCircle2,
  RefreshCw,
  Building2,
  Stethoscope,
  ArrowRight,
  X,
  Hourglass,
  Clock,
  Ticket,
} from "lucide-react";
import { Appointment } from "@/types";
import { api } from "@/services/api";

interface WaitingTimePredictionBarProps {
  activeAppointment?: Appointment | null;
  city?: string;
  onRefresh?: () => void;
  onBookClick?: () => void;
}

interface LiveHospitalQueueItem {
  hospital_id: number;
  hospital_name: string;
  city: string;
  area: string;
  doctor_name: string;
  department: string;
  waiting_time: number;
  avg_time: number;
  patients_ahead: number;
  status_label: string;
}

function formatDigitalCountdown(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  if (hrs > 0) {
    return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function WaitingTimePredictionBar({
  activeAppointment,
  city,
  onRefresh,
  onBookClick,
}: WaitingTimePredictionBarProps) {
  const [livePrediction, setLivePrediction] = useState<any>(null);
  const [isLiveConnected, setIsLiveConnected] = useState<boolean>(false);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [showExplainer, setShowExplainer] = useState<boolean>(false);
  const [explainerData, setExplainerData] = useState<any>(null);
  const [loadingExplainer, setLoadingExplainer] = useState<boolean>(false);
  const [liveHospitals, setLiveHospitals] = useState<LiveHospitalQueueItem[]>([]);
  const [countdownSeconds, setCountdownSeconds] = useState<number>(0);

  const apt = activeAppointment;

  // Live SSE stream for active appointment
  useEffect(() => {
    if (!apt || !apt.id) {
      setLivePrediction(null);
      setIsLiveConnected(false);
      return;
    }

    let eventSource: EventSource | null = null;
    try {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";
      eventSource = new EventSource(`${apiUrl}/appointments/${apt.id}/waiting-time/stream`);

      eventSource.onopen = () => {
        setIsLiveConnected(true);
      };

      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data && (data.waiting_time !== undefined || data.estimated_wait_minutes !== undefined)) {
            setLivePrediction(data);
          }
        } catch {
          // ignore heartbeat
        }
      };

      eventSource.onerror = () => {
        setIsLiveConnected(false);
      };
    } catch {
      setIsLiveConnected(false);
    }

    return () => {
      if (eventSource) {
        eventSource.close();
      }
    };
  }, [apt?.id]);

  // Fetch real DB + dataset hospital queue overview when no active appointment is booked yet
  const loadLiveOverview = async () => {
    try {
      const data = await api.getLiveQueueOverview(city);
      setLiveHospitals(data.hospitals || []);
    } catch {
      // keep existing state quietly
    }
  };

  useEffect(() => {
    if (!apt) {
      void loadLiveOverview();
    }
  }, [apt?.id, city]);

  const fetchLatestPrediction = async () => {
    setIsRefreshing(true);
    try {
      if (apt?.id) {
        const data = await api.getAppointmentWaitingTime(apt.id, "HYBRID_ENSEMBLE");
        setLivePrediction(data);
      } else {
        await loadLiveOverview();
      }
      onRefresh?.();
    } catch {
      // keep current state
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleOpenExplainer = async () => {
    if (!apt) return;
    setShowExplainer(true);
    setLoadingExplainer(true);
    try {
      const res = await api.explainWaitingTime(apt.id);
      setExplainerData(res);
    } catch {
      setExplainerData({
        explanation:
          "Your waiting time is calculated from the number of patients ahead of you and the doctor's average consultation time.",
      });
    } finally {
      setLoadingExplainer(false);
    }
  };

  // Only the 3 patient-understandable metrics:
  // 1. Waiting Time | 2. Average Time | 3. Patients In Front
  const waitMinutes = Math.max(
    0,
    Math.round(
      Number(
        livePrediction?.waiting_time ??
          livePrediction?.estimated_wait_minutes ??
          apt?.waiting_time ??
          apt?.estimated_wait_minutes ??
          0
      )
    )
  );
  const avgConsultMinutes = Math.max(
    5,
    Math.round(
      Number(
        livePrediction?.avg_time ??
          livePrediction?.predicted_avg_duration_minutes ??
          apt?.avg_time ??
          18
      )
    )
  );
  const patientsAhead = Math.max(
    0,
    Math.round(
      Number(
        livePrediction?.patients_ahead ??
          apt?.patients_ahead ??
          Math.max(0, (apt?.queue_position ?? 1) - 1)
      )
    )
  );
  const token = apt?.token || `T-${(apt?.id || 1) + 100}`;
  const predictedStartIso =
    livePrediction?.predicted_consultation_start ?? apt?.predicted_consultation_start;

  // Live moving digital countdown synced with backend predicted waiting minutes
  useEffect(() => {
    setCountdownSeconds(waitMinutes * 60);
  }, [waitMinutes, apt?.id]);

  useEffect(() => {
    if (!apt || countdownSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setCountdownSeconds((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [apt?.id, countdownSeconds > 0]);

  const statusInfo = useMemo(() => {
    if (apt?.status === "IN_CONSULTATION") {
      return {
        label: "Your Turn Now",
        badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
        barClass: "bg-gradient-to-r from-emerald-500 to-teal-500",
      };
    }
    if (waitMinutes <= 15) {
      return {
        label: "Short Wait · On Time",
        badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
        barClass: "bg-gradient-to-r from-emerald-500 to-teal-500",
      };
    }
    if (waitMinutes <= 30) {
      return {
        label: "Moderate Queue",
        badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
        barClass: "bg-gradient-to-r from-amber-500 to-orange-500",
      };
    }
    return {
      label: "Busy Queue",
      badgeClass: "bg-rose-50 text-rose-700 border-rose-200",
      barClass: "bg-gradient-to-r from-rose-500 to-red-500",
    };
  }, [waitMinutes, apt?.status]);

  // Build moving digital ticker items
  const tickerItems = useMemo(() => {
    if (apt) {
      const turnStr = predictedStartIso
        ? new Date(predictedStartIso).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "Soon";
      return [
        `TOKEN ${token}`,
        `WAITING TIME: ${waitMinutes} MIN (${formatDigitalCountdown(countdownSeconds)} LIVE)`,
        `AVERAGE TIME: ${avgConsultMinutes} MIN / PATIENT`,
        `PATIENTS IN FRONT: ${patientsAhead === 0 ? "0 (YOU ARE NEXT)" : patientsAhead}`,
        `DOCTOR: ${apt.doctor_name || "Assigned Doctor"}`,
        `EXPECTED TURN: ${turnStr}`,
        `HOSPITAL: ${apt.hospital_name || "MedNexora Partner"}`,
      ];
    }
    if (liveHospitals.length > 0) {
      return liveHospitals.map(
        (h) =>
          `${h.hospital_name} (${h.department}) • WAIT: ${h.waiting_time}m • AVG TIME: ${h.avg_time}m • IN FRONT: ${h.patients_ahead}`
      );
    }
    return [
      "MEDNEXORA LIVE QUEUE BOARD",
      "SELECT A VERIFIED HOSPITAL TO VIEW LIVE WAITING TIME, AVERAGE TIME & PATIENTS IN FRONT",
    ];
  }, [apt, token, waitMinutes, countdownSeconds, avgConsultMinutes, patientsAhead, predictedStartIso, liveHospitals]);

  const queueDots = Math.min(5, patientsAhead);

  return (
    <section className="relative overflow-hidden rounded-3xl border border-sky-200/80 bg-white shadow-xl shadow-sky-950/5 transition-all">
      {/* Merged MedNexora Sky/Slate Header */}
      <div className="bg-gradient-to-r from-slate-900 via-sky-950 to-slate-900 px-6 py-4 text-white flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-500/20 text-teal-300 border border-teal-400/30">
            <Activity className="h-5 w-5 animate-pulse" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-black uppercase tracking-widest text-teal-300">
                WAITING TIMETRIX · LIVE QUEUE
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-400/15 px-2.5 py-0.5 text-[10px] font-bold text-teal-200 border border-teal-400/30">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    isLiveConnected ? "bg-teal-300 animate-ping" : "bg-emerald-400"
                  }`}
                />
                {isLiveConnected ? "Live Queue Display" : "Digital Display Active"}
              </span>
            </div>
            <h2 className="text-base font-extrabold text-white mt-0.5">
              {apt
                ? "Your Live Appointment Waiting Time & Queue Position"
                : "Live Hospital Waiting Time, Average Time & Queue Board"}
            </h2>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void fetchLatestPrediction()}
          title="Refresh Queue Display"
          className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 hover:bg-white/20 px-3 py-2 text-xs font-bold text-slate-100 transition-colors"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Digitalised Moving Display Strip */}
      <div className="bg-slate-950 border-y border-sky-900/60 px-4 py-2.5 overflow-hidden select-none">
        <div className="animate-queue-ticker items-center gap-6">
          {[...tickerItems, ...tickerItems].map((item, idx) => (
            <span
              key={idx}
              className="inline-flex items-center gap-2.5 font-mono text-xs font-bold tracking-wide text-teal-300 whitespace-nowrap"
            >
              <span className="h-2 w-2 rounded-full bg-sky-400 animate-pulse" />
              <span>{item}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Body */}
      {apt ? (
        <div className="p-6 space-y-5">
          {/* ONLY 3 Patient-Understandable Cards: Waiting Time | Average Time | Patients In Front */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* 1. WAITING TIME */}
            <div className="rounded-2xl border border-teal-200/80 bg-gradient-to-br from-teal-50/70 via-white to-white p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold text-teal-900">
                  <Hourglass className="h-4 w-4 text-teal-600" />
                  Waiting Time
                </span>
                <span
                  className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full border ${statusInfo.badgeClass}`}
                >
                  {statusInfo.label}
                </span>
              </div>

              <div className="mt-3 flex items-baseline justify-between gap-2">
                <div className="flex items-baseline gap-1.5">
                  <span className="font-mono tabular-nums text-4xl font-black text-slate-900 tracking-tight">
                    {waitMinutes}
                  </span>
                  <span className="text-sm font-bold text-slate-500">mins</span>
                </div>
                <span className="rounded-xl bg-slate-900 px-3 py-1.5 font-mono tabular-nums text-sm font-extrabold text-teal-300 shadow-inner">
                  {formatDigitalCountdown(countdownSeconds)}
                </span>
              </div>

              <p className="mt-2 text-xs text-slate-600">
                {waitMinutes === 0
                  ? "No waiting needed — doctor is ready for you."
                  : "Estimated time until the doctor calls you."}
              </p>

              {predictedStartIso && (
                <p suppressHydrationWarning className="mt-1 text-[11px] font-semibold text-teal-800">
                  Expected turn around{" "}
                  <span className="font-extrabold">
                    {new Date(predictedStartIso).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </p>
              )}

              <div className="mt-3 w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                <div
                  className={`h-full ${statusInfo.barClass} transition-all duration-700`}
                  style={{ width: `${Math.min(100, Math.max(10, (waitMinutes / 60) * 100))}%` }}
                />
              </div>
            </div>

            {/* 2. AVERAGE TIME */}
            <div className="rounded-2xl border border-sky-200/80 bg-gradient-to-br from-sky-50/70 via-white to-white p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold text-sky-900">
                  <Clock className="h-4 w-4 text-sky-600" />
                  Average Time
                </span>
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-sky-100 text-sky-800 border border-sky-200">
                  Per Patient
                </span>
              </div>

              <div className="mt-3 flex items-baseline gap-1.5">
                <span className="font-mono tabular-nums text-4xl font-black text-slate-900 tracking-tight">
                  {avgConsultMinutes}
                </span>
                <span className="text-sm font-bold text-slate-500">mins</span>
              </div>

              <p className="mt-2 text-xs text-slate-600">
                Average consultation time the doctor spends with each patient in {apt.department}.
              </p>

              <div className="mt-4 w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-sky-500 to-cyan-500 transition-all duration-700"
                  style={{ width: `${Math.min(100, Math.max(20, (avgConsultMinutes / 40) * 100))}%` }}
                />
              </div>
            </div>

            {/* 3. PATIENTS IN FRONT OF USER */}
            <div className="rounded-2xl border border-slate-200 bg-gradient-to-br from-slate-50 via-white to-sky-50/40 p-5 shadow-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold text-slate-900">
                  <Users className="h-4 w-4 text-sky-700" />
                  Patients In Front of You
                </span>
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-slate-900 text-teal-300 font-mono">
                  {token}
                </span>
              </div>

              <div className="mt-3 flex items-baseline gap-2">
                <span className="font-mono tabular-nums text-4xl font-black text-slate-900 tracking-tight">
                  {patientsAhead}
                </span>
                <span className="text-sm font-bold text-slate-500">
                  {patientsAhead === 1 ? "patient ahead" : "patients ahead"}
                </span>
              </div>

              <p className="mt-2 text-xs font-semibold text-slate-700">
                {patientsAhead === 0
                  ? "You are next in line!"
                  : `${patientsAhead} ${patientsAhead === 1 ? "person" : "people"} will see the doctor before your turn.`}
              </p>

              {/* Moving visual queue strip */}
              <div className="mt-3 flex items-center gap-1.5 rounded-xl bg-slate-100/90 px-3 py-2 border border-slate-200/80">
                <span className="text-[10px] font-bold text-sky-700 uppercase">Doctor</span>
                <ArrowRight className="h-3 w-3 text-slate-400" />
                {Array.from({ length: queueDots }).map((_, i) => (
                  <span
                    key={i}
                    className="h-2.5 w-2.5 rounded-full bg-amber-400 border border-amber-500 animate-pulse"
                    title="Patient ahead"
                  />
                ))}
                {patientsAhead > 5 && (
                  <span className="text-[10px] font-bold text-slate-500">+{patientsAhead - 5}</span>
                )}
                <span className="ml-auto inline-flex items-center gap-1 rounded-md bg-teal-600 px-2 py-0.5 text-[10px] font-extrabold text-white">
                  YOU
                </span>
              </div>
            </div>
          </div>

          {/* Appointment & Hospital Summary Strip */}
          <div className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-slate-100 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex items-center gap-2">
                <Ticket className="h-4 w-4 text-teal-600" />
                <span className="font-bold text-slate-800">Token {token}</span>
              </div>
              <div className="flex items-center gap-2">
                <Stethoscope className="h-4 w-4 text-sky-600" />
                <span className="font-bold text-slate-900">
                  {apt.doctor_name || "Assigned Doctor"}
                </span>
                <span className="text-slate-500">({apt.department})</span>
              </div>
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-teal-600" />
                <span className="font-semibold text-slate-700">
                  {apt.hospital_name || "MedNexora Hospital"}
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={handleOpenExplainer}
              className="inline-flex items-center gap-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-teal-900 px-3.5 py-2 text-xs font-bold border border-teal-200 transition"
            >
              <Sparkles className="h-3.5 w-3.5 text-teal-600" />
              <span>Why this waiting time?</span>
            </button>
          </div>
        </div>
      ) : (
        /* No active appointment yet -> Live Hospital Queue Board with ONLY Waiting Time, Avg Time, Patients In Front */
        <div className="p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <p className="text-xs font-bold text-slate-800">
                Live queue status across nearby verified hospitals
              </p>
              <p className="text-[11px] text-slate-500">
                Shows current waiting time, average doctor consultation time, and patients in front before you book.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                if (onBookClick) {
                  onBookClick();
                } else {
                  const bookingEl = document.getElementById("hospital-booking-section");
                  if (bookingEl) bookingEl.scrollIntoView({ behavior: "smooth", block: "start" });
                }
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-extrabold text-xs px-4 py-2.5 shadow-md shadow-teal-600/20 transition shrink-0"
            >
              <span>Book Appointment</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {liveHospitals.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {liveHospitals.slice(0, 4).map((hosp) => (
                <div
                  key={hosp.hospital_id}
                  onClick={() => {
                    if (onBookClick) onBookClick();
                    else {
                      const bookingEl = document.getElementById("hospital-booking-section");
                      if (bookingEl) bookingEl.scrollIntoView({ behavior: "smooth", block: "start" });
                    }
                  }}
                  className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5 hover:bg-white hover:border-teal-300 hover:shadow-md transition-all cursor-pointer"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-xs font-extrabold text-slate-900 truncate">
                        {hosp.hospital_name}
                      </p>
                      <p className="text-[10px] text-slate-500 truncate">
                        {hosp.department} · {hosp.city}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                      {hosp.status_label}
                    </span>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-1.5 text-center">
                    <div className="rounded-xl bg-white border border-slate-200/80 py-1.5 px-1">
                      <div className="font-mono tabular-nums text-sm font-black text-teal-700">
                        {hosp.waiting_time}m
                      </div>
                      <div className="text-[9px] font-bold text-slate-500">Wait Time</div>
                    </div>
                    <div className="rounded-xl bg-white border border-slate-200/80 py-1.5 px-1">
                      <div className="font-mono tabular-nums text-sm font-black text-sky-700">
                        {hosp.avg_time}m
                      </div>
                      <div className="text-[9px] font-bold text-slate-500">Avg Time</div>
                    </div>
                    <div className="rounded-xl bg-white border border-slate-200/80 py-1.5 px-1">
                      <div className="font-mono tabular-nums text-sm font-black text-slate-900">
                        {hosp.patients_ahead}
                      </div>
                      <div className="text-[9px] font-bold text-slate-500">In Front</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
              Select a verified hospital and click <strong>BOOK</strong> to see your exact live Waiting Time, Average Time, and Patients In Front of You.
            </div>
          )}
        </div>
      )}

      {/* Simple Patient-Friendly Explanation Modal */}
      {showExplainer && apt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4">
          <div className="relative w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl border border-slate-100">
            <button
              type="button"
              onClick={() => setShowExplainer(false)}
              className="absolute top-4 right-4 h-8 w-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-500 flex items-center justify-center"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>

            <h3 className="text-base font-extrabold text-slate-900">
              Why is my waiting time {waitMinutes} minutes?
            </h3>

            {loadingExplainer ? (
              <div className="py-8 text-center">
                <RefreshCw className="h-6 w-6 animate-spin text-teal-600 mx-auto" />
                <p className="mt-2 text-xs text-slate-600">Checking your live queue...</p>
              </div>
            ) : (
              <div className="mt-4 space-y-3 text-xs text-slate-700">
                <div className="rounded-2xl bg-teal-50/70 p-3.5 border border-teal-100">
                  <p className="font-semibold text-teal-950 leading-relaxed">
                    {explainerData?.explanation ||
                      `There ${patientsAhead === 1 ? "is" : "are"} currently ${patientsAhead} patient(s) in front of you, and the doctor takes an average of ${avgConsultMinutes} minutes per patient.`}
                  </p>
                </div>

                <ul className="space-y-1.5">
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                    <span>
                      <strong>Patients in front of you:</strong> {patientsAhead}
                    </span>
                  </li>
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                    <span>
                      <strong>Average time per patient:</strong> ~{avgConsultMinutes} minutes
                    </span>
                  </li>
                  <li className="flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                    <span>
                      <strong>Estimated waiting time:</strong> ~{waitMinutes} minutes
                    </span>
                  </li>
                </ul>

                <button
                  type="button"
                  onClick={() => setShowExplainer(false)}
                  className="w-full rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs py-2.5 transition"
                >
                  Got It
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
