"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CalendarPlus,
  Check,
  Clock,
  FileText,
  Loader2,
  Play,
  RefreshCw,
  Search,
  UserCheck,
  UserPlus,
  UserX,
  X,
  MessageSquarePlus,
} from "lucide-react";
import { api } from "@/services/api";

interface DoctorAppointmentsModuleProps {
  onOpenRx: (apt: any) => void;
  onSyncTrigger?: () => void;
}

const STATUS_BADGES: Record<string, string> = {
  Pending: "bg-indigo-50 text-indigo-800 border-indigo-200",
  Confirmed: "bg-sky-50 text-sky-800 border-sky-200",
  Arrived: "bg-cyan-50 text-cyan-800 border-cyan-200",
  Waiting: "bg-amber-50 text-amber-800 border-amber-200",
  "In Consultation": "bg-emerald-100 text-emerald-900 border-emerald-300",
  Completed: "bg-slate-100 text-slate-700 border-slate-200",
  Cancelled: "bg-rose-50 text-rose-700 border-rose-200",
  "No Show": "bg-orange-50 text-orange-800 border-orange-200",
  Emergency: "bg-rose-600 text-white border-rose-600",
};

export default function DoctorAppointmentsModule({ onOpenRx, onSyncTrigger }: DoctorAppointmentsModuleProps) {
  const [appointments, setAppointments] = useState<any[]>([]);
  const [urgentRequests, setUrgentRequests] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [targetDate, setTargetDate] = useState("");
  const [search, setSearch] = useState("");
  const [actingId, setActingId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Modals
  const [showWalkIn, setShowWalkIn] = useState(false);
  const [walkIn, setWalkIn] = useState({ patient_name: "", patient_phone: "", appointment_type: "General Consultation", symptoms: "", priority_level: "NORMAL", is_emergency: false });
  const [rescheduleApt, setRescheduleApt] = useState<any>(null);
  const [reschedData, setReschedData] = useState({ target_date: new Date().toISOString().slice(0, 10), start_time: "10:00", reason: "" });
  const [followUpApt, setFollowUpApt] = useState<any>(null);
  const [followUpData, setFollowUpData] = useState(() => ({
    target_date: new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
    start_time: "11:00",
    notes: "",
  }));
  const [instrApt, setInstrApt] = useState<any>(null);
  const [instrText, setInstrText] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [res, urgRes] = await Promise.all([
        api.getDoctorPortalAppointments({
          targetDate: targetDate || undefined,
          statusFilter,
          search: search || undefined,
        }),
        api.getDoctorUrgentRequests().catch(() => ({ requests: [] })),
      ]);
      setAppointments(res.appointments || []);
      setUrgentRequests((urgRes.requests || []).filter((r: any) => r.approval_status === "PENDING_APPROVAL"));
    } catch (err: any) {
      setNotice(err.message || "Failed to load appointments.");
    } finally {
      setLoading(false);
    }
  }, [targetDate, statusFilter, search]);

  const handleUrgentReview = async (reqId: number, approve: boolean) => {
    const review_note = approve ? "Approved by attending doctor for priority consultation" : (window.prompt("Reason for declining urgent request:") || "Cannot accommodate urgent override");
    try {
      const res = await api.reviewDoctorUrgentRequest(reqId, { approve, review_note });
      setNotice(res.message);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Urgent request decision failed.");
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter, targetDate]);

  const runAction = async (id: number, action: string, extra?: { reason?: string; priority_level?: string; instructions?: string }) => {
    setActingId(id);
    try {
      const res = await api.performDoctorAppointmentAction(id, { action, ...extra });
      setNotice(res.message || `Updated appointment (${action}).`);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Action failed.");
    } finally {
      setActingId(null);
    }
  };

  const handleWalkInSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.createWalkInAppointment(walkIn);
      setNotice(res.message);
      setShowWalkIn(false);
      setWalkIn({ patient_name: "", patient_phone: "", appointment_type: "General Consultation", symptoms: "", priority_level: "NORMAL", is_emergency: false });
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Walk-in intake failed.");
    }
  };

  const handleRescheduleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rescheduleApt) return;
    try {
      const res = await api.rescheduleDoctorAppointment(rescheduleApt.id, reschedData);
      setNotice(res.message);
      setRescheduleApt(null);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Reschedule failed.");
    }
  };

  const handleFollowUpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!followUpApt) return;
    try {
      const res = await api.scheduleDoctorFollowUp({
        patient_id: followUpApt.patient_id,
        source_appointment_id: followUpApt.id,
        ...followUpData,
      });
      setNotice(res.message);
      setFollowUpApt(null);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Follow-up scheduling failed.");
    }
  };

  const handleInstructionsSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!instrApt || !instrText.trim()) return;
    await runAction(instrApt.id, "ADD_INSTRUCTIONS", { instructions: instrText.trim() });
    setInstrApt(null);
    setInstrText("");
  };

  return (
    <div className="space-y-4">
      {notice && (
        <div className="rounded-2xl border border-sky-200 bg-sky-50 px-4 py-2.5 text-xs font-bold text-sky-900 flex justify-between items-center">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      {urgentRequests.length > 0 && (
        <div className="rounded-3xl border-2 border-amber-300 bg-amber-50/70 p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-black uppercase tracking-wider text-amber-950">
              Clinician Approval Required · Urgent Front-Desk Requests ({urgentRequests.length})
            </h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
            {urgentRequests.map((ur) => (
              <div key={ur.id} className="rounded-2xl bg-white border border-amber-200 p-3 space-y-1.5">
                <div className="flex justify-between items-center">
                  <b className="text-slate-900">{ur.patient_name} · <span className="font-mono">{ur.request_code}</span></b>
                  <span className="text-[10px] text-slate-500">{ur.created_at}</span>
                </div>
                <p className="text-slate-700"><b>Stated Reason:</b> {ur.reason}</p>
                <div className="flex gap-2 pt-1">
                  <button type="button" onClick={() => handleUrgentReview(ur.id, true)} className="px-3 py-1 rounded-xl bg-emerald-600 text-white font-bold">
                    Approve Priority Slot
                  </button>
                  <button type="button" onClick={() => handleUrgentReview(ur.id, false)} className="px-3 py-1 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 font-bold">
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Controls Bar */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-black text-slate-900">Appointments &amp; Live Queue Control ({appointments.length})</h2>
            <p className="text-xs text-slate-500">Full status workflow synced directly with Patient Portal appointments &amp; notifications</p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setShowWalkIn(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-xs font-extrabold"
            >
              <UserPlus className="w-3.5 h-3.5" /> Add Walk-In Patient
            </button>
            <button
              type="button"
              onClick={load}
              className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-teal-600" : ""}`} />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search patient, code, token, symptoms..."
              className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200 text-xs"
            />
          </div>
          <input
            type="date"
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 text-xs font-semibold"
          />
          {targetDate && (
            <button type="button" onClick={() => setTargetDate("")} className="text-xs font-bold text-slate-500 hover:text-slate-800">
              Clear Date
            </button>
          )}
          <button type="button" onClick={load} className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold">
            Apply
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "ALL", label: "All" },
            { id: "TODAY", label: "Today" },
            { id: "UPCOMING", label: "Upcoming" },
            { id: "CONFIRMED", label: "Confirmed" },
            { id: "WAITING", label: "Waiting / Arrived" },
            { id: "IN_CONSULTATION", label: "In Consultation" },
            { id: "COMPLETED", label: "Completed" },
            { id: "CANCELLED", label: "Cancelled" },
            { id: "NO_SHOW", label: "No Show" },
            { id: "EMERGENCY", label: "Emergency" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setStatusFilter(tab.id)}
              className={`px-3 py-1 rounded-xl text-[11px] font-bold border ${
                statusFilter === tab.id
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Table */}
        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full min-w-[880px] text-left text-xs">
            <thead className="bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500 border-b border-slate-100">
              <tr>
                <th className="px-4 py-3">Token &amp; Code</th>
                <th className="px-4 py-3">Patient &amp; Symptoms</th>
                <th className="px-4 py-3">Schedule</th>
                <th className="px-4 py-3">AI Wait / ETA</th>
                <th className="px-4 py-3">Priority &amp; Status</th>
                <th className="px-4 py-3 text-right">Workflow Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto text-teal-600" />
                  </td>
                </tr>
              ) : appointments.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-slate-500">No appointments match the selected filters.</td>
                </tr>
              ) : (
                appointments.map((apt) => {
                  const isFinal = ["COMPLETED", "CANCELLED", "NO_SHOW"].includes(apt.status);
                  return (
                    <tr key={apt.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3 font-black text-slate-900">
                        <span className="inline-block px-2 py-0.5 rounded-md bg-slate-900 text-teal-300 text-[11px] font-black">
                          Token #{apt.token}
                        </span>
                        <span className="block text-[10px] font-semibold text-slate-500 mt-0.5">{apt.appointment_code}</span>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-extrabold text-slate-900">{apt.patient_name}</p>
                        <p className="text-[11px] text-slate-500 truncate max-w-[220px]">{apt.symptoms || apt.department}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-800">{apt.scheduled_date}</p>
                        <p className="text-[11px] text-slate-500">
                          {apt.slot_time_range || apt.scheduled_time} · {apt.appointment_type}
                        </p>
                        <span
                          className={`inline-block mt-0.5 text-[9px] font-black px-1.5 py-0.2 rounded ${
                            apt.payment_status === "SUCCESSFUL"
                              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                              : "bg-amber-50 text-amber-800 border border-amber-200"
                          }`}
                        >
                          {apt.payment_mode === "ONLINE" ? "Online" : "At Counter"} · {apt.payment_status || "PENDING"}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {isFinal ? (
                          <span className="text-slate-400">
                            {apt.actual_wait_minutes != null ? `Actual: ${apt.actual_wait_minutes}m` : "Concluded"}
                          </span>
                        ) : (
                          <div>
                            <span className="font-black text-sky-800">~{apt.estimated_wait_minutes}m</span>
                            <span className="block text-[10px] text-slate-500">
                              Start {new Date(apt.predicted_start_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </span>
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 space-y-1">
                        <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-black border ${STATUS_BADGES[apt.status_label] || "bg-slate-100 text-slate-700 border-slate-200"}`}>
                          {apt.status_label}
                        </span>
                        <div className="text-[10px] font-bold text-slate-500">
                          Priority: <span className={apt.priority_level === "EMERGENCY" || apt.priority_level === "URGENT" ? "text-rose-700" : "text-slate-700"}>{apt.priority_level}</span>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="flex justify-end items-center gap-1 flex-wrap">
                          {apt.status === "CONFIRMED" && (
                            <>
                              <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "ACCEPT")} title="Accept / Confirm" className="px-2 py-1 rounded-lg bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-200 font-bold">
                                <Check className="w-3 h-3 inline" /> Accept
                              </button>
                              <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "ARRIVED")} title="Mark Arrived & Check-In" className="px-2 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 font-bold">
                                <UserCheck className="w-3 h-3 inline" /> Arrived
                              </button>
                            </>
                          )}
                          {(apt.status === "CONFIRMED" || apt.status === "WAITING") && (
                            <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "START")} className="px-2 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold">
                              <Play className="w-3 h-3 inline" /> Start
                            </button>
                          )}
                          {apt.status === "IN_CONSULTATION" && (
                            <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "COMPLETE")} className="px-2 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-bold">
                              Complete
                            </button>
                          )}
                          {!isFinal && (
                            <>
                              <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "SET_PRIORITY", { priority_level: "URGENT" })} className="px-2 py-1 rounded-lg bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 font-bold">
                                Urgent
                              </button>
                              <button onClick={() => setRescheduleApt(apt)} className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold">
                                Reschedule
                              </button>
                              <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "NO_SHOW")} className="p-1.5 rounded-lg bg-orange-50 hover:bg-orange-100 text-orange-700" title="No Show">
                                <UserX className="w-3.5 h-3.5" />
                              </button>
                              <button disabled={actingId === apt.id} onClick={() => runAction(apt.id, "REJECT", { reason: "Slot rescheduled by clinic" })} className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700" title="Reject / Cancel">
                                <X className="w-3.5 h-3.5" />
                              </button>
                            </>
                          )}
                          <button onClick={() => { setInstrApt(apt); setInstrText(apt.consultation_instructions || ""); }} className="px-2 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 font-bold" title="Consultation Instructions">
                            <MessageSquarePlus className="w-3 h-3 inline" /> Instruct
                          </button>
                          <button onClick={() => setFollowUpApt(apt)} className="px-2 py-1 rounded-lg bg-cyan-50 hover:bg-cyan-100 text-cyan-800 border border-cyan-200 font-bold" title="Schedule Follow-Up">
                            <CalendarPlus className="w-3 h-3 inline" /> Follow-Up
                          </button>
                          {apt.status !== "CANCELLED" && (
                            <button onClick={() => onOpenRx(apt)} className="px-2 py-1 rounded-lg bg-teal-600 hover:bg-teal-500 text-white font-bold">
                              <FileText className="w-3 h-3 inline" /> {apt.has_prescription ? "Edit e-Rx" : "e-Rx"}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Walk-In Modal */}
      {showWalkIn && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleWalkInSubmit} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Walk-In Patient Check-In</h3>
            <input required type="text" placeholder="Patient Full Name" value={walkIn.patient_name} onChange={(e) => setWalkIn({ ...walkIn, patient_name: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <input required type="text" placeholder="Mobile Number" value={walkIn.patient_phone} onChange={(e) => setWalkIn({ ...walkIn, patient_phone: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <select value={walkIn.appointment_type} onChange={(e) => setWalkIn({ ...walkIn, appointment_type: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs">
              <option>General Consultation</option>
              <option>Follow-up</option>
              <option>Specialist Consultation</option>
              <option>Detailed Consultation</option>
            </select>
            <textarea required rows={2} placeholder="Chief complaints / symptoms" value={walkIn.symptoms} onChange={(e) => setWalkIn({ ...walkIn, symptoms: e.target.value })} className="w-full rounded-xl border border-slate-300 p-2.5 text-xs" />
            <label className="flex items-center gap-2 text-xs font-bold text-rose-700">
              <input type="checkbox" checked={walkIn.is_emergency} onChange={(e) => setWalkIn({ ...walkIn, is_emergency: e.target.checked })} />
              Immediate Emergency Priority
            </label>
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setShowWalkIn(false)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-teal-600 text-white text-xs font-bold">Add to Live Queue</button>
            </div>
          </form>
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleRescheduleSubmit} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Reschedule {rescheduleApt.appointment_code}</h3>
            <input required type="date" value={reschedData.target_date} onChange={(e) => setReschedData({ ...reschedData, target_date: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <input required type="time" value={reschedData.start_time} onChange={(e) => setReschedData({ ...reschedData, start_time: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <input type="text" placeholder="Reason for patient notification" value={reschedData.reason} onChange={(e) => setReschedData({ ...reschedData, reason: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setRescheduleApt(null)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-sky-600 text-white text-xs font-bold">Confirm &amp; Notify</button>
            </div>
          </form>
        </div>
      )}

      {/* Follow-Up Modal */}
      {followUpApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleFollowUpSubmit} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Schedule Follow-Up · {followUpApt.patient_name}</h3>
            <input required type="date" value={followUpData.target_date} onChange={(e) => setFollowUpData({ ...followUpData, target_date: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <input required type="time" value={followUpData.start_time} onChange={(e) => setFollowUpData({ ...followUpData, start_time: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs" />
            <textarea rows={2} placeholder="Follow-up clinical purpose / tests to bring..." value={followUpData.notes} onChange={(e) => setFollowUpData({ ...followUpData, notes: e.target.value })} className="w-full rounded-xl border border-slate-300 p-2.5 text-xs" />
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setFollowUpApt(null)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-cyan-600 text-white text-xs font-bold">Book Follow-Up</button>
            </div>
          </form>
        </div>
      )}

      {/* Consultation Instructions Modal */}
      {instrApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleInstructionsSubmit} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Consultation Instructions · {instrApt.patient_name}</h3>
            <textarea required rows={3} placeholder="Enter approved clinical care instructions (visible immediately to patient)..." value={instrText} onChange={(e) => setInstrText(e.target.value)} className="w-full rounded-xl border border-slate-300 p-2.5 text-xs" />
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setInstrApt(null)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-indigo-600 text-white text-xs font-bold">Save &amp; Share with Patient</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
