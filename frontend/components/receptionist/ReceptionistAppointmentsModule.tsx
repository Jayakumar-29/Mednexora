"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarCheck2,
  Check,
  Loader2,
  Printer,
  RefreshCw,
  Search,
  UserCheck,
  UserPlus,
  X,
} from "lucide-react";
import { api } from "@/services/api";

export default function ReceptionistAppointmentsModule({
  initialSubTab = "ONLINE",
  preselectedPatient = null,
  onNotify,
  onGlobalRefresh,
}: {
  initialSubTab?: string;
  preselectedPatient?: any;
  onNotify: (msg: string) => void;
  onGlobalRefresh: () => void;
}) {
  const [subTab, setSubTab] = useState<"ALL" | "ONLINE" | "OFFLINE" | "WALK_IN" | "URGENT">(
    (["ONLINE", "OFFLINE", "WALK_IN", "URGENT"].includes(initialSubTab) ? initialSubTab : "ALL") as any
  );

  const [appointments, setAppointments] = useState<any[]>([]);
  const [urgentRequests, setUrgentRequests] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [sourceFilter, setSourceFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [q, setQ] = useState("");

  // Shared booking state (Patient search/select + Doctor/Date/Slot)
  const [patientQuery, setPatientQuery] = useState("");
  const [patientMatches, setPatientMatches] = useState<any[]>([]);
  const [selectedPatient, setSelectedPatient] = useState<any>(preselectedPatient);
  const [quickReg, setQuickReg] = useState({ full_name: "", mobile_number: "", age: "", gender: "Male" });
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [doctorsAvail, setDoctorsAvail] = useState<any[]>([]);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>("");
  const [selectedSlotId, setSelectedSlotId] = useState<number | null>(null);
  const [bookingType, setBookingType] = useState("General Consultation");
  const [symptoms, setSymptoms] = useState("");
  const [autoCheckIn, setAutoCheckIn] = useState(true);
  const [urgentReason, setUrgentReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Slip & Reschedule modal
  const [slipApt, setSlipApt] = useState<any>(null);
  const [rescheduleApt, setRescheduleApt] = useState<any>(null);
  const [reschedSlotId, setReschedSlotId] = useState<number | null>(null);
  const [reschedReason, setReschedReason] = useState("Rescheduled at reception desk");

  useEffect(() => {
    if (["ONLINE", "OFFLINE", "WALK_IN", "URGENT"].includes(initialSubTab)) {
      setSubTab(initialSubTab as any);
    }
  }, [initialSubTab]);

  useEffect(() => {
    if (preselectedPatient) setSelectedPatient(preselectedPatient);
  }, [preselectedPatient]);

  const loadAppointments = useCallback(async () => {
    setLoading(true);
    try {
      const [res, urgRes] = await Promise.all([
        api.getReceptionistAppointments({ source: sourceFilter, status: statusFilter, q: q || undefined }),
        api.getReceptionistUrgentRequests().catch(() => ({ requests: [] })),
      ]);
      setAppointments(res.appointments || []);
      setUrgentRequests(urgRes.requests || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load appointments.");
    } finally {
      setLoading(false);
    }
  }, [sourceFilter, statusFilter, q]);

  const loadDoctorsSlots = useCallback(async (d: string) => {
    try {
      const res = await api.getReceptionistDoctorAvailability(d);
      setDoctorsAvail(res.doctors || []);
      if (!selectedDoctorId && (res.doctors || []).length > 0) {
        setSelectedDoctorId(String(res.doctors[0].doctor_id));
      }
    } catch {
      // ignore
    }
  }, [selectedDoctorId]);

  useEffect(() => {
    loadAppointments();
  }, [sourceFilter, statusFilter]);

  useEffect(() => {
    loadDoctorsSlots(targetDate);
  }, [targetDate, loadDoctorsSlots]);

  const searchPatients = async () => {
    const res = await api.searchReceptionistPatients(patientQuery || undefined);
    setPatientMatches(res.patients || []);
  };

  const quickRegisterPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.registerReceptionistPatient({
        full_name: quickReg.full_name,
        mobile_number: quickReg.mobile_number,
        age: quickReg.age ? Number(quickReg.age) : undefined,
        gender: quickReg.gender,
      });
      setSelectedPatient(res.patient);
      onNotify(res.message);
      setQuickReg({ full_name: "", mobile_number: "", age: "", gender: "Male" });
    } catch (err: any) {
      onNotify(err.message || "Quick patient registration failed.");
    }
  };

  const handleAction = async (id: number, action: string) => {
    let reason: string | undefined = undefined;
    if (action === "REJECT" || action === "CANCEL") {
      const input = window.prompt(`Enter reason for ${action.toLowerCase()}:`);
      if (!input || input.trim().length < 2) return;
      reason = input.trim();
    }
    try {
      const res = await api.performReceptionistAppointmentAction(id, { action, reason });
      onNotify(`Appointment updated (${action}) and synced across portals.`);
      if (action === "SEND_CONFIRMATION" || action === "VERIFY") {
        setSlipApt(res.appointment);
      }
      await loadAppointments();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Appointment action failed.");
    }
  };

  const activeDoc = doctorsAvail.find((d) => String(d.doctor_id) === String(selectedDoctorId));

  const submitOfflineOrWalkIn = async (e: React.FormEvent, mode: "OFFLINE" | "WALK_IN") => {
    e.preventDefault();
    if (!selectedPatient || !selectedDoctorId) {
      onNotify("Select/register a patient and a doctor first.");
      return;
    }
    if (mode === "OFFLINE" && !selectedSlotId) {
      onNotify("Select an available appointment slot for offline booking.");
      return;
    }
    setSubmitting(true);
    try {
      const res =
        mode === "OFFLINE"
          ? await api.bookReceptionistOfflineAppointment({
              patient_id: selectedPatient.id,
              doctor_id: Number(selectedDoctorId),
              slot_id: selectedSlotId!,
              appointment_type: bookingType,
              symptoms: symptoms || undefined,
              auto_check_in: autoCheckIn,
            })
          : await api.bookReceptionistWalkInAppointment({
              patient_id: selectedPatient.id,
              doctor_id: Number(selectedDoctorId),
              slot_id: selectedSlotId || undefined,
              appointment_type: bookingType,
              symptoms: symptoms || undefined,
            });
      setSlipApt(res.appointment);
      onNotify(`${mode === "OFFLINE" ? "Offline" : "Walk-In"} booking confirmed (${res.appointment.appointment_code}) · Token ${res.appointment.token}.`);
      setSelectedSlotId(null);
      setSymptoms("");
      await loadAppointments();
      await loadDoctorsSlots(targetDate);
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Booking failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const submitUrgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPatient || !selectedDoctorId || !urgentReason.trim()) {
      onNotify("Select patient, doctor, and record the patient's stated reason.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.createReceptionistUrgentRequest({
        patient_id: selectedPatient.id,
        doctor_id: Number(selectedDoctorId),
        department: activeDoc?.specialization,
        reason: urgentReason.trim(),
        requested_slot_id: selectedSlotId || undefined,
      });
      onNotify(res.message);
      setUrgentReason("");
      await loadAppointments();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to submit urgent request.");
    } finally {
      setSubmitting(false);
    }
  };

  const submitReschedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rescheduleApt || !reschedSlotId) return;
    try {
      const res = await api.rescheduleReceptionistAppointment(rescheduleApt.id, {
        new_slot_id: reschedSlotId,
        reason: reschedReason,
      });
      onNotify(`Rescheduled ${res.appointment.appointment_code} and updated slots.`);
      setRescheduleApt(null);
      setReschedSlotId(null);
      await loadAppointments();
      await loadDoctorsSlots(targetDate);
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Reschedule failed.");
    }
  };

  return (
    <div className="space-y-5 text-xs">
      {/* Workflow Mode Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "ONLINE", label: "Online & All Appointments" },
          { id: "OFFLINE", label: "Offline Appointment Booking" },
          { id: "WALK_IN", label: "Walk-In Queue Booking" },
          { id: "URGENT", label: "Urgent Appointment Coordination" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setSubTab(t.id as any)}
            className={`px-4 py-2 rounded-2xl font-black border transition-all ${
              subTab === t.id ? "bg-cyan-700 text-white border-cyan-700 shadow-sm" : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Patient + Doctor + Slot Shared Workflow for OFFLINE / WALK_IN / URGENT */}
      {subTab !== "ONLINE" && (
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h2 className="text-base font-black text-slate-900">
                {subTab === "OFFLINE"
                  ? "Offline Counter Booking Workflow"
                  : subTab === "WALK_IN"
                  ? "Walk-In Instant Queue Booking"
                  : "Urgent Appointment Coordination (Clinician Approval)"}
              </h2>
              <p className="text-slate-500">
                Uses Unified Appointment Engine with atomic slot locking and zero double-booking
              </p>
            </div>
          </div>

          {subTab === "URGENT" && (
            <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-rose-900 font-semibold flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <span>
                Clinical Safety Rule: Receptionists must NOT independently determine medical severity or bypass doctor approval. Direct any potentially life-threatening emergency (chest pain, stroke, unconsciousness, severe bleeding) immediately to Emergency Services / 112.
              </span>
            </div>
          )}

          {/* Step 1: Select or Register Patient */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 bg-slate-50 p-4 rounded-2xl border border-slate-200">
            <div className="lg:col-span-6 space-y-2">
              <p className="font-black text-slate-800">1. Find Existing Patient</p>
              <div className="flex gap-2">
                <input
                  value={patientQuery}
                  onChange={(e) => setPatientQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && searchPatients()}
                  placeholder="Search mobile number, Patient ID, or name..."
                  className="flex-1 rounded-xl border border-slate-300 px-3 py-2 bg-white"
                />
                <button type="button" onClick={searchPatients} className="px-3.5 py-2 rounded-xl bg-slate-900 text-white font-bold">
                  Find
                </button>
              </div>
              {selectedPatient && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 flex justify-between items-center">
                  <span>
                    Selected: <b>{selectedPatient.full_name}</b> ({selectedPatient.patient_code} · {selectedPatient.mobile_number})
                  </span>
                  <button type="button" onClick={() => setSelectedPatient(null)} className="text-rose-700 font-bold underline">Change</button>
                </div>
              )}
              {patientMatches.length > 0 && !selectedPatient && (
                <div className="max-h-32 overflow-y-auto space-y-1">
                  {patientMatches.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelectedPatient(p)}
                      className="w-full text-left px-3 py-1.5 rounded-xl bg-white border border-slate-200 hover:border-cyan-500 flex justify-between"
                    >
                      <span><b>{p.full_name}</b> ({p.patient_code})</span>
                      <span className="text-slate-500">{p.mobile_number}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <form onSubmit={quickRegisterPatient} className="lg:col-span-6 space-y-2 border-t lg:border-t-0 lg:border-l border-slate-200 pt-3 lg:pt-0 lg:pl-4">
              <p className="font-black text-slate-800">Or Quick-Register New Patient (Duplicate Safe)</p>
              <div className="grid grid-cols-2 gap-2">
                <input required placeholder="Full Name *" value={quickReg.full_name} onChange={(e) => setQuickReg({ ...quickReg, full_name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white" />
                <input required placeholder="10-Digit Mobile *" value={quickReg.mobile_number} onChange={(e) => setQuickReg({ ...quickReg, mobile_number: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white" />
                <input type="number" placeholder="Age" value={quickReg.age} onChange={(e) => setQuickReg({ ...quickReg, age: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white" />
                <button type="submit" className="rounded-xl bg-cyan-700 text-white font-black py-1.5 inline-flex items-center justify-center gap-1">
                  <UserPlus className="w-3.5 h-3.5" /> Save &amp; Select
                </button>
              </div>
            </form>
          </div>

          {/* Step 2: Doctor, Schedule & Atomic Slot Selector */}
          <div className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <label className="font-bold text-slate-700">
                2. Date
                <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
              </label>
              <label className="font-bold text-slate-700 sm:col-span-2">
                3. Select Hospital Doctor
                <select value={selectedDoctorId} onChange={(e) => { setSelectedDoctorId(e.target.value); setSelectedSlotId(null); }} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-semibold">
                  {doctorsAvail.map((d) => (
                    <option key={d.doctor_id} value={d.doctor_id}>
                      Dr. {d.full_name} ({d.specialization}) · {d.status} · {d.available_slots_count} slots open
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {activeDoc && (
              <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4 space-y-2.5">
                <div className="flex flex-wrap justify-between items-center gap-2">
                  <div>
                    <b className="text-slate-900">{activeDoc.full_name}</b> · <span className="text-cyan-800 font-bold">{activeDoc.working_hours}</span>
                    {activeDoc.breaks?.length > 0 && (
                      <span className="ml-2 text-slate-500">
                        Breaks: {activeDoc.breaks.map((b: any) => `${b.start_time}-${b.end_time}`).join(", ")}
                      </span>
                    )}
                  </div>
                  <div className="flex gap-2 font-bold">
                    <span className="text-emerald-700">Open: {activeDoc.available_slots_count}</span>
                    <span className="text-slate-500">Booked: {activeDoc.booked_slots_count}</span>
                    <span className="text-rose-700">Blocked: {activeDoc.blocked_slots_count}</span>
                    <span className="text-sky-700">Capacity Left: {activeDoc.remaining_capacity}</span>
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {(activeDoc.slots || []).map((s: any) => {
                    const isOpen = s.status === "AVAILABLE";
                    const picked = selectedSlotId === s.id;
                    return (
                      <button
                        key={s.id}
                        type="button"
                        disabled={!isOpen}
                        onClick={() => setSelectedSlotId(s.id)}
                        className={`px-3 py-1.5 rounded-xl text-[11px] font-bold border transition-all ${
                          picked
                            ? "bg-cyan-700 text-white border-cyan-700 shadow-sm"
                            : isOpen
                            ? "bg-white text-slate-800 border-slate-200 hover:border-cyan-500"
                            : "bg-slate-200 text-slate-400 border-slate-200 cursor-not-allowed line-through"
                        }`}
                      >
                        {s.start_time}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {subTab === "URGENT" ? (
              <form onSubmit={submitUrgent} className="space-y-3">
                <textarea
                  required
                  rows={2}
                  value={urgentReason}
                  onChange={(e) => setUrgentReason(e.target.value)}
                  placeholder="Record patient's stated reason for requesting an earlier urgent consultation..."
                  className="w-full rounded-xl border border-slate-300 p-3"
                />
                <button type="submit" disabled={submitting} className="px-5 py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-black">
                  {submitting ? "Forwarding..." : "Submit Urgent Request for Clinician Approval"}
                </button>
              </form>
            ) : (
              <form onSubmit={(e) => submitOfflineOrWalkIn(e, subTab as "OFFLINE" | "WALK_IN")} className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <select value={bookingType} onChange={(e) => setBookingType(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 font-semibold">
                    <option>General Consultation</option><option>Follow-up</option><option>Specialist Consultation</option><option>Detailed Consultation</option>
                  </select>
                  <input value={symptoms} onChange={(e) => setSymptoms(e.target.value)} placeholder="Visit reason / symptoms summary" className="rounded-xl border border-slate-300 px-3 py-2 sm:col-span-2" />
                </div>
                {subTab === "OFFLINE" && (
                  <label className="flex items-center gap-2 font-bold text-slate-700">
                    <input type="checkbox" checked={autoCheckIn} onChange={(e) => setAutoCheckIn(e.target.checked)} />
                    Check patient into waiting queue immediately
                  </label>
                )}
                <button type="submit" disabled={submitting} className="px-5 py-2.5 rounded-xl bg-cyan-700 hover:bg-cyan-800 text-white font-black">
                  {submitting ? "Confirming..." : subTab === "OFFLINE" ? "Confirm Offline Slot & Issue Token" : "Issue Walk-In Queue Token"}
                </button>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Urgent Requests Table when on URGENT */}
      {subTab === "URGENT" && urgentRequests.length > 0 && (
        <div className="rounded-3xl border border-amber-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900">Urgent Request Tracker ({urgentRequests.length})</h3>
          <div className="space-y-2">
            {urgentRequests.map((ur) => (
              <div key={ur.id} className="rounded-xl border border-slate-200 bg-slate-50 p-3 flex flex-wrap justify-between gap-2">
                <div>
                  <span className="font-mono font-bold mr-2">{ur.request_code}</span>
                  <b>{ur.patient_name}</b> → Dr. {ur.doctor_name} ({ur.department})
                  <p className="text-slate-600 mt-0.5">{ur.reason}</p>
                </div>
                <div className="text-right">
                  <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-black ${ur.approval_status === "APPROVED" ? "bg-emerald-100 text-emerald-800" : ur.approval_status === "REJECTED" ? "bg-rose-100 text-rose-800" : "bg-amber-100 text-amber-800"}`}>
                    {ur.approval_status}
                  </span>
                  {ur.assigned_appointment_code && <p className="font-mono text-[10px] mt-1">Apt: {ur.assigned_appointment_code}</p>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Unified Hospital Appointments Table */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <div>
            <h3 className="text-base font-black text-slate-900">Hospital Appointments ({appointments.length})</h3>
            <p className="text-slate-500">Synchronized live with Patient Portal bookings &amp; Doctor Portal schedule</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && loadAppointments()} placeholder="Code, patient, token..." className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200" />
            </div>
            <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
              <option value="ALL">All Sources</option><option value="ONLINE">ONLINE</option><option value="OFFLINE">OFFLINE</option><option value="WALK_IN">WALK_IN</option><option value="URGENT">URGENT</option>
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
              <option value="ALL">All Statuses</option><option value="PENDING">PENDING</option><option value="CONFIRMED">CONFIRMED</option>
              <option value="WAITING">WAITING</option><option value="IN_CONSULTATION">IN_CONSULTATION</option><option value="COMPLETED">COMPLETED</option><option value="CANCELLED">CANCELLED</option>
            </select>
            <button type="button" onClick={loadAppointments} className="p-2 rounded-xl border border-slate-200"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-cyan-700" : ""}`} /></button>
          </div>
        </div>

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full min-w-[920px] text-left">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Code / Source</th><th className="px-4 py-2.5">Patient</th><th className="px-4 py-2.5">Doctor &amp; Dept</th><th className="px-4 py-2.5">Schedule &amp; Wait</th><th className="px-4 py-2.5">Status</th><th className="px-4 py-2.5">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={6} className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></td></tr>
              ) : appointments.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-2.5">
                    <span className="font-mono font-bold block">{a.appointment_code}</span>
                    <span className="px-2 py-0.5 rounded bg-cyan-50 text-cyan-800 text-[10px] font-black">{a.booking_source}</span>
                  </td>
                  <td className="px-4 py-2.5"><b>{a.patient_name}</b><p className="text-[11px] text-slate-500">{a.patient_code} · {a.patient_mobile}</p></td>
                  <td className="px-4 py-2.5"><b>Dr. {a.doctor_name}</b><p className="text-[11px] text-slate-500">{a.department}</p></td>
                  <td className="px-4 py-2.5"><span>{a.scheduled_label}</span><p className="text-[11px] text-slate-500">Token {a.token} · ~{a.estimated_wait_minutes}m</p></td>
                  <td className="px-4 py-2.5"><span className="px-2 py-0.5 rounded-full bg-slate-100 text-[10px] font-black">{a.status}</span></td>
                  <td className="px-4 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {a.status === "PENDING" && (
                        <button type="button" onClick={() => handleAction(a.id, "CONFIRM")} className="px-2 py-1 rounded-lg bg-emerald-600 text-white font-bold">Confirm</button>
                      )}
                      {a.status === "CONFIRMED" && (
                        <button type="button" onClick={() => handleAction(a.id, "MARK_ARRIVED")} className="px-2 py-1 rounded-lg bg-cyan-700 text-white font-bold">Check In</button>
                      )}
                      <button type="button" onClick={() => setSlipApt(a)} className="px-2 py-1 rounded-lg bg-slate-100 font-bold inline-flex items-center gap-1"><Printer className="w-3 h-3" /> Slip</button>
                      {!["COMPLETED", "CANCELLED", "REJECTED"].includes(a.status) && (
                        <>
                          <button type="button" onClick={() => { setRescheduleApt(a); setSelectedDoctorId(String(a.doctor_id || "")); }} className="px-2 py-1 rounded-lg border border-slate-200 font-bold">Reschedule</button>
                          <button type="button" onClick={() => handleAction(a.id, "CANCEL")} className="px-2 py-1 rounded-lg bg-rose-50 text-rose-700 font-bold">Cancel</button>
                          {a.booking_source === "ONLINE" && (
                            <button type="button" onClick={() => handleAction(a.id, "REJECT")} className="px-2 py-1 rounded-lg bg-rose-100 text-rose-900 font-bold">Reject</button>
                          )}
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Confirmation Slip Modal */}
      {slipApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <div className="flex justify-between items-center border-b pb-2">
              <h3 className="text-base font-black text-cyan-800">MedNexora Appointment Confirmation</h3>
              <button type="button" onClick={() => setSlipApt(null)} className="font-bold text-slate-500">Close</button>
            </div>
            <div className="rounded-2xl bg-slate-50 border p-4 space-y-1.5">
              <p><b>Hospital:</b> {slipApt.hospital_name}</p>
              <p><b>Appointment ID:</b> <span className="font-mono">{slipApt.appointment_code}</span> ({slipApt.booking_source})</p>
              <p><b>Queue Token:</b> <span className="text-base font-black text-cyan-800">{slipApt.token}</span></p>
              <p><b>Patient:</b> {slipApt.patient_name} ({slipApt.patient_code})</p>
              <p><b>Doctor:</b> Dr. {slipApt.doctor_name} · {slipApt.department}</p>
              <p><b>Scheduled:</b> {slipApt.scheduled_label}</p>
              <p><b>AI Estimated Wait:</b> ~{slipApt.estimated_wait_minutes} mins</p>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={() => window.print()} className="flex-1 py-2 rounded-xl bg-slate-900 text-white font-black inline-flex items-center justify-center gap-1.5">
                <Printer className="w-4 h-4" /> Print Confirmation
              </button>
              <button type="button" onClick={() => handleAction(slipApt.id, "SEND_CONFIRMATION")} className="flex-1 py-2 rounded-xl bg-cyan-700 text-white font-black">
                Notify Patient
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleApt && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={submitReschedule} className="bg-white rounded-3xl max-w-lg w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black">Reschedule {rescheduleApt.appointment_code}</h3>
            <label className="block font-bold">
              Target Date
              <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2" />
            </label>
            <div>
              <p className="font-bold mb-1">Select Available Replacement Slot (Dr. {activeDoc?.full_name || rescheduleApt.doctor_name})</p>
              <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto">
                {(activeDoc?.slots || []).filter((s: any) => s.status === "AVAILABLE").map((s: any) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setReschedSlotId(s.id)}
                    className={`px-3 py-1.5 rounded-xl border font-bold ${reschedSlotId === s.id ? "bg-cyan-700 text-white border-cyan-700" : "bg-white"}`}
                  >
                    {s.start_time}
                  </button>
                ))}
              </div>
            </div>
            <input value={reschedReason} onChange={(e) => setReschedReason(e.target.value)} placeholder="Reschedule reason" className="w-full rounded-xl border px-3 py-2" />
            <div className="flex gap-2">
              <button type="button" onClick={() => setRescheduleApt(null)} className="flex-1 py-2 rounded-xl border font-bold">Cancel</button>
              <button type="submit" disabled={!reschedSlotId} className="flex-1 py-2 rounded-xl bg-cyan-700 text-white font-black disabled:opacity-50">Confirm Reschedule</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
