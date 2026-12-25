"use client";

import React, { useState, useEffect } from "react";
import {
  Calendar,
  Clock,
  Building2,
  Stethoscope,
  Ticket,
  CheckCircle2,
  AlertCircle,
  Loader2,
  User,
  Activity,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  ChevronRight,
  MapPin,
  Star,
} from "lucide-react";
import { Hospital, DoctorSummary, AppointmentSlot, Appointment } from "@/types";
import { api } from "@/services/api";

interface HospitalBookingSectionProps {
  hospitals: Hospital[];
  selectedHospital: Hospital | null;
  onSelectHospital: (hospital: Hospital | null) => void;
  onAppointmentBooked?: (appointment: Appointment) => void;
  initialSymptom?: string;
  detectedSpecialty?: string | null;
  doctorsRefreshTrigger?: number;
}

const CONSULTATION_TYPES = [
  { id: "General Consultation", label: "General Consultation", duration: "20 min", desc: "First-time diagnosis or standard evaluation" },
  { id: "Follow-up", label: "Follow-up Visit", duration: "10 min", desc: "Review of previous treatments or test results" },
  { id: "Detailed Consultation", label: "Detailed Specialist Review", duration: "30 min", desc: "In-depth review of chronic or complex conditions" },
];

export default function HospitalBookingSection({
  hospitals,
  selectedHospital,
  onSelectHospital,
  onAppointmentBooked,
  initialSymptom = "",
  detectedSpecialty = null,
  doctorsRefreshTrigger = 0,
}: HospitalBookingSectionProps) {
  // Only hospitals that are bookable in MedNexora
  const bookableHospitals = hospitals.filter(
    (h) =>
      h.appointment_enabled === true &&
      typeof h.id === "number" &&
      h.source === "mednexora" &&
      h.verified_by_mednexora === true &&
      h.verification_status === "VERIFIED"
  );

  // Form selection states
  const [activeHospital, setActiveHospital] = useState<Hospital | null>(selectedHospital);
  const [doctors, setDoctors] = useState<DoctorSummary[]>([]);
  const [selectedDoctor, setSelectedDoctor] = useState<DoctorSummary | null>(null);
  const [selectedDate, setSelectedDate] = useState<string>(() => {
    const today = new Date();
    return today.toISOString().split("T")[0];
  });
  const [slots, setSlots] = useState<AppointmentSlot[]>([]);
  const [selectedSlot, setSelectedSlot] = useState<AppointmentSlot | null>(null);
  const [appointmentType, setAppointmentType] = useState<string>("General Consultation");
  const [symptoms, setSymptoms] = useState<string>(initialSymptom);
  const [patientNotes, setPatientNotes] = useState<string>("");

  // Loading & error states
  const [loadingDoctors, setLoadingDoctors] = useState<boolean>(false);
  const [loadingSlots, setLoadingSlots] = useState<boolean>(false);
  const [bookingLoading, setBookingLoading] = useState<boolean>(false);
  const [slotsRefreshTrigger, setSlotsRefreshTrigger] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successBooking, setSuccessBooking] = useState<Appointment | null>(null);

  // Sync selectedHospital when prop changes from parent (e.g. clicking "Book" on a card)
  useEffect(() => {
    if (selectedHospital) {
      setActiveHospital(selectedHospital);
      setSuccessBooking(null);
    } else if (bookableHospitals.length > 0 && !activeHospital) {
      setActiveHospital(bookableHospitals[0]);
    }
  }, [selectedHospital, bookableHospitals.length]);

  // Carry the latest clinical-search wording into the booking request. The user
  // can still refine it in the symptoms field before confirmation.
  useEffect(() => {
    setSymptoms(initialSymptom);
  }, [initialSymptom]);

  // Fetch doctors whenever activeHospital changes
  useEffect(() => {
    if (!activeHospital?.id) {
      setDoctors([]);
      setSelectedDoctor(null);
      return;
    }

    setLoadingDoctors(true);
    setErrorMsg(null);
    api.getHospitalDoctors(Number(activeHospital.id))
      .then((docs) => {
        setDoctors(docs);
        if (docs.length > 0) {
          // If a specialty was detected, try selecting a matching doctor first
          if (detectedSpecialty) {
            const match = docs.find((d) =>
              d.specialization.toLowerCase().includes(detectedSpecialty.toLowerCase())
            );
            setSelectedDoctor(match || docs[0]);
          } else {
            setSelectedDoctor(docs[0]);
          }
        } else {
          setSelectedDoctor(null);
        }
      })
      .catch((err) => {
        console.warn("Could not fetch hospital doctors:", err);
        setDoctors([]);
        setSelectedDoctor(null);
      })
      .finally(() => setLoadingDoctors(false));
  }, [activeHospital?.id, detectedSpecialty, doctorsRefreshTrigger]);

  // Fetch slots whenever selectedDoctor or selectedDate changes
  useEffect(() => {
    if (!selectedDoctor?.id) {
      setSlots([]);
      setSelectedSlot(null);
      return;
    }

    setLoadingSlots(true);
    setSelectedSlot(null);
    api.getDoctorSlots(selectedDoctor.id, selectedDate)
      .then((slotList) => {
        const availableSlots = (slotList || []).filter(
          (s) => s.status === "AVAILABLE" && (s.remaining_capacity === undefined || s.remaining_capacity > 0)
        );
        setSlots(availableSlots);
        if (availableSlots.length > 0) {
          setSelectedSlot(availableSlots[0]);
        }
      })
      .catch((err) => {
        console.warn("Could not fetch doctor slots:", err);
        setSlots([]);
        setSelectedSlot(null);
      })
      .finally(() => setLoadingSlots(false));
  }, [selectedDoctor?.id, selectedDate, slotsRefreshTrigger]);

  // Generate next 7 calendar dates
  const next7Days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i);
    const dateStr = d.toISOString().split("T")[0];
    const dayLabel = i === 0 ? "Today" : i === 1 ? "Tomorrow" : d.toLocaleDateString("en-US", { weekday: "short" });
    const formattedDate = d.toLocaleDateString("en-US", { day: "numeric", month: "short" });
    return { dateStr, dayLabel, formattedDate };
  });

  const handleHospitalChange = (hospitalId: number | string) => {
    const found = bookableHospitals.find((h) => String(h.id) === String(hospitalId)) || null;
    setActiveHospital(found);
    if (onSelectHospital) onSelectHospital(found);
    setSuccessBooking(null);
  };

  const handleConfirmBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSlot || !selectedDoctor || !activeHospital) {
      setErrorMsg("Please select a hospital, clinician, and available time slot.");
      return;
    }

    setBookingLoading(true);
    setErrorMsg(null);
    try {
      const payload = {
        hospital_id: Number(activeHospital.id),
        doctor_id: selectedDoctor.id,
        slot_id: selectedSlot.id,
        department: selectedDoctor.specialization,
        appointment_type: appointmentType,
        symptoms: symptoms.trim() || undefined,
        requirement: patientNotes.trim() ? `${symptoms.trim()} (Notes: ${patientNotes.trim()})` : symptoms.trim() || undefined,
      };

      const bookedApt = await api.createAppointment(payload);
      setSuccessBooking(bookedApt);
      setSelectedSlot(null);
      setSlotsRefreshTrigger((prev) => prev + 1);
      if (onAppointmentBooked) {
        onAppointmentBooked(bookedApt);
      }
    } catch (err: any) {
      console.warn("Booking conflict/notice:", err.message);
      const isConflict = err.message && (err.message.includes("already been booked") || err.message.includes("reserved") || err.message.includes("no longer available"));
      setErrorMsg(
        isConflict
          ? "This slot was just claimed. We've refreshed the schedule — please pick an available slot below."
          : err.message || "Failed to confirm appointment. Please choose another slot."
      );
      setSelectedSlot(null);
      setSlotsRefreshTrigger((prev) => prev + 1);
    } finally {
      setBookingLoading(false);
    }
  };

  return (
    <section
      id="hospital-booking-section"
      className="scroll-mt-24 rounded-3xl border border-teal-200/90 bg-white p-6 sm:p-8 shadow-xl shadow-teal-950/5 relative overflow-hidden"
    >
      {/* Decorative top aura */}
      <div className="absolute top-0 right-0 w-80 h-80 bg-gradient-to-br from-teal-100/50 via-sky-100/30 to-transparent rounded-full blur-3xl pointer-events-none" />

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-5 relative z-10">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-1.5 rounded-lg bg-teal-100 text-teal-800">
              <Calendar className="w-4 h-4" />
            </span>
            <span className="text-xs font-black uppercase tracking-wider text-teal-700">
              MEDNEXORA APPOINTMENT SCHEDULER
            </span>
          </div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900 mt-1">
            Book Hospital Appointment & Slot
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Select medical centre, verified clinician, time slot, and confirm with dynamic queue assignment.
          </p>
        </div>

        {activeHospital && (
          <div className="flex items-center gap-2 bg-teal-50 border border-teal-200/80 px-3.5 py-1.5 rounded-2xl">
            <Building2 className="w-4 h-4 text-teal-700 shrink-0" />
            <div className="text-left">
              <p className="text-[10px] font-bold text-teal-700 uppercase">Selected Hospital</p>
              <p className="text-xs font-extrabold text-slate-900 truncate max-w-[200px]">
                {activeHospital.name}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Success Booking Banner */}
      {successBooking && (
        <div className="mt-6 p-6 rounded-3xl bg-emerald-50 border-2 border-emerald-400 text-emerald-950 animate-in fade-in zoom-in-95 duration-300">
          <div className="flex items-start gap-4">
            <div className="w-12 h-12 rounded-2xl bg-emerald-600 text-white flex items-center justify-center shrink-0 shadow-lg shadow-emerald-600/30">
              <CheckCircle2 className="w-7 h-7" />
            </div>
            <div className="flex-1">
              <span className="text-[11px] font-black uppercase tracking-wider text-emerald-700">
                APPOINTMENT CONFIRMED & QUEUED
              </span>
              <h3 className="text-lg font-black text-slate-900 mt-0.5">
                Your consultation is officially scheduled!
              </h3>
              <p className="text-xs text-slate-600 mt-1">
                Your digital token has been registered in the hospital live queue. Estimated wait times and clinician pace will update automatically.
              </p>

              <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 rounded-xl bg-white border border-emerald-200">
                  <p className="text-[10px] text-slate-500 font-bold uppercase">Token Number</p>
                  <p className="text-base font-black text-emerald-700 mt-0.5">
                    {successBooking.token || "Assigned"}
                  </p>
                </div>
                <div className="p-3 rounded-xl bg-white border border-emerald-200">
                  <p className="text-[10px] text-slate-500 font-bold uppercase">Clinician</p>
                  <p className="text-xs font-extrabold text-slate-900 mt-0.5 truncate">
                    {successBooking.doctor_name || selectedDoctor?.full_name}
                  </p>
                </div>
                <div className="p-3 rounded-xl bg-white border border-emerald-200">
                  <p className="text-[10px] text-slate-500 font-bold uppercase">Date & Time</p>
                  <p className="text-xs font-extrabold text-slate-900 mt-0.5">
                    {new Date(successBooking.scheduled_at).toLocaleDateString([], { month: "short", day: "numeric" })}{" "}
                    {new Date(successBooking.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </p>
                </div>
                <div className="p-3 rounded-xl bg-white border border-emerald-200">
                  <p className="text-[10px] text-slate-500 font-bold uppercase">Estimated Wait</p>
                  <p className="text-xs font-extrabold text-sky-700 mt-0.5">
                    ~{successBooking.estimated_wait_minutes ?? 15} minutes
                  </p>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <a
                  href="#my-appointments"
                  className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-md transition-all inline-flex items-center gap-1.5"
                >
                  <Ticket className="w-3.5 h-3.5" />
                  <span>View in Queue Dashboard</span>
                </a>
                <button
                  type="button"
                  onClick={() => setSuccessBooking(null)}
                  className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-semibold text-xs transition-all"
                >
                  Book Another Appointment
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {bookableHospitals.length === 0 && !successBooking && (
        <div className="relative z-10 mt-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          No verified MedNexora provider with online appointment slots is available for this route yet. You can use the directory card to call or get directions, then confirm availability directly with the hospital.
        </div>
      )}

      {/* Booking Form */}
      <form onSubmit={handleConfirmBooking} className="mt-6 space-y-6 relative z-10">
        {errorMsg && (
          <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Step 1: Hospital Selection */}
        <div>
          <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
            1. Select Hospital / Medical Centre
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {bookableHospitals.slice(0, 6).map((h) => {
              const isSelected = activeHospital?.id === h.id;
              return (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => handleHospitalChange(h.id)}
                  className={`p-3.5 rounded-2xl text-left border transition-all flex items-start gap-3 ${
                    isSelected
                      ? "border-teal-500 bg-teal-50/70 shadow-md shadow-teal-500/10 ring-2 ring-teal-500/20"
                      : "border-slate-200 hover:border-slate-300 bg-white"
                  }`}
                >
                  <div
                    className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${
                      isSelected ? "bg-teal-500 text-slate-950 font-bold" : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    <Building2 className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-bold text-slate-900 truncate">{h.name}</p>
                    <p className="text-[11px] text-slate-500 truncate mt-0.5 flex items-center gap-1">
                      <MapPin className="w-3 h-3 text-slate-400 shrink-0" />
                      {h.area || h.address || "Medical Zone"}
                    </p>
                    {h.distance_km != null && (
                      <span className="inline-block mt-1 text-[10px] font-semibold text-teal-800 bg-teal-100/80 px-1.5 py-0.2 rounded">
                        {h.distance_km.toFixed(1)} km away
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Step 2: Clinician & Department Selection */}
        <div>
          <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
            2. Choose Specialist / Clinician
          </label>
          {loadingDoctors ? (
            <div className="py-6 text-center text-xs text-slate-500 flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
              <span>Fetching verified doctors for {activeHospital?.name || "hospital"}...</span>
            </div>
          ) : doctors.length === 0 ? (
            <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs">
              No bookable clinicians registered for this hospital at the moment. Please select another hospital above.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {doctors.map((doc) => {
                const isSelected = selectedDoctor?.id === doc.id;
                const docRating = Number(doc.rating ?? 0);
                const docReviews = Number(doc.review_count ?? 0);
                const hasReviews = docReviews > 0;
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => setSelectedDoctor(doc)}
                    className={`p-3.5 rounded-2xl text-left border transition-all flex items-start gap-3 ${
                      isSelected
                        ? "border-sky-500 bg-sky-50/80 shadow-md shadow-sky-500/15 ring-2 ring-sky-500/20"
                        : "border-slate-200 hover:border-sky-300 bg-white hover:shadow-xs"
                    }`}
                  >
                    <div
                      className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                        isSelected ? "bg-sky-600 text-white font-bold shadow-sm" : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      <Stethoscope className="w-5 h-5" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-xs font-extrabold text-slate-900 truncate">{doc.full_name}</p>
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[11px] font-black shrink-0 border ${
                            hasReviews
                              ? "bg-amber-50 text-amber-800 border-amber-200"
                              : "bg-slate-100 text-slate-600 border-slate-200"
                          }`}
                          title={
                            hasReviews
                              ? `${docRating.toFixed(1)} average from ${docReviews} completed consultation feedback(s)`
                              : "Starting at 0.0 until first post-consultation patient feedback"
                          }
                        >
                          <Star
                            className={`w-3 h-3 ${
                              hasReviews ? "fill-amber-400 text-amber-500" : "text-slate-400"
                            }`}
                          />
                          <span>{docRating.toFixed(1)}</span>
                        </span>
                      </div>
                      <p className="text-[11px] font-semibold text-sky-800 truncate mt-0.5">
                        {doc.specialization}
                      </p>
                      <div className="mt-1.5 flex items-center gap-2 flex-wrap">
                        <span className="inline-block text-[10px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.2 rounded">
                          ● Available
                        </span>
                        <span className="text-[10px] font-semibold text-slate-500">
                          {hasReviews
                            ? `${docReviews} patient review${docReviews > 1 ? "s" : ""}`
                            : "0 reviews"}
                        </span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Step 3: Date & Slot Selection */}
        <div>
          <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
            3. Select Appointment Date & Time Slot
          </label>

          {/* 7-Day Date Strip */}
          <div className="flex gap-2 overflow-x-auto pb-2 scrollbar-none">
            {next7Days.map(({ dateStr, dayLabel, formattedDate }) => {
              const isSelectedDate = selectedDate === dateStr;
              return (
                <button
                  key={dateStr}
                  type="button"
                  suppressHydrationWarning
                  onClick={() => setSelectedDate(dateStr)}
                  className={`px-4 py-2.5 rounded-2xl border text-center shrink-0 transition-all ${
                    isSelectedDate
                      ? "bg-slate-900 border-slate-900 text-white shadow-md shadow-slate-900/15"
                      : "bg-white border-slate-200 text-slate-700 hover:border-slate-300"
                  }`}
                >
                  <p suppressHydrationWarning className="text-[11px] font-semibold opacity-80">{dayLabel}</p>
                  <p suppressHydrationWarning className="text-xs font-black mt-0.5">{formattedDate}</p>
                </button>
              );
            })}
          </div>

          {/* Available Slots Grid */}
          <div className="mt-3">
            {loadingSlots ? (
              <div className="py-6 text-center text-xs text-slate-500 flex items-center justify-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
                <span>Checking doctor schedule and live queue slots...</span>
              </div>
            ) : slots.length === 0 ? (
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-slate-600 text-xs text-center">
                No open slots found for this date. Please pick another date from the strip above.
              </div>
            ) : (
              <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 gap-2">
                {slots.map((slot) => {
                  const isSelected = selectedSlot?.id === slot.id;
                  const isBooked = slot.status === "BOOKED" || (slot.remaining_capacity != null && slot.remaining_capacity <= 0);
                  const displayTime = new Date(slot.starts_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  });
                  return (
                    <button
                      key={slot.id}
                      type="button"
                      disabled={isBooked}
                      suppressHydrationWarning
                      onClick={() => !isBooked && setSelectedSlot(slot)}
                      className={`py-2 px-2.5 rounded-xl border text-center transition-all ${
                        isBooked
                          ? "bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed opacity-60"
                          : isSelected
                          ? "bg-teal-500 text-slate-950 border-teal-500 font-extrabold shadow-sm scale-102"
                          : "bg-white border-slate-200 text-slate-800 hover:border-teal-300 hover:bg-teal-50/40 text-xs font-semibold"
                      }`}
                    >
                      <span suppressHydrationWarning className="block text-xs">{displayTime}</span>
                      <span className="block text-[9px] font-bold opacity-75">
                        {isBooked ? "Booked" : slot.remaining_capacity != null ? `${slot.remaining_capacity} left` : "Available"}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Step 4: Consultation Type & Medical Requirements */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {/* Consultation Type */}
          <div>
            <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
              4. Consultation Type
            </label>
            <div className="space-y-2">
              {CONSULTATION_TYPES.map((type) => {
                const isSelected = appointmentType === type.id;
                return (
                  <label
                    key={type.id}
                    onClick={() => setAppointmentType(type.id)}
                    className={`p-3 rounded-2xl border flex items-center justify-between cursor-pointer transition-all ${
                      isSelected
                        ? "border-teal-500 bg-teal-50/60 ring-1 ring-teal-500/20"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div>
                      <p className="text-xs font-bold text-slate-900">{type.label}</p>
                      <p className="text-[10px] text-slate-500 mt-0.5">{type.desc}</p>
                    </div>
                    <span className="text-[11px] font-extrabold text-teal-800 bg-teal-100 px-2 py-0.5 rounded-md">
                      {type.duration}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Symptoms and Requirements */}
          <div>
            <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
              5. Problem / Symptoms Faced & Special Requirements
            </label>
            <textarea
              rows={3}
              value={symptoms}
              onChange={(e) => setSymptoms(e.target.value)}
              placeholder="e.g. Severe chest tightness, persistent dry cough, high fever since yesterday..."
              className="w-full rounded-2xl border border-slate-200 p-3 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500"
            />
            <input
              type="text"
              value={patientNotes}
              onChange={(e) => setPatientNotes(e.target.value)}
              placeholder="Any special assistance needed? (e.g. Wheelchair, elderly patient, language preference)"
              className="mt-2 w-full rounded-xl border border-slate-200 p-2.5 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500"
            />
          </div>
        </div>

        {/* Step 5: Summary & Final Confirm Button */}
        <div className="rounded-2xl bg-gradient-to-r from-slate-900 to-sky-950 p-5 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-lg shadow-slate-900/10">
          <div>
            <p className="text-[10px] font-black uppercase tracking-wider text-teal-300">
              BOOKING SUMMARY REVIEW
            </p>
            <p className="text-sm font-extrabold text-white mt-0.5 flex items-center gap-2 flex-wrap">
              <span>
                {activeHospital?.name || "Select Hospital"} · {selectedDoctor?.full_name || "Select Doctor"}
              </span>
              {selectedDoctor && (
                <span className="inline-flex items-center gap-1 text-[11px] font-black px-2 py-0.5 rounded-full bg-amber-400/20 text-amber-200 border border-amber-300/30">
                  <Star className="w-3 h-3 fill-amber-300 text-amber-300" />
                  {Number(selectedDoctor.rating ?? 0).toFixed(1)} ({selectedDoctor.review_count ?? 0})
                </span>
              )}
            </p>
            <p className="text-xs text-slate-300 mt-0.5">
              {selectedSlot ? (
                <>
                  Date: <b className="text-teal-200">{selectedDate}</b> at{" "}
                  <b className="text-teal-200">
                    {new Date(selectedSlot.starts_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </b>{" "}
                  · {appointmentType}
                </>
              ) : (
                "Please select an available slot"
              )}
            </p>
          </div>

          <button
            type="submit"
            disabled={bookingLoading || !selectedSlot || !selectedDoctor || !activeHospital}
            className="py-3.5 px-7 rounded-2xl bg-teal-500 hover:bg-teal-400 disabled:opacity-50 text-slate-950 font-black text-sm tracking-wide shadow-lg shadow-teal-500/30 transition-all flex items-center justify-center gap-2 hover:scale-[1.02] active:scale-[0.98] shrink-0"
          >
            {bookingLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin text-slate-950" />
                <span>Assigning Token & Slot...</span>
              </>
            ) : (
              <>
                <CheckCircle2 className="w-4 h-4" />
                <span>Confirm Appointment</span>
              </>
            )}
          </button>
        </div>
      </form>
    </section>
  );
}
