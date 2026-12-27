"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Headphones,
  LifeBuoy,
  Loader2,
  MessageSquareWarning,
  PhoneCall,
  RefreshCw,
  Send,
} from "lucide-react";
import { api } from "@/services/api";
import { Appointment } from "@/types";
import { getStoredToken, getStoredUser } from "@/lib/auth";
import Link from "next/link";

const CATEGORIES = [
  { id: "APPOINTMENT", label: "Appointment & Slots" },
  { id: "PAYMENT_REFUND", label: "Payment & Refund" },
  { id: "WAITING_TIME", label: "Waiting Time & Queue" },
  { id: "DOCTOR_CARE", label: "Hospital / Doctor Care" },
  { id: "TECHNICAL", label: "Technical / App Issue" },
  { id: "EMERGENCY", label: "Emergency Support" },
  { id: "SERVICE", label: "General Support" },
];

const STATUS_STYLE: Record<string, string> = {
  OPEN: "bg-amber-100 text-amber-900 border-amber-200",
  ASSIGNED: "bg-sky-100 text-sky-900 border-sky-200",
  IN_PROGRESS: "bg-indigo-100 text-indigo-900 border-indigo-200",
  RESOLVED: "bg-emerald-100 text-emerald-900 border-emerald-200",
  CLOSED: "bg-slate-200 text-slate-800 border-slate-300",
};

export default function ComplaintSupportModule({
  appointments = [],
  compact = false,
}: {
  appointments?: Appointment[];
  compact?: boolean;
}) {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [isLoggedInPatient, setIsLoggedInPatient] = useState(false);

  const [category, setCategory] = useState("APPOINTMENT");
  const [priority, setPriority] = useState("MEDIUM");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [appointmentId, setAppointmentId] = useState<string>("");
  const [notice, setNotice] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    const token = getStoredToken();
    const u = getStoredUser();
    setIsLoggedInPatient(Boolean(token && u && u.role === "patient"));
  }, []);

  const loadComplaints = useCallback(async () => {
    const token = getStoredToken();
    const u = getStoredUser();
    if (!token || !u || u.role !== "patient") return;
    setLoading(true);
    try {
      const res = await api.getPatientComplaints();
      setItems(res.items || []);
    } catch {
      // silent
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadComplaints();
  }, [loadComplaints]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isLoggedInPatient) {
      setNotice({ type: "err", text: "Please sign in as a patient to submit a support ticket." });
      return;
    }
    setSubmitting(true);
    setNotice(null);
    try {
      const res = await api.submitPatientComplaint({
        category,
        priority,
        subject: subject.trim(),
        description: description.trim(),
        appointment_id: appointmentId ? Number(appointmentId) : undefined,
      });
      setNotice({ type: "ok", text: res.message || `Ticket ${res.ticket_code} submitted.` });
      setSubject("");
      setDescription("");
      setAppointmentId("");
      await loadComplaints();
    } catch (err: any) {
      setNotice({ type: "err", text: err.message || "Failed to submit complaint / support request." });
    } finally {
      setSubmitting(false);
    }
  };

  if (!isLoggedInPatient) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-700 space-y-2.5">
        <div className="flex items-center gap-2 font-black text-slate-900">
          <Headphones className="w-4 h-4 text-indigo-600" />
          <span>Complaint &amp; Support Desk</span>
        </div>
        <p className="text-slate-600">
          Sign in to your patient account to submit a complaint or support ticket, attach an appointment, and track real-time resolution updates.
        </p>
        <div className="flex flex-wrap gap-2">
          <Link href="/login" className="px-3.5 py-2 rounded-xl bg-slate-900 text-white font-bold">
            Patient Sign In
          </Link>
          <a href="tel:112" className="px-3.5 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 font-bold inline-flex items-center gap-1">
            <PhoneCall className="w-3.5 h-3.5" /> Emergency 112
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className={compact ? "space-y-3 text-xs" : "space-y-5 text-xs"}>
      {!compact && (
        <div className="rounded-3xl bg-gradient-to-r from-slate-900 via-indigo-950 to-sky-950 p-5 text-white flex flex-wrap items-center justify-between gap-4 shadow-md">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-indigo-500/20 border border-indigo-400/30 flex items-center justify-center">
              <LifeBuoy className="w-5 h-5 text-indigo-300" />
            </div>
            <div>
              <p className="text-[10px] font-black uppercase tracking-wider text-indigo-300">
                Patient Care Resolution Desk
              </p>
              <h3 className="text-lg font-black">Complaint &amp; Support Center</h3>
              <p className="text-[11px] text-slate-300">
                Report booking, payment, queue, or hospital issues — tracked directly with MedNexora Admin Support.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-3 py-1.5 rounded-xl bg-white/10 border border-white/15 font-bold text-[11px]">
              {items.filter((x) => ["OPEN", "ASSIGNED", "IN_PROGRESS"].includes(x.status)).length} Active
            </span>
            <button
              type="button"
              onClick={loadComplaints}
              className="p-2 rounded-xl bg-white/10 hover:bg-white/20"
              title="Refresh Tickets"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>
      )}

      {notice && (
        <div
          className={`rounded-xl border px-3.5 py-2.5 font-bold flex items-center gap-2 ${
            notice.type === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          {notice.type === "ok" ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
          )}
          <span>{notice.text}</span>
        </div>
      )}

      <div className={compact ? "space-y-3" : "grid grid-cols-1 lg:grid-cols-12 gap-5"}>
        {/* Submit Complaint / Support Form */}
        <form
          onSubmit={handleSubmit}
          className={
            compact
              ? "space-y-2.5"
              : "lg:col-span-6 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3.5"
          }
        >
          {!compact && (
            <h4 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <MessageSquareWarning className="w-4 h-4 text-indigo-600" />
              Raise a Complaint or Support Request
            </h4>
          )}

          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setCategory(c.id)}
                className={`px-2.5 py-1 rounded-xl border text-[11px] font-bold transition-all ${
                  category === c.id
                    ? "bg-indigo-600 text-white border-indigo-600"
                    : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className="font-bold text-slate-600">
              Priority
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
                <option value="URGENT">Urgent</option>
              </select>
            </label>

            {appointments.length > 0 && (
              <label className="font-bold text-slate-600">
                Related Appointment (Optional)
                <select
                  value={appointmentId}
                  onChange={(e) => setAppointmentId(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900"
                >
                  <option value="">None / General</option>
                  {appointments.slice(0, 10).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.appointment_code || `#${a.id}`} · {a.hospital_name || "Hospital"}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          <input
            required
            minLength={3}
            type="text"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Brief subject (e.g. Refund pending for cancelled slot)"
            className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:outline-none focus:border-indigo-500"
          />

          <textarea
            required
            minLength={5}
            rows={compact ? 2 : 4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe your issue or support question in detail..."
            className="w-full rounded-xl border border-slate-300 bg-white p-3 text-xs text-slate-900 focus:outline-none focus:border-indigo-500"
          />

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-indigo-700 text-white font-black inline-flex items-center justify-center gap-2 transition disabled:opacity-50"
          >
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            {submitting ? "Submitting Ticket..." : "Submit Complaint / Support Request"}
          </button>
        </form>

        {/* My Tickets History */}
        <div
          className={
            compact
              ? "space-y-2 max-h-[170px] overflow-y-auto pt-2 border-t border-slate-100"
              : "lg:col-span-6 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3"
          }
        >
          <div className="flex items-center justify-between">
            <h4 className={compact ? "text-[11px] font-black uppercase text-slate-500" : "text-sm font-black text-slate-900"}>
              My Tickets ({items.length})
            </h4>
          </div>

          {loading ? (
            <div className="py-6 text-center">
              <Loader2 className="w-4 h-4 animate-spin mx-auto text-indigo-600" />
            </div>
          ) : items.length === 0 ? (
            <p className="text-[11px] text-slate-400 py-4 text-center">
              No complaints or support requests submitted yet.
            </p>
          ) : (
            <div className={compact ? "space-y-1.5" : "space-y-2.5 max-h-[380px] overflow-y-auto pr-1"}>
              {items.slice(0, compact ? 4 : 50).map((t) => (
                <div key={t.id} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <span className="font-mono font-black text-indigo-700 text-[10px]">
                      {t.ticket_code} · {(t.category || "SERVICE").replace(/_/g, " ")}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full border text-[10px] font-black ${
                        STATUS_STYLE[t.status] || "bg-slate-100 text-slate-700 border-slate-200"
                      }`}
                    >
                      {t.status}
                    </span>
                  </div>
                  <p className="font-black text-slate-900 text-xs">{t.subject}</p>
                  {!compact && <p className="text-slate-600">{t.description}</p>}
                  {t.resolution_note && (
                    <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-2.5 py-1.5 text-[11px] text-emerald-900">
                      <b>Support Response:</b> {t.resolution_note}
                    </div>
                  )}
                  <p className="text-[10px] text-slate-400 inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" /> {t.created_at ? new Date(t.created_at).toLocaleString("en-IN") : ""} · Priority: {t.priority}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
