"use client";

import { useEffect, useState } from "react";
import { Appointment, PatientProfile } from "@/types";
import { api } from "@/services/api";
import { getStoredUser } from "@/lib/auth";
import {
  CalendarDays,
  Clock3,
  Ticket,
  Sparkles,
  AlertCircle,
  RefreshCw,
  TrendingUp,
  Users,
  ChevronRight,
  X,
  FileText,
  Activity,
  CheckCircle2,
  Hourglass,
  Stethoscope,
  Building2,
  Clock,
  Star,
  Smile,
  Meh,
  Frown,
  MessageSquare,
  Send,
  Loader2,
} from "lucide-react";
import PrescriptionModal from "@/components/PrescriptionModal";

export type AppointmentTab = "UPCOMING" | "IN_PROGRESS" | "COMPLETED" | "ALL";

interface MyAppointmentsProps {
  compact?: boolean;
  horizontal?: boolean;
  patient?: PatientProfile | null;
  refreshTrigger?: number;
  onFeedbackSubmitted?: () => void;
}

export default function MyAppointments({
  compact = false,
  horizontal = false,
  patient = null,
  refreshTrigger = 0,
  onFeedbackSubmitted,
}: MyAppointmentsProps) {
  const [allItems, setAllItems] = useState<Appointment[]>([]);
  const [activeTab, setActiveTab] = useState<AppointmentTab>("UPCOMING");
  const [loading, setLoading] = useState<boolean>(true);
  const [message, setMessage] = useState("");
  const [explainingApt, setExplainingApt] = useState<Appointment | null>(null);
  const [explanationData, setExplanationData] = useState<any | null>(null);
  const [explainingLoading, setExplainingLoading] = useState(false);
  const [userQuery, setUserQuery] = useState("");
  const [selectedPrescriptionApt, setSelectedPrescriptionApt] = useState<Appointment | null>(null);
  const [feedbackApt, setFeedbackApt] = useState<Appointment | null>(null);
  const [fbRating, setFbRating] = useState<number>(5);
  const [fbWaitRating, setFbWaitRating] = useState<number>(5);
  const [fbCategory, setFbCategory] = useState<string>("DOCTOR_CARE");
  const [fbComment, setFbComment] = useState<string>("");
  const [fbSubmitting, setFbSubmitting] = useState<boolean>(false);
  const [fbError, setFbError] = useState<string | null>(null);

  const openFeedbackModal = (apt: Appointment) => {
    setFeedbackApt(apt);
    setFbRating(5);
    setFbWaitRating(5);
    setFbCategory("DOCTOR_CARE");
    setFbComment("");
    setFbError(null);
  };

  const handleSubmitConsultationFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!feedbackApt) return;
    if (fbComment.trim().length < 2) {
      setFbError("Please enter a brief note about your consultation experience.");
      return;
    }
    setFbSubmitting(true);
    setFbError(null);
    try {
      const res = await api.submitPatientFeedback({
        appointment_id: feedbackApt.id,
        hospital_id: feedbackApt.hospital_id,
        doctor_id: feedbackApt.doctor_id,
        rating: fbRating,
        wait_time_rating: fbWaitRating,
        category: fbCategory,
        comment: fbComment.trim(),
      });
      setMessage(
        `${res.message} Doctor rating updated to ${Number(res.doctor_rating ?? fbRating).toFixed(1)} ★ (${res.doctor_review_count ?? 1} review${(res.doctor_review_count ?? 1) === 1 ? "" : "s"}).`
      );
      setFeedbackApt(null);
      await load();
      if (onFeedbackSubmitted) onFeedbackSubmitted();
    } catch (err: any) {
      setFbError(err.message || "Could not submit consultation feedback.");
    } finally {
      setFbSubmitting(false);
    }
  };

  const load = async () => {
    try {
      // Fetch full set to categorize accurately
      const res = await api.getMyAppointments();
      setAllItems(res || []);
    } catch {
      setMessage("Unable to synchronize appointment queue.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 15000);
    return () => clearInterval(interval);
  }, [refreshTrigger]);

  // Connect SSE for active first appointment
  useEffect(() => {
    const activeUpcoming = allItems.find(
      (i) => i.status === "CONFIRMED" || i.status === "WAITING" || i.status === "IN_CONSULTATION"
    );
    if (!activeUpcoming) return;

    let eventSource: EventSource | null = null;
    try {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";
      eventSource = new EventSource(`${apiUrl}/appointments/${activeUpcoming.id}/waiting-time/stream`);
      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data && data.estimated_wait_minutes !== undefined) {
            setAllItems((prev) =>
              prev.map((item) =>
                item.id === activeUpcoming.id
                  ? {
                      ...item,
                      estimated_wait_minutes: data.estimated_wait_minutes,
                      waiting_time: data.waiting_time ?? data.estimated_wait_minutes,
                      avg_time: data.avg_time ?? item.avg_time,
                      patients_ahead: data.patients_ahead ?? item.patients_ahead,
                      predicted_consultation_start: data.predicted_consultation_start,
                      confidence_interval_low: data.confidence_interval_low,
                      confidence_interval_high: data.confidence_interval_high,
                      model_type: data.model_type,
                      top_factors: data.top_factors,
                    }
                  : item
              )
            );
          }
        } catch {
          // ignore heartbeat parse
        }
      };
    } catch {
      // SSE fallback handled by polling
    }

    return () => {
      if (eventSource) eventSource.close();
    };
  }, [allItems.length]);

  const cancel = async (id: number) => {
    if (!window.confirm("Are you sure you want to cancel this appointment and release the slot?")) return;
    try {
      await api.cancelAppointment(id);
      setMessage("Appointment cancelled and its slot released.");
      load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to cancel appointment.");
    }
  };

  const handleOpenExplainer = async (apt: Appointment) => {
    setExplainingApt(apt);
    setExplainingLoading(true);
    setUserQuery("");
    try {
      const res = await api.explainWaitingTime(apt.id);
      setExplanationData(res);
    } catch {
      setExplanationData({
        grounded_explanation: `Your appointment is currently estimated at ~${apt.estimated_wait_minutes} minutes based on scheduled patient consultations ahead.`,
        key_factors: apt.top_factors || ["Queue active"],
        next_steps: ["Remain in waiting lounge", "Prepare identity and medical records"],
        disclaimer: "Estimated — not guaranteed",
      });
    } finally {
      setExplainingLoading(false);
    }
  };

  const handleCustomQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!explainingApt || !userQuery.trim()) return;
    setExplainingLoading(true);
    try {
      const res = await api.explainWaitingTime(explainingApt.id, userQuery);
      setExplanationData(res);
    } catch {
      // Keep previous explanation
    } finally {
      setExplainingLoading(false);
    }
  };

  // Categorize
  const upcomingList = allItems.filter(
    (i) => i.status === "CONFIRMED" || i.status === "WAITING"
  );
  const inProgressList = allItems.filter(
    (i) => i.status === "IN_CONSULTATION"
  );
  const completedList = allItems.filter(
    (i) => i.status === "COMPLETED"
  );

  const getFilteredItems = (): Appointment[] => {
    switch (activeTab) {
      case "UPCOMING":
        return upcomingList;
      case "IN_PROGRESS":
        return inProgressList;
      case "COMPLETED":
        return completedList;
      case "ALL":
      default:
        return allItems;
    }
  };

  const currentDisplayList = compact && !horizontal ? getFilteredItems().slice(0, 3) : getFilteredItems();

  return (
    <section
      id="my-appointments"
      className={`scroll-mt-24 rounded-3xl border border-sky-200/80 bg-white p-5 sm:p-7 shadow-[0_18px_48px_-32px_rgba(2,132,199,.6)] ${
        compact && !horizontal ? "lg:h-full" : ""
      }`}
    >
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-1.5 rounded-lg bg-sky-100 text-sky-700">
              <Ticket className="w-4 h-4" />
            </span>
            <p className="text-xs font-black uppercase tracking-wider text-sky-700">
              PATIENT CARE & QUEUE DASHBOARD
            </p>
          </div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900 mt-1">
            {compact ? "Your Next Care" : "Your Appointment Schedules"}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Real-time live queue telemetry, dynamic waiting estimates, and verified digital prescriptions.
          </p>
        </div>

        {/* Tab Filters */}
        {!compact && (
          <div className="flex flex-wrap gap-1.5 rounded-2xl bg-slate-100/90 p-1.5 border border-slate-200/80">
            <button
              onClick={() => setActiveTab("UPCOMING")}
              className={`rounded-xl px-3 py-1.5 text-xs font-extrabold transition-all flex items-center gap-1.5 ${
                activeTab === "UPCOMING"
                  ? "bg-white text-sky-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Hourglass className="w-3.5 h-3.5" />
              <span>Present & Upcoming</span>
              <span className="ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-black bg-sky-100 text-sky-800">
                {upcomingList.length}
              </span>
            </button>

            <button
              onClick={() => setActiveTab("IN_PROGRESS")}
              className={`rounded-xl px-3 py-1.5 text-xs font-extrabold transition-all flex items-center gap-1.5 ${
                activeTab === "IN_PROGRESS"
                  ? "bg-white text-amber-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Activity className="w-3.5 h-3.5 text-amber-500" />
              <span>In Progress</span>
              <span className="ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-black bg-amber-100 text-amber-800">
                {inProgressList.length}
              </span>
            </button>

            <button
              onClick={() => setActiveTab("COMPLETED")}
              className={`rounded-xl px-3 py-1.5 text-xs font-extrabold transition-all flex items-center gap-1.5 ${
                activeTab === "COMPLETED"
                  ? "bg-white text-emerald-700 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>Completed</span>
              <span className="ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-black bg-emerald-100 text-emerald-800">
                {completedList.length}
              </span>
            </button>

            <button
              onClick={() => setActiveTab("ALL")}
              className={`rounded-xl px-3 py-1.5 text-xs font-extrabold transition-all ${
                activeTab === "ALL"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              <span>All ({allItems.length})</span>
            </button>
          </div>
        )}
      </div>

      {message && (
        <div className="mt-3 text-xs text-sky-800 bg-sky-50 p-3 rounded-xl border border-sky-200 flex items-center justify-between">
          <span>{message}</span>
          <button onClick={() => setMessage("")} className="text-sky-600 hover:text-sky-900">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Appointment Cards */}
      <div className={`mt-5 ${horizontal ? "flex gap-4 overflow-x-auto pb-4 scrollbar-thin scrollbar-thumb-sky-300 snap-x" : "space-y-4"}`}>
        {loading ? (
          <div className="py-12 text-center text-xs text-slate-500 flex items-center justify-center gap-2 w-full">
            <RefreshCw className="w-4 h-4 animate-spin text-sky-600" />
            <span>Synchronizing appointments and queue status...</span>
          </div>
        ) : currentDisplayList.length > 0 ? (
          currentDisplayList.map((item) => {
            const isWaitingOrConfirmed = item.status === "CONFIRMED" || item.status === "WAITING";
            const isInConsultation = item.status === "IN_CONSULTATION";
            const isCompleted = item.status === "COMPLETED";
            const patientsAhead = item.patients_ahead ?? Math.max(0, (item.queue_position || 1) - 1);
            const waitMin = Math.round(item.waiting_time ?? item.estimated_wait_minutes ?? 0);
            const avgMin = Math.round(item.avg_time ?? 18);

            return (
              <article
                key={item.id}
                className={`rounded-2xl border border-slate-200/90 bg-white p-5 shadow-sm hover:border-sky-300 hover:shadow-md transition-all ${
                  horizontal ? "min-w-[320px] sm:min-w-[380px] max-w-[420px] shrink-0 snap-start flex flex-col justify-between" : ""
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <b className="text-sm sm:text-base font-extrabold text-slate-900">
                        {item.hospital_name || "Healthcare Centre"}
                      </b>
                      {item.model_type && (
                        <span className="text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 rounded-full flex items-center gap-1">
                          <TrendingUp className="w-2.5 h-2.5" /> AI Live Synced
                        </span>
                      )}
                      {isInConsultation && (
                        <span className="text-[10px] font-bold bg-amber-500 text-white px-2 py-0.5 rounded-full flex items-center gap-1 animate-pulse">
                          <Activity className="w-2.5 h-2.5" /> With Doctor Now
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-600 font-medium flex items-center gap-1.5 flex-wrap">
                      <span>{item.doctor_name}</span>
                      <span
                        className={`inline-flex items-center gap-0.5 px-1.5 py-0.2 rounded-md text-[10px] font-black border ${
                          (item.doctor_review_count ?? 0) > 0
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : "bg-slate-100 text-slate-500 border-slate-200"
                        }`}
                      >
                        <Star className={`w-2.5 h-2.5 ${(item.doctor_review_count ?? 0) > 0 ? "fill-amber-400 text-amber-500" : "text-slate-400"}`} />
                        {Number(item.doctor_rating ?? 0).toFixed(1)} ({item.doctor_review_count ?? 0})
                      </span>
                      <span>· <span className="text-teal-700 font-semibold">{item.department}</span></span>
                      {item.appointment_type && (
                        <span className="text-slate-400">({item.appointment_type})</span>
                      )}
                    </p>
                    {item.symptoms && (
                      <p className="text-[11px] text-slate-500 mt-1 italic">
                        Symptoms noted: &ldquo;{item.symptoms}&rdquo;
                      </p>
                    )}
                  </div>

                  {/* Status Badge & Digital Token Tile */}
                  <div className="flex items-center gap-2 shrink-0">
                    <div className="rounded-xl bg-slate-900 text-white px-3 py-1.5 text-center shadow-xs">
                      <span className="block text-[8px] font-black uppercase tracking-wider text-teal-300">TOKEN</span>
                      <span className="text-sm font-black">#{item.token || "1"}</span>
                    </div>
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-black tracking-wide ${
                        item.status === "CONFIRMED"
                          ? "bg-sky-100 text-sky-800 border border-sky-200"
                          : item.status === "WAITING"
                          ? "bg-amber-100 text-amber-800 border border-amber-200"
                          : item.status === "IN_CONSULTATION"
                          ? "bg-purple-100 text-purple-800 border border-purple-200"
                          : item.status === "COMPLETED"
                          ? "bg-emerald-100 text-emerald-800 border border-emerald-200"
                          : "bg-slate-100 text-slate-700 border border-slate-200"
                      }`}
                    >
                      {item.status === "IN_CONSULTATION" ? "IN PROGRESS" : item.status}
                    </span>
                  </div>
                </div>

                {/* Digital Appointment Card (Pass Summary: User Name + Login, Hospital, Exact Time & Slot, Payment) */}
                <div className="mt-3 rounded-2xl bg-gradient-to-br from-slate-900 via-slate-800 to-teal-950 text-white p-3.5 border border-teal-500/30 shadow-sm">
                  <div className="flex items-center justify-between gap-2 border-b border-white/10 pb-2 mb-2.5 text-[10px]">
                    <span className="font-black uppercase tracking-widest text-teal-300">
                      MEDNEXORA DIGITAL APPOINTMENT CARD · {item.appointment_code}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-white/10 font-bold text-teal-100">
                      Token #{item.token || "1"}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-[11px]">
                    <div>
                      <span className="text-[9px] uppercase text-slate-400 font-bold block">Patient (Login Account)</span>
                      <b className="text-white block truncate">{item.patient_name || patient?.full_name || "Registered Patient"}</b>
                      <span className="text-[10px] text-teal-300">@{item.patient_username || getStoredUser()?.username || "patient"}</span>
                    </div>
                    <div>
                      <span className="text-[9px] uppercase text-slate-400 font-bold block">Hospital Details</span>
                      <b className="text-white block truncate">{item.hospital_name || "Hospital"}</b>
                      <span className="text-[10px] text-slate-300 truncate block">
                        {item.hospital_city || item.hospital_address || item.hospital_type || "Verified Facility"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[9px] uppercase text-slate-400 font-bold block">Time &amp; Exact Slot</span>
                      <b className="text-teal-200 block">
                        {item.slot_start_time
                          ? `${item.slot_start_time}${item.slot_end_time ? ` – ${item.slot_end_time}` : ""}`
                          : new Date(item.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </b>
                      <span suppressHydrationWarning className="text-[10px] text-slate-300">
                        {new Date(item.scheduled_at).toLocaleDateString("en-US", { weekday: "short", day: "numeric", month: "short" })}
                        {item.slot_duration_minutes ? ` · ${item.slot_duration_minutes}m` : ""}
                      </span>
                    </div>
                    <div>
                      <span className="text-[9px] uppercase text-slate-400 font-bold block">Payment</span>
                      <b className="text-emerald-300 block">
                        {item.consultation_fee != null ? `₹${Number(item.consultation_fee).toFixed(0)} · ` : ""}
                        {item.payment_status === "SUCCESSFUL" ? "PAID" : "PAY AT DESK"}
                      </b>
                      <span className="text-[10px] text-slate-300">
                        {item.payment_mode === "ONLINE" ? `Online (${item.payment_method || "UPI"})` : "Offline (Receptionist)"}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Telemetry metadata row */}
                <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-600 border-t border-slate-100 pt-2.5">
                  <span suppressHydrationWarning className="flex items-center gap-1.5">
                    <CalendarDays className="w-3.5 h-3.5 text-sky-600" />
                    {new Date(item.scheduled_at).toLocaleDateString("en-US", {
                      weekday: "short",
                      day: "numeric",
                      month: "short",
                    })}
                  </span>
                  <span suppressHydrationWarning className="flex items-center gap-1.5">
                    <Clock3 className="w-3.5 h-3.5 text-sky-600" />
                    {new Date(item.scheduled_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                  <span className="flex items-center gap-1.5 font-bold text-slate-800">
                    <Ticket className="w-3.5 h-3.5 text-emerald-600" />
                    Token: <span className="text-emerald-700 font-extrabold">{item.token || "Assigned"}</span>
                  </span>
                  {(item.queue_position ?? 0) > 0 && isWaitingOrConfirmed && (
                    <span className="flex items-center gap-1.5 font-semibold text-slate-700">
                      <Users className="w-3.5 h-3.5 text-sky-600" />
                      Queue #{item.queue_position}
                    </span>
                  )}
                </div>

                {/* Dynamic Waiting-Time Panel for Active Patients */}
                {isWaitingOrConfirmed && (
                  <div className="mt-3.5 rounded-2xl bg-gradient-to-r from-sky-50/80 via-blue-50/50 to-indigo-50/60 p-4 border border-sky-100">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Users className="w-4 h-4 text-sky-700" />
                        <span className="text-xs font-bold text-slate-800">
                          {patientsAhead === 0
                            ? "0 patients in front — You are next"
                            : `${patientsAhead} patient${patientsAhead > 1 ? "s" : ""} in front of you`}
                        </span>
                      </div>
                      <div className="flex items-center gap-4 text-right">
                        <div>
                          <span className="text-[11px] text-slate-500 font-medium">Waiting Time: </span>
                          <span className="text-sm font-extrabold text-sky-900">~{waitMin} mins</span>
                        </div>
                        <div>
                          <span className="text-[11px] text-slate-500 font-medium">Avg Time: </span>
                          <span className="text-sm font-extrabold text-teal-800">~{avgMin} mins</span>
                        </div>
                      </div>
                    </div>

                    {item.predicted_consultation_start && (
                      <p suppressHydrationWarning className="mt-1.5 text-[11px] text-slate-600">
                        Projected Consultation Start:{" "}
                        <b suppressHydrationWarning className="text-slate-800">
                          {new Date(item.predicted_consultation_start).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </b>
                      </p>
                    )}

                    {item.top_factors && item.top_factors.length > 0 && (
                      <div className="mt-2 text-[11px] text-slate-600 border-t border-sky-100 pt-1.5 flex flex-wrap gap-1.5 items-center">
                        <span className="font-semibold text-slate-700">Live Queue Factors:</span>
                        {item.top_factors.map((f, idx) => (
                          <span
                            key={idx}
                            className="bg-white/80 border border-sky-200/60 px-2 py-0.5 rounded text-[10px] text-slate-700 font-medium"
                          >
                            {f}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="mt-2.5 flex items-center justify-between pt-1">
                      <p className="text-[10px] text-amber-700 font-medium italic">
                        * {item.wait_disclaimer || "Estimated — not guaranteed"}
                      </p>
                      <button
                        onClick={() => handleOpenExplainer(item)}
                        className="inline-flex items-center gap-1 text-[11px] font-bold text-sky-700 hover:text-sky-900 hover:underline"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-sky-600" />
                        <span>Ask AI Explainer</span>
                      </button>
                    </div>
                  </div>
                )}

                {/* Post-Consultation Feedback & Sentiment Analysis Card (Strictly after COMPLETED consultation) */}
                {isCompleted && item.feedback_submitted && item.feedback && (
                  <div className="mt-3.5 rounded-2xl border border-emerald-200 bg-gradient-to-r from-emerald-50/70 via-teal-50/50 to-white p-3.5 space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="flex items-center gap-1.5">
                        <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                        <span className="text-[10px] font-black uppercase tracking-wider text-teal-800">
                          Consultation Feedback &amp; Neural Care Resonance
                        </span>
                      </div>
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-extrabold border ${
                          item.feedback.sentiment === "POSITIVE"
                            ? "bg-emerald-100 text-emerald-800 border-emerald-200"
                            : item.feedback.sentiment === "NEEDS_ATTENTION"
                            ? "bg-rose-100 text-rose-800 border-rose-200"
                            : "bg-amber-100 text-amber-800 border-amber-200"
                        }`}
                      >
                        {item.feedback.sentiment === "POSITIVE" ? (
                          <Smile className="w-3 h-3 text-emerald-600" />
                        ) : item.feedback.sentiment === "NEEDS_ATTENTION" ? (
                          <Frown className="w-3 h-3 text-rose-600" />
                        ) : (
                          <Meh className="w-3 h-3 text-amber-600" />
                        )}
                        {item.feedback.sentiment === "NEEDS_ATTENTION" ? "Constructive" : item.feedback.sentiment} · {Math.round(item.feedback.sentiment_score)}%
                      </span>
                    </div>
                    <div className="flex items-center gap-3 flex-wrap text-xs">
                      <span className="inline-flex items-center gap-1 font-bold text-slate-800">
                        {[1, 2, 3, 4, 5].map((s) => (
                          <Star
                            key={s}
                            className={`w-3 h-3 ${s <= item.feedback!.rating ? "fill-amber-400 text-amber-400" : "text-slate-200"}`}
                          />
                        ))}
                        <span className="ml-1">{item.feedback.rating}/5</span>
                      </span>
                      <span className="text-[11px] font-semibold text-slate-600">
                        Wait accuracy: {item.feedback.wait_time_rating}/5
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-700 leading-relaxed">
                      {item.feedback.sentiment_summary}
                    </p>
                  </div>
                )}

                {/* Bottom Action Strip */}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    {/* View Prescription Button (Available on completed or any appointment with Rx) */}
                    {(isCompleted || item.prescription) && (
                      <button
                        onClick={() => setSelectedPrescriptionApt(item)}
                        className="rounded-xl border border-teal-300 bg-teal-50 hover:bg-teal-100 px-3.5 py-1.5 text-xs font-bold text-teal-800 transition-all flex items-center gap-1.5 shadow-xs"
                      >
                        <FileText className="w-3.5 h-3.5 text-teal-600" />
                        <span>View Prescription (Rx)</span>
                      </button>
                    )}

                    {isCompleted && !item.feedback_submitted && (
                      <button
                        type="button"
                        onClick={() => openFeedbackModal(item)}
                        className="rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-600 hover:to-orange-600 px-3.5 py-1.5 text-xs font-extrabold text-white transition-all flex items-center gap-1.5 shadow-sm"
                      >
                        <MessageSquare className="w-3.5 h-3.5" />
                        <span>Give Consultation Feedback</span>
                      </button>
                    )}

                    {isCompleted && item.feedback_submitted && (
                      <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                        Feedback &amp; Care Resonance Recorded
                      </span>
                    )}
                  </div>

                  {item.status === "CONFIRMED" && (
                    <div className="flex items-center gap-2">
                      {!item.patient_checked_in_online ? (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await api.checkInAppointmentOnline(item.id);
                              setMessage(`Online digital check-in recorded for ${item.appointment_code}. Reception desk will verify physical arrival.`);
                              await load();
                            } catch (err: any) {
                              setMessage(err.message || "Check-in failed.");
                            }
                          }}
                          className="rounded-lg border border-teal-200 bg-teal-50 hover:bg-teal-100 px-3 py-1.5 text-xs font-bold text-teal-800 transition-all"
                        >
                          Digital Check-In
                        </button>
                      ) : (
                        <span className="rounded-lg bg-teal-50 border border-teal-200 px-2.5 py-1 text-[10px] font-bold text-teal-800">
                          {item.physical_arrival_verified ? "Verified at Desk" : "Online Checked-In (Verify at Desk)"}
                        </span>
                      )}
                      <button
                        onClick={() => cancel(item.id)}
                        className="rounded-lg border border-rose-200 bg-rose-50/60 hover:bg-rose-100 px-3 py-1.5 text-xs font-bold text-rose-700 transition-all"
                      >
                        Cancel Appointment
                      </button>
                    </div>
                  )}
                </div>
              </article>
            );
          })
        ) : (
          <div className="rounded-2xl bg-slate-50 p-8 text-center border border-slate-200/80">
            <Ticket className="w-8 h-8 text-slate-300 mx-auto mb-2" />
            <p className="text-xs font-bold text-slate-700">
              No appointments found in &ldquo;{activeTab.replace("_", " ")}&rdquo;
            </p>
            <p className="text-[11px] text-slate-500 mt-1">
              Select a hospital and clinician from the Booking section below to schedule a visit.
            </p>
          </div>
        )}
      </div>

      {compact && allItems.length > 3 && (
        <p className="mt-4 text-center text-xs font-semibold text-slate-500">
          Showing 3 active appointments · View all in care schedule
        </p>
      )}

      {/* Digital Prescription Modal */}
      {selectedPrescriptionApt && (
        <PrescriptionModal
          appointment={selectedPrescriptionApt}
          patient={patient}
          onClose={() => setSelectedPrescriptionApt(null)}
        />
      )}

      {/* Post-Consultation Feedback Modal */}
      {feedbackApt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="relative w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl border border-teal-100 max-h-[92vh] overflow-y-auto">
            <button
              type="button"
              onClick={() => setFeedbackApt(null)}
              className="absolute right-4 top-4 rounded-full p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 border-b border-slate-100 pb-4">
              <div className="p-2.5 rounded-2xl bg-teal-50 text-teal-700 border border-teal-200">
                <MessageSquare className="w-5 h-5" />
              </div>
              <div>
                <p className="text-[10px] font-black uppercase tracking-wider text-teal-700">
                  Post-Consultation Verified Feedback
                </p>
                <h3 className="text-base font-black text-slate-900">
                  Rate {feedbackApt.doctor_name}
                </h3>
                <p className="text-xs text-slate-500">
                  {feedbackApt.hospital_name} · {feedbackApt.department} · #{feedbackApt.appointment_code}
                </p>
              </div>
            </div>

            <form onSubmit={handleSubmitConsultationFeedback} className="mt-4 space-y-4">
              {fbError && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{fbError}</span>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5">
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                    Doctor Consultation Rating
                  </label>
                  <div className="flex items-center gap-1">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        onClick={() => setFbRating(star)}
                        className="p-1 hover:scale-110 transition-transform"
                      >
                        <Star
                          className={`w-6 h-6 ${star <= fbRating ? "fill-amber-400 text-amber-400" : "text-slate-300"}`}
                        />
                      </button>
                    ))}
                    <span className="ml-1.5 text-sm font-black text-slate-800">{fbRating}/5</span>
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5">
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                    Wait-Time Prediction Accuracy
                  </label>
                  <div className="flex items-center gap-1">
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        onClick={() => setFbWaitRating(star)}
                        className="p-1 hover:scale-110 transition-transform"
                      >
                        <Star
                          className={`w-6 h-6 ${star <= fbWaitRating ? "fill-teal-500 text-teal-500" : "text-slate-300"}`}
                        />
                      </button>
                    ))}
                    <span className="ml-1.5 text-sm font-black text-teal-700">{fbWaitRating}/5</span>
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                  Focus Area
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {[
                    { id: "DOCTOR_CARE", label: "Doctor Care" },
                    { id: "WAIT_TIME", label: "Wait Time" },
                    { id: "FACILITIES", label: "Facilities" },
                    { id: "GENERAL", label: "Overall" },
                  ].map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setFbCategory(c.id)}
                      className={`py-1.5 px-2 rounded-xl text-xs font-bold border transition-all ${
                        fbCategory === c.id
                          ? "bg-teal-600 text-white border-teal-600"
                          : "bg-white text-slate-700 border-slate-200 hover:border-slate-300"
                      }`}
                    >
                      {c.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                  Your Consultation Review
                </label>
                <textarea
                  rows={3}
                  value={fbComment}
                  onChange={(e) => setFbComment(e.target.value)}
                  placeholder="How was the doctor's explanation, diagnosis clarity, and waiting time experience?"
                  className="w-full p-3 text-xs rounded-2xl border border-slate-200 focus:outline-hidden focus:ring-2 focus:ring-teal-500/30"
                />
              </div>

              <div className="flex gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setFeedbackApt(null)}
                  className="px-4 py-2.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={fbSubmitting || fbComment.trim().length < 2}
                  className="flex-1 py-2.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-extrabold text-xs shadow-md transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  {fbSubmitting ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Analyzing &amp; Updating Rating...</span>
                    </>
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      <span>Submit Feedback &amp; Compute Resonance</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* AI Waiting-Time Explainer Modal */}
      {explainingApt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-4 animate-in fade-in">
          <div className="relative w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl border border-sky-100 max-h-[90vh] overflow-y-auto">
            <button
              onClick={() => {
                setExplainingApt(null);
                setExplanationData(null);
              }}
              className="absolute right-4 top-4 rounded-full p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-2">
              <div className="p-2 rounded-xl bg-sky-100 text-sky-700">
                <Sparkles className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-extrabold text-slate-900">AI Waiting-Time Assistant</h3>
                <p className="text-xs text-slate-500">
                  {explainingApt.doctor_name} · {explainingApt.department}
                </p>
              </div>
            </div>

            {explainingLoading ? (
              <div className="py-12 flex flex-col items-center justify-center gap-3">
                <RefreshCw className="w-6 h-6 animate-spin text-sky-600" />
                <p className="text-xs font-semibold text-slate-600">
                  Analyzing live queue telemetry and doctor pace...
                </p>
              </div>
            ) : explanationData ? (
              <div className="mt-4 space-y-3">
                <div className="rounded-2xl bg-sky-50/80 p-4 border border-sky-200">
                  <p className="text-xs text-slate-800 leading-relaxed font-medium">
                    {explanationData.grounded_explanation}
                  </p>
                </div>

                {explanationData.key_factors && explanationData.key_factors.length > 0 && (
                  <div>
                    <h4 className="text-xs font-bold text-slate-700 mb-1.5">Contributing Queue Factors:</h4>
                    <ul className="space-y-1">
                      {explanationData.key_factors.map((f: string, i: number) => (
                        <li key={i} className="text-xs text-slate-600 flex items-center gap-2">
                          <span className="w-1.5 h-1.5 rounded-full bg-sky-500" />
                          {f}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {explanationData.next_steps && (
                  <div>
                    <h4 className="text-xs font-bold text-slate-700 mb-1.5">Recommended Actions:</h4>
                    <ul className="space-y-1">
                      {explanationData.next_steps.map((s: string, i: number) => (
                        <li key={i} className="text-xs text-slate-600 flex items-center gap-2">
                          <ChevronRight className="w-3.5 h-3.5 text-emerald-600" />
                          {s}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <p className="text-[10px] text-amber-700 font-medium italic border-t border-slate-100 pt-2">
                  * {explanationData.disclaimer || "Estimated — not guaranteed. MedNexora AI provides operational queue estimates and does not replace emergency triage."}
                </p>

                {/* Interactive Query Box */}
                <form onSubmit={handleCustomQuery} className="mt-3 flex gap-2 pt-2 border-t border-slate-100">
                  <input
                    type="text"
                    value={userQuery}
                    onChange={(e) => setUserQuery(e.target.value)}
                    placeholder="Ask a question (e.g., Why is doctor late?)"
                    className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-sky-500"
                  />
                  <button
                    type="submit"
                    className="rounded-xl bg-sky-600 px-3 py-2 text-xs font-bold text-white hover:bg-sky-700 transition-all"
                  >
                    Ask
                  </button>
                </form>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </section>
  );
}
