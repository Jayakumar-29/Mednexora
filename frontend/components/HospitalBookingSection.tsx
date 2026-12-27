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
  CreditCard,
  Smartphone,
  Landmark,
  Wallet,
  Banknote,
  ArrowLeft,
  Phone,
  Printer,
  RefreshCw,
} from "lucide-react";
import { Hospital, DoctorSummary, AppointmentSlot, Appointment, PatientProfile } from "@/types";
import { api } from "@/services/api";
import { getStoredUser } from "@/lib/auth";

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
  { id: "General Consultation", label: "Consultation", duration: "10 min", minutes: 10, desc: "First-time diagnosis or standard evaluation" },
  { id: "Follow-up", label: "Follow-up Visit", duration: "5 min", minutes: 5, desc: "Review of previous treatments or test results" },
  { id: "Detailed Consultation", label: "Detailed Specialist Review", duration: "15 min", minutes: 15, desc: "In-depth review of chronic or complex conditions" },
];

const ONLINE_METHODS = [
  { id: "UPI", label: "UPI (GPay / PhonePe / Paytm / BHIM)", icon: Smartphone, desc: "Instant zero-fee UPI app or VPA confirmation" },
  { id: "NET_BANKING", label: "Net Banking", icon: Landmark, desc: "SBI, HDFC, ICICI, Axis, Kotak & all major banks" },
  { id: "CARD", label: "Debit / Credit Card", icon: CreditCard, desc: "Visa, Mastercard, RuPay encrypted checkout" },
  { id: "WALLET", label: "Digital Wallets", icon: Wallet, desc: "Amazon Pay, Paytm & PhonePe Wallets" },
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
  // All hospitals (local DB + external resolved on selection) are bookable
  const allCandidateHospitals = hospitals;

  // Form selection states
  const [activeHospital, setActiveHospital] = useState<Hospital | null>(selectedHospital);
  const [hospitalSearchFilter, setHospitalSearchFilter] = useState<string>("");
  const [showAllHospitals, setShowAllHospitals] = useState<boolean>(false);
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

  // Checkout steps & Payment states
  const [bookingStep, setBookingStep] = useState<"SELECT" | "PAYMENT" | "CONFIRMED">("SELECT");
  const [loadingDoctors, setLoadingDoctors] = useState<boolean>(false);
  const [loadingSlots, setLoadingSlots] = useState<boolean>(false);
  const [bookingLoading, setBookingLoading] = useState<boolean>(false);
  const [slotsRefreshTrigger, setSlotsRefreshTrigger] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successBooking, setSuccessBooking] = useState<Appointment | null>(null);
  const [paymentMode, setPaymentMode] = useState<"ONLINE" | "PAY_AT_HOSPITAL">("ONLINE");
  const [onlineMethod, setOnlineMethod] = useState<"UPI" | "NET_BANKING" | "CARD" | "WALLET">("UPI");
  const [upiId, setUpiId] = useState<string>("patient@okaxis");
  const [selectedBank, setSelectedBank] = useState<string>("State Bank of India (SBI)");
  const [cardLast4, setCardLast4] = useState<string>("4242");
  const [paymentConfig, setPaymentConfig] = useState<any>(null);
  const [feeQuote, setFeeQuote] = useState<any>(null);
  const [patientProfile, setPatientProfile] = useState<PatientProfile | null>(null);
  const [storedUsername, setStoredUsername] = useState<string>("");

  useEffect(() => {
    api.getPaymentConfig().then(setPaymentConfig).catch(() => {});
    const u = getStoredUser();
    if (u?.username) setStoredUsername(u.username);
    api.getPatientProfile().then(setPatientProfile).catch(() => {});
  }, []);

  useEffect(() => {
    if (!activeHospital?.id || typeof activeHospital.id !== "number" || !selectedDoctor?.id) {
      setFeeQuote(null);
      return;
    }
    api.getPaymentQuote({
      hospital_id: Number(activeHospital.id),
      doctor_id: selectedDoctor.id,
      slot_id: selectedSlot?.id,
      appointment_type: appointmentType,
    })
      .then(setFeeQuote)
      .catch(() => setFeeQuote(null));
  }, [activeHospital?.id, selectedDoctor?.id, selectedSlot?.id, appointmentType]);

  // Sync selectedHospital when prop changes from parent (e.g. clicking "Book" on a card)
  useEffect(() => {
    if (selectedHospital) {
      setActiveHospital(selectedHospital);
      setSuccessBooking(null);
      setBookingStep("SELECT");
    } else if (allCandidateHospitals.length > 0 && !activeHospital) {
      setActiveHospital(allCandidateHospitals[0]);
    }
  }, [selectedHospital, allCandidateHospitals.length]);

  // Carry the latest clinical-search wording into the booking request.
  useEffect(() => {
    setSymptoms(initialSymptom);
  }, [initialSymptom]);

  // Fetch doctors whenever activeHospital or selectedDate changes
  useEffect(() => {
    if (!activeHospital?.id) {
      setDoctors([]);
      setSelectedDoctor(null);
      return;
    }
    if (typeof activeHospital.id !== "number") {
      setLoadingDoctors(true);
      api.ensureBookableHospital(activeHospital)
        .then((resolved) => {
          setActiveHospital(resolved);
          if (onSelectHospital) onSelectHospital(resolved);
        })
        .catch(() => setLoadingDoctors(false));
      return;
    }

    setLoadingDoctors(true);
    setErrorMsg(null);
    api.getHospitalDoctors(Number(activeHospital.id), undefined, selectedDate)
      .then((docs) => {
        setDoctors(docs);
        if (docs.length > 0) {
          if (selectedDoctor && docs.some((d) => d.id === selectedDoctor.id)) {
            const updatedDoc = docs.find((d) => d.id === selectedDoctor.id)!;
            setSelectedDoctor(updatedDoc);
          } else if (detectedSpecialty) {
            const match = docs.find(
              (d) =>
                d.specialization.toLowerCase().includes(detectedSpecialty.toLowerCase()) &&
                (d.remaining_slots || 0) > 0
            ) || docs.find((d) => d.specialization.toLowerCase().includes(detectedSpecialty.toLowerCase()));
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
  }, [activeHospital?.id, selectedDate, detectedSpecialty, doctorsRefreshTrigger]);

  // Fetch doctor-published slots whenever selectedDoctor, selectedDate, or appointmentType changes
  useEffect(() => {
    if (!selectedDoctor?.id) {
      setSlots([]);
      setSelectedSlot(null);
      return;
    }

    setLoadingSlots(true);
    setSelectedSlot(null);
    api.getDoctorSlots(selectedDoctor.id, selectedDate, appointmentType)
      .then((slotList) => {
        const availableSlots = (slotList || []).filter(
          (s) => s.status === "AVAILABLE" && (s.remaining_capacity === undefined || s.remaining_capacity > 0)
        );
        setSlots(slotList || []);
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
  }, [selectedDoctor?.id, selectedDate, appointmentType, slotsRefreshTrigger]);

  // Generate next 7 calendar dates
  const next7Days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i);
    const dateStr = d.toISOString().split("T")[0];
    const dayLabel = i === 0 ? "Today" : i === 1 ? "Tomorrow" : d.toLocaleDateString("en-US", { weekday: "short" });
    const formattedDate = d.toLocaleDateString("en-US", { day: "numeric", month: "short" });
    return { dateStr, dayLabel, formattedDate };
  });

  const handleHospitalChange = async (h: Hospital) => {
    setSuccessBooking(null);
    setBookingStep("SELECT");
    let resolved = h;
    if (typeof h.id !== "number" || h.source !== "mednexora") {
      try {
        resolved = await api.ensureBookableHospital(h);
      } catch {
        resolved = h;
      }
    }
    setActiveHospital(resolved);
    if (onSelectHospital) onSelectHospital(resolved);
  };

  const handleProceedToPayment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSlot || !selectedDoctor || !activeHospital) {
      setErrorMsg("Please select a hospital, doctor, and a doctor-published available slot first.");
      return;
    }
    setErrorMsg(null);
    setBookingStep("PAYMENT");
  };

  const handleCompletePaymentAndBook = async () => {
    if (!selectedSlot || !selectedDoctor || !activeHospital) {
      setErrorMsg("Please select a hospital, clinician, and available time slot.");
      return;
    }

    setBookingLoading(true);
    setErrorMsg(null);
    try {
      const paymentRef =
        onlineMethod === "UPI"
          ? upiId.trim() || "upi@verified"
          : onlineMethod === "NET_BANKING"
          ? selectedBank
          : onlineMethod === "CARD"
          ? `Card •••• ${cardLast4.slice(-4) || "4242"}`
          : "Digital Wallet";

      const useSandbox = paymentMode === "ONLINE" && !paymentConfig?.gateway_configured;

      const orderRes = await api.createPaymentOrder({
        hospital_id: Number(activeHospital.id),
        doctor_id: selectedDoctor.id,
        slot_id: selectedSlot.id,
        appointment_type: appointmentType,
        symptoms: symptoms.trim() || undefined,
        requirement: patientNotes.trim() ? `${symptoms.trim()} (Notes: ${patientNotes.trim()})` : symptoms.trim() || undefined,
        payment_mode: paymentMode,
        payment_method: paymentMode === "PAY_AT_HOSPITAL" ? "CASH_AT_HOSPITAL" : onlineMethod,
        use_sandbox: useSandbox,
      });

      let finalizedAptId = orderRes.appointment_id;
      let finalizedCode = orderRes.appointment_code;
      let finalizedToken = orderRes.queue_token;

      if (orderRes.requires_gateway_checkout) {
        if (orderRes.gateway === "MEDNEXORA_SANDBOX") {
          const settled = await api.completeSandboxPayment({
            order_code: orderRes.order_code,
            payment_method: onlineMethod,
            payment_reference: paymentRef,
          });
          finalizedAptId = settled.appointment_id;
          finalizedCode = settled.appointment_code;
          finalizedToken = settled.queue_token;
        } else {
          setErrorMsg(
            `Razorpay Order ${orderRes.gateway_order_id} created (₹${(orderRes.amount_paise / 100).toFixed(2)}). Complete gateway verification via /api/payments/verify or choose Offline (In Hospital).`
          );
          return;
        }
      }

      const myApts = await api.getMyAppointments();
      const bookedApt: Appointment =
        (myApts || []).find((a) => a.id === finalizedAptId) ||
        ({
          id: finalizedAptId,
          appointment_code: finalizedCode,
          patient_id: patientProfile?.id || 0,
          patient_name: patientProfile?.full_name || "Patient",
          patient_username: storedUsername || patientProfile?.username || "patient",
          hospital_id: Number(activeHospital.id),
          doctor_id: selectedDoctor.id,
          department: selectedDoctor.specialization,
          status: "CONFIRMED",
          scheduled_at: selectedSlot.starts_at,
          slot_start_time: selectedSlot.start_time,
          slot_end_time: selectedSlot.end_time,
          slot_duration_minutes: selectedSlot.duration_minutes,
          hospital_name: activeHospital.name,
          hospital_address: activeHospital.address,
          hospital_city: activeHospital.city,
          hospital_phone: activeHospital.phone,
          hospital_type: activeHospital.hospital_type,
          doctor_name: selectedDoctor.full_name,
          token: finalizedToken,
          estimated_wait_minutes: 10,
          payment_mode: paymentMode,
          payment_status: paymentMode === "ONLINE" ? "SUCCESSFUL" : "PENDING",
          payment_method: paymentMode === "ONLINE" ? onlineMethod : "CASH_AT_HOSPITAL",
          consultation_fee: feeQuote?.final_payable_amount ?? selectedDoctor.consultation_fee,
        } as Appointment);
      setSuccessBooking(bookedApt);
      setBookingStep("CONFIRMED");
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
      setBookingStep("SELECT");
      setSelectedSlot(null);
      setSlotsRefreshTrigger((prev) => prev + 1);
    } finally {
      setBookingLoading(false);
    }
  };

  // Keep activeHospital always visible at top of hospital selector pills
  const filteredHospitals = allCandidateHospitals.filter((h) =>
    !hospitalSearchFilter.trim()
      ? true
      : `${h.name} ${h.city || ""} ${h.area || ""} ${h.hospital_type || ""}`.toLowerCase().includes(hospitalSearchFilter.trim().toLowerCase())
  );
  const displayedHospitalChoices = (() => {
    const base = showAllHospitals ? filteredHospitals : filteredHospitals.slice(0, 6);
    if (activeHospital && !base.some((h) => String(h.id) === String(activeHospital.id))) {
      return [activeHospital, ...base];
    }
    return base;
  })();

  const selectedConsultMeta = CONSULTATION_TYPES.find((c) => c.id === appointmentType) || CONSULTATION_TYPES[0];
  const openSlotsCount = slots.filter((s) => s.status === "AVAILABLE" && (s.remaining_capacity === undefined || s.remaining_capacity > 0)).length;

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

      {/* Confirmed Digital Appointment Card (after Online or Offline payment) */}
      {successBooking && bookingStep === "CONFIRMED" && (
        <div className="mt-6 rounded-3xl border-2 border-emerald-400 bg-gradient-to-br from-emerald-50 via-teal-50/70 to-white p-6 text-slate-900 shadow-lg animate-in fade-in zoom-in-95 duration-300 relative z-10">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-emerald-200 pb-4">
            <div className="flex items-start gap-3.5">
              <div className="w-12 h-12 rounded-2xl bg-emerald-600 text-white flex items-center justify-center shrink-0 shadow-md">
                <CheckCircle2 className="w-7 h-7" />
              </div>
              <div>
                <span className="text-[11px] font-black uppercase tracking-wider text-emerald-700">
                  DIGITAL APPOINTMENT PASS · {successBooking.status}
                </span>
                <h3 className="text-lg font-black text-slate-900 mt-0.5">
                  Appointment Confirmed ({successBooking.appointment_code})
                </h3>
                <p className="text-xs text-slate-600 mt-0.5">
                  Daily sequential queue token generated. Present this Digital Card at reception / consultation desk.
                </p>
              </div>
            </div>
            <div className="px-4 py-2.5 rounded-2xl bg-slate-900 text-white text-center shadow-md">
              <span className="block text-[9px] font-black uppercase tracking-widest text-teal-300">DAILY TOKEN</span>
              <span className="text-2xl font-black tracking-tight">#{successBooking.token || "1"}</span>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="p-3.5 rounded-2xl bg-white border border-emerald-200">
              <p className="text-[10px] font-black uppercase text-slate-400">Patient (Login Credentials)</p>
              <p className="text-sm font-black text-slate-900 mt-0.5">
                {successBooking.patient_name || patientProfile?.full_name || "Patient"}
              </p>
              <p className="text-[11px] text-teal-700 font-semibold mt-0.5">
                @{successBooking.patient_username || storedUsername || "patient"}
              </p>
            </div>

            <div className="p-3.5 rounded-2xl bg-white border border-emerald-200">
              <p className="text-[10px] font-black uppercase text-slate-400">Hospital Details</p>
              <p className="text-xs font-extrabold text-slate-900 mt-0.5">{successBooking.hospital_name || activeHospital?.name}</p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                {successBooking.hospital_address || activeHospital?.address || activeHospital?.city}
              </p>
              {(successBooking.hospital_phone || activeHospital?.phone) && (
                <p className="text-[10px] text-slate-500 mt-0.5">{successBooking.hospital_phone || activeHospital?.phone}</p>
              )}
            </div>

            <div className="p-3.5 rounded-2xl bg-white border border-emerald-200">
              <p className="text-[10px] font-black uppercase text-slate-400">Doctor &amp; Exact Slot</p>
              <p className="text-xs font-extrabold text-slate-900 mt-0.5">{successBooking.doctor_name || selectedDoctor?.full_name}</p>
              <p className="text-[11px] font-bold text-sky-700 mt-0.5">
                {new Date(successBooking.scheduled_at).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" })} ·{" "}
                {successBooking.slot_start_time
                  ? `${successBooking.slot_start_time}${successBooking.slot_end_time ? ` – ${successBooking.slot_end_time}` : ""}`
                  : new Date(successBooking.scheduled_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </p>
              <p className="text-[10px] text-slate-500 mt-0.5">
                {successBooking.appointment_type || appointmentType} ({successBooking.slot_duration_minutes || selectedConsultMeta.minutes} min)
              </p>
            </div>

            <div className="p-3.5 rounded-2xl bg-white border border-emerald-200">
              <p className="text-[10px] font-black uppercase text-slate-400">Fee &amp; Payment Mode</p>
              <p className="text-sm font-black text-slate-900 mt-0.5">
                ₹{Number(successBooking.consultation_fee ?? feeQuote?.final_payable_amount ?? 0).toFixed(0)}
              </p>
              <p className="text-[11px] font-bold text-emerald-700 mt-0.5">
                {successBooking.payment_mode === "ONLINE"
                  ? `Paid Online (${successBooking.payment_method || onlineMethod})`
                  : "Offline · Pay at Receptionist"}
              </p>
              <p className="text-[10px] text-slate-500 mt-0.5">Status: {successBooking.payment_status || "PENDING"}</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <a
              href="#my-appointments"
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-md transition-all inline-flex items-center gap-1.5"
            >
              <Ticket className="w-3.5 h-3.5" />
              <span>View Digital Card in Appointments</span>
            </a>
            <button
              type="button"
              onClick={() => window.print()}
              className="px-4 py-2 rounded-xl bg-white border border-emerald-300 hover:bg-emerald-50 text-emerald-900 font-bold text-xs inline-flex items-center gap-1.5"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Print Digital Pass</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setSuccessBooking(null);
                setBookingStep("SELECT");
              }}
              className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-semibold text-xs transition-all"
            >
              Book Another Appointment
            </button>
          </div>
        </div>
      )}

      {/* Booking Selection Form (Steps 1 to 4) */}
      {bookingStep === "SELECT" && (
      <form onSubmit={handleProceedToPayment} className="mt-6 space-y-6 relative z-10">
        {errorMsg && (
          <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* Step 1: Hospital Selection */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <label className="block text-xs font-black uppercase tracking-wider text-slate-700">
              1. Select Hospital / Medical Centre ({allCandidateHospitals.length} available)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={hospitalSearchFilter}
                onChange={(e) => setHospitalSearchFilter(e.target.value)}
                placeholder="Filter hospitals..."
                className="rounded-xl border border-slate-200 px-3 py-1 text-xs"
              />
              {filteredHospitals.length > 6 && (
                <button
                  type="button"
                  onClick={() => setShowAllHospitals(!showAllHospitals)}
                  className="text-xs font-bold text-teal-700 hover:underline"
                >
                  {showAllHospitals ? "Show Top 6" : `Show All (${filteredHospitals.length})`}
                </button>
              )}
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {displayedHospitalChoices.map((h) => {
              const isSelected = String(activeHospital?.id) === String(h.id);
              return (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => handleHospitalChange(h)}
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
                      {h.area || h.city || h.address || "Medical Zone"}
                    </p>
                    <div className="mt-1 flex items-center gap-1.5 flex-wrap">
                      {h.hospital_type && (
                        <span className="text-[10px] font-semibold text-sky-800 bg-sky-50 px-1.5 py-0.2 rounded">
                          {h.hospital_type}
                        </span>
                      )}
                      {h.distance_km != null && (
                        <span className="text-[10px] font-semibold text-teal-800 bg-teal-100/80 px-1.5 py-0.2 rounded">
                          {h.distance_km.toFixed(1)} km
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          {activeHospital && (
            <div className="mt-3 rounded-2xl border border-teal-200 bg-teal-50/50 p-3.5 text-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
              <div>
                <span className="text-[10px] font-black uppercase text-teal-800 block">Hospital Address</span>
                <p className="font-semibold text-slate-800 mt-0.5">
                  {activeHospital.address}
                  {activeHospital.postal_code && !activeHospital.address?.includes(activeHospital.postal_code) ? ` - ${activeHospital.postal_code}` : ""}
                </p>
              </div>
              <div>
                <span className="text-[10px] font-black uppercase text-teal-800 block">Contact &amp; Emergency</span>
                <p className="font-semibold text-slate-800 mt-0.5">
                  {activeHospital.phone || "Available at desk"}
                  {activeHospital.emergency_phone ? ` · ER: ${activeHospital.emergency_phone}` : ""}
                </p>
              </div>
              <div>
                <span className="text-[10px] font-black uppercase text-teal-800 block">Hours &amp; Capacity</span>
                <p className="font-semibold text-slate-800 mt-0.5">
                  {activeHospital.working_hours || "24 Hours Open"}
                  {activeHospital.total_beds ? ` · ${activeHospital.total_beds} Beds` : ""}
                </p>
              </div>
              <div>
                <span className="text-[10px] font-black uppercase text-teal-800 block">Facilities &amp; Category</span>
                <p className="font-semibold text-slate-800 mt-0.5 truncate">
                  {[
                    activeHospital.hospital_type,
                    activeHospital.icu_available ? "ICU" : null,
                    activeHospital.pharmacy_available ? "Pharmacy" : null,
                    activeHospital.laboratory_available ? "Lab" : null,
                  ].filter(Boolean).join(" · ")}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Step 2: Clinician & Department Selection */}
        <div>
          <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
            2. Choose Specialist / Clinician
          </label>
          {loadingDoctors ? (
            <div className="py-6 text-center text-xs text-slate-500 flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
              <span>Fetching doctors and tier fees for {activeHospital?.name || "hospital"}...</span>
            </div>
          ) : doctors.length === 0 ? (
            <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs">
              No clinicians registered for this hospital at the moment. Please select another hospital above.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {doctors.map((doc) => {
                const isSelected = selectedDoctor?.id === doc.id;
                const docRating = Number(doc.rating ?? 0);
                const docReviews = Number(doc.review_count ?? 0);
                const hasReviews = docReviews > 0;
                const openCount = Number(doc.remaining_slots ?? 0);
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
                      <p className="text-[10px] text-slate-600 truncate mt-0.5">
                        {doc.qualification || "MBBS, MD"}
                        {doc.experience_years ? ` · ${doc.experience_years} yrs exp` : ""}
                      </p>
                      <p className="text-[10px] text-slate-500 truncate mt-0.5">
                        {doc.registration_number ? `Reg: ${doc.registration_number}` : ""}
                        {doc.languages ? `${doc.registration_number ? " · " : ""}${doc.languages}` : ""}
                      </p>
                      <div className="mt-1.5 flex items-center gap-1.5 flex-wrap">
                        <span className="text-[10px] font-black text-teal-900 bg-teal-50 border border-teal-200 px-1.5 py-0.2 rounded">
                          ₹{Number(doc.consultation_fee ?? 300).toFixed(0)} Fee
                        </span>
                        <span
                          className={`inline-block text-[10px] font-semibold px-1.5 py-0.2 rounded border ${
                            openCount > 0
                              ? "text-emerald-700 bg-emerald-50 border-emerald-200"
                              : "text-amber-800 bg-amber-50 border-amber-200"
                          }`}
                        >
                          {openCount > 0 ? `● ${openCount} Free Slots` : "Awaiting Doctor Slots"}
                        </span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Step 3: Consultation Type + Doctor-Published Date & Exact Free Slots */}
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
              3. Consultation Type (Slot Duration)
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {CONSULTATION_TYPES.map((type) => {
                const isSelected = appointmentType === type.id;
                return (
                  <button
                    key={type.id}
                    type="button"
                    onClick={() => setAppointmentType(type.id)}
                    className={`p-3 rounded-2xl border text-left flex items-center justify-between transition-all ${
                      isSelected
                        ? "border-teal-500 bg-teal-50/70 ring-2 ring-teal-500/20"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="pr-2">
                      <p className="text-xs font-bold text-slate-900">{type.label}</p>
                      <p className="text-[10px] text-slate-500 mt-0.5">{type.desc}</p>
                    </div>
                    <span className="text-[11px] font-black text-teal-800 bg-teal-100 px-2.5 py-1 rounded-lg shrink-0">
                      {type.duration}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between gap-2 mb-2">
              <label className="block text-xs font-black uppercase tracking-wider text-slate-700">
                4. Select Date &amp; Doctor-Published Free Time Slot ({selectedConsultMeta.duration})
              </label>
              <button
                type="button"
                onClick={() => setSlotsRefreshTrigger((prev) => prev + 1)}
                className="inline-flex items-center gap-1 text-[11px] font-bold text-teal-700 hover:underline"
              >
                <RefreshCw className="w-3 h-3" /> Refresh Doctor Slots
              </button>
            </div>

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

            {/* Available Doctor-Published Slots Grid */}
            <div className="mt-3">
              {loadingSlots ? (
                <div className="py-6 text-center text-xs text-slate-500 flex items-center justify-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
                  <span>Loading doctor&apos;s published free time &amp; {selectedConsultMeta.duration} slots...</span>
                </div>
              ) : openSlotsCount === 0 ? (
                <div className="p-4 rounded-2xl bg-amber-50/90 border border-amber-200 text-amber-950 text-xs text-center space-y-1">
                  <p className="font-bold">No free slots published by {selectedDoctor?.full_name || "this doctor"} for {selectedDate}.</p>
                  <p className="text-[11px] text-amber-800">
                    MedNexora uses doctor-input free time only (no predefined slots). Doctors set their exact free hours and consultation time in{" "}
                    <a href="/doctor/login" className="underline font-bold">Doctor Portal → Availability &amp; Schedule</a>.
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2">
                  {slots.map((slot) => {
                    const isSelected = selectedSlot?.id === slot.id;
                    const isBooked = slot.status === "BOOKED" || (slot.remaining_capacity != null && slot.remaining_capacity <= 0);
                    const startFormatted = new Date(slot.starts_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    });
                    const endDt = new Date(new Date(slot.starts_at).getTime() + (slot.duration_minutes || selectedConsultMeta.minutes) * 60000);
                    const endFormatted = endDt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
                    return (
                      <button
                        key={slot.id}
                        type="button"
                        disabled={isBooked}
                        suppressHydrationWarning
                        onClick={() => !isBooked && setSelectedSlot(slot)}
                        className={`py-2.5 px-2.5 rounded-xl border text-center transition-all ${
                          isBooked
                            ? "bg-slate-100 border-slate-200 text-slate-400 cursor-not-allowed opacity-60"
                            : isSelected
                            ? "bg-teal-500 text-slate-950 border-teal-500 font-extrabold shadow-sm"
                            : "bg-white border-slate-200 text-slate-800 hover:border-teal-300 hover:bg-teal-50/40 text-xs font-semibold"
                        }`}
                      >
                        <span suppressHydrationWarning className="block text-[11px] font-extrabold">
                          {startFormatted} – {endFormatted}
                        </span>
                        <span className="block text-[9px] font-bold opacity-80 mt-0.5">
                          {isBooked ? "Booked" : `${slot.duration_minutes || selectedConsultMeta.minutes} min · Available`}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Step 5: Symptoms and Special Requirements */}
        <div>
          <label className="block text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
            5. Problem / Symptoms Faced &amp; Special Requirements
          </label>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <textarea
              rows={2}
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
              className="w-full rounded-2xl border border-slate-200 p-3 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500"
            />
          </div>
        </div>

        {/* Proceed to Payment Options Bar */}
        <div className="rounded-2xl bg-gradient-to-r from-slate-900 to-sky-950 p-5 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-lg shadow-slate-900/10">
          <div>
            <p className="text-[10px] font-black uppercase tracking-wider text-teal-300">
              READY FOR PAYMENT STEP
            </p>
            <p className="text-sm font-extrabold text-white mt-0.5 flex items-center gap-2 flex-wrap">
              <span>
                {activeHospital?.name || "Select Hospital"} · {selectedDoctor?.full_name || "Select Doctor"}
              </span>
              {feeQuote && (
                <span className="px-2.5 py-0.5 rounded-full bg-teal-500/20 border border-teal-400/40 text-teal-200 text-xs font-black">
                  Fee: ₹{Number(feeQuote.final_payable_amount).toFixed(0)}
                </span>
              )}
            </p>
            <p className="text-xs text-slate-300 mt-0.5">
              {selectedSlot ? (
                <>
                  Date: <b className="text-teal-200">{selectedDate}</b> ·{" "}
                  <b className="text-teal-200">
                    {new Date(selectedSlot.starts_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </b>{" "}
                  ({selectedConsultMeta.duration} · {selectedConsultMeta.label})
                </>
              ) : (
                "Select an available doctor-published slot above to continue"
              )}
            </p>
          </div>

          <button
            type="submit"
            disabled={!selectedSlot || !selectedDoctor || !activeHospital}
            className="py-3.5 px-7 rounded-2xl bg-teal-500 hover:bg-teal-400 disabled:opacity-50 text-slate-950 font-black text-sm tracking-wide shadow-lg shadow-teal-500/30 transition-all flex items-center justify-center gap-2 shrink-0"
          >
            <span>Continue to Payment Options</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </form>
      )}

      {/* Step 5B: Payment Options Screen (Option 1: Online Payment Methods vs Option 2: Offline In Hospital) */}
      {bookingStep === "PAYMENT" && selectedSlot && selectedDoctor && activeHospital && (
        <div className="mt-6 space-y-5 relative z-10 animate-in fade-in duration-200">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setBookingStep("SELECT")}
              className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-600 hover:text-slate-900"
            >
              <ArrowLeft className="w-4 h-4" /> Back to Slot Selection
            </button>
            <span className="text-xs font-black uppercase tracking-wider text-teal-800 bg-teal-50 px-3 py-1 rounded-full border border-teal-200">
              {feeQuote?.hospital_tier || activeHospital.hospital_type || "Hospital Tier Pricing"}
            </span>
          </div>

          {errorMsg && (
            <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {/* Fee Order Breakdown */}
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <span className="text-[10px] font-bold uppercase text-slate-400 block">Hospital Tier Fee</span>
              <b className="text-base font-black text-slate-900">₹{feeQuote?.consultation_fee ?? selectedDoctor.consultation_fee ?? 300}</b>
            </div>
            <div>
              <span className="text-[10px] font-bold uppercase text-slate-400 block">Extra Fee / Service Charge</span>
              <b className="text-sm font-bold text-emerald-700">₹{feeQuote?.service_charge ?? 0} (No Extra Fee)</b>
            </div>
            <div>
              <span className="text-[10px] font-bold uppercase text-slate-400 block">GST / Tax ({feeQuote?.tax_percent ?? 0}%)</span>
              <b className="text-sm font-bold text-slate-800">₹{feeQuote?.tax_amount ?? 0}</b>
            </div>
            <div className="bg-teal-50 border border-teal-200 rounded-xl p-2">
              <span className="text-[10px] font-black uppercase text-teal-800 block">Total Payable</span>
              <b className="text-lg font-black text-emerald-700">₹{Number(feeQuote?.final_payable_amount ?? selectedDoctor.consultation_fee ?? 300).toFixed(0)}</b>
            </div>
          </div>

          {/* 2 Main Payment Options */}
          <div>
            <p className="text-xs font-black uppercase tracking-wider text-slate-700 mb-2">
              Choose Payment Option (Online or Offline at Receptionist)
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <button
                type="button"
                onClick={() => setPaymentMode("ONLINE")}
                className={`p-4 rounded-2xl border-2 text-left transition-all flex items-start gap-3 ${
                  paymentMode === "ONLINE"
                    ? "border-sky-600 bg-sky-50/80 shadow-md"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="w-10 h-10 rounded-xl bg-sky-600 text-white flex items-center justify-center shrink-0">
                  <CreditCard className="w-5 h-5" />
                </div>
                <div>
                  <span className="text-[10px] font-black uppercase text-sky-700">Option 1</span>
                  <b className="text-sm text-slate-900 block">Online Payment</b>
                  <span className="text-[11px] text-slate-500 mt-0.5 block">
                    Pay via UPI, Net Banking, Debit/Credit Card, or Wallet. Automatically books appointment &amp; generates Token Number.
                  </span>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setPaymentMode("PAY_AT_HOSPITAL")}
                className={`p-4 rounded-2xl border-2 text-left transition-all flex items-start gap-3 ${
                  paymentMode === "PAY_AT_HOSPITAL"
                    ? "border-teal-600 bg-teal-50/80 shadow-md"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="w-10 h-10 rounded-xl bg-teal-600 text-white flex items-center justify-center shrink-0">
                  <Banknote className="w-5 h-5" />
                </div>
                <div>
                  <span className="text-[10px] font-black uppercase text-teal-700">Option 2</span>
                  <b className="text-sm text-slate-900 block">Offline (In Hospital) — Pay at Receptionist</b>
                  <span className="text-[11px] text-slate-500 mt-0.5 block">
                    Confirm appointment &amp; generate Token Number now; pay ₹{Number(feeQuote?.final_payable_amount ?? 300).toFixed(0)} at hospital reception counter.
                  </span>
                </div>
              </button>
            </div>
          </div>

          {/* Option 1 Sub-Options: UPI, Net Banking, Card, Wallets */}
          {paymentMode === "ONLINE" && (
            <div className="rounded-2xl border border-sky-200 bg-sky-50/40 p-4 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <span className="text-xs font-black uppercase text-sky-900">Select Online Payment Method</span>
                <span className="text-[10px] font-bold text-slate-500">
                  {paymentConfig?.gateway_configured ? "Razorpay Live Checkout" : "MedNexora Interactive Test Gateway"}
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
                {ONLINE_METHODS.map((m) => {
                  const Icon = m.icon;
                  const active = onlineMethod === m.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setOnlineMethod(m.id as any)}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        active ? "border-sky-600 bg-white ring-2 ring-sky-500/20" : "border-slate-200 bg-white/80 hover:bg-white"
                      }`}
                    >
                      <Icon className={`w-4 h-4 mb-1.5 ${active ? "text-sky-600" : "text-slate-500"}`} />
                      <b className="block text-slate-900 text-[11px]">{m.label}</b>
                      <span className="text-[10px] text-slate-500 block mt-0.5">{m.desc}</span>
                    </button>
                  );
                })}
              </div>

              {/* Method Input Form */}
              <div className="bg-white rounded-xl border border-slate-200 p-3.5 text-xs">
                {onlineMethod === "UPI" && (
                  <label className="block font-bold text-slate-700">
                    Enter UPI ID / VPA (Google Pay, PhonePe, Paytm, BHIM)
                    <input
                      type="text"
                      value={upiId}
                      onChange={(e) => setUpiId(e.target.value)}
                      placeholder="yourname@okaxis"
                      className="mt-1.5 w-full sm:w-80 rounded-xl border border-slate-300 px-3 py-2 font-semibold"
                    />
                  </label>
                )}
                {onlineMethod === "NET_BANKING" && (
                  <label className="block font-bold text-slate-700">
                    Choose Bank for Net Banking
                    <select
                      value={selectedBank}
                      onChange={(e) => setSelectedBank(e.target.value)}
                      className="mt-1.5 w-full sm:w-80 rounded-xl border border-slate-300 px-3 py-2 bg-white font-semibold"
                    >
                      <option>State Bank of India (SBI)</option>
                      <option>HDFC Bank</option>
                      <option>ICICI Bank</option>
                      <option>Axis Bank</option>
                      <option>Kotak Mahindra Bank</option>
                      <option>Canara Bank</option>
                    </select>
                  </label>
                )}
                {onlineMethod === "CARD" && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <label className="font-bold text-slate-700">
                      Card Last 4 Digits (Test)
                      <input
                        type="text"
                        maxLength={4}
                        value={cardLast4}
                        onChange={(e) => setCardLast4(e.target.value.replace(/\D/g, ""))}
                        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-1.5"
                      />
                    </label>
                    <label className="font-bold text-slate-700">
                      Expiry
                      <input type="text" defaultValue="12/29" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-1.5" />
                    </label>
                    <label className="font-bold text-slate-700">
                      Card Type
                      <input type="text" readOnly value="RuPay / Visa / Mastercard" className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-slate-500" />
                    </label>
                  </div>
                )}
                {onlineMethod === "WALLET" && (
                  <p className="text-slate-700 font-semibold">
                    Proceeding with linked Wallet checkout (Paytm / Amazon Pay / PhonePe Wallet).
                  </p>
                )}
              </div>
            </div>
          )}

          {/* Final Confirm Payment & Generate Token Button */}
          <div className="rounded-2xl bg-slate-900 p-5 text-white flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="text-xs">
              <p className="text-teal-300 font-black uppercase text-[10px]">FINAL STEP · CONFIRM &amp; GENERATE DAILY TOKEN</p>
              <p className="font-bold text-sm mt-0.5">
                {activeHospital.name} · {selectedDoctor.full_name}
              </p>
              <p className="text-slate-300 mt-0.5">
                {selectedDate} · {selectedSlot.start_time || new Date(selectedSlot.starts_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} ·{" "}
                {paymentMode === "ONLINE" ? `Online (${onlineMethod})` : "Offline at Hospital Receptionist"} · ₹{Number(feeQuote?.final_payable_amount ?? selectedDoctor.consultation_fee ?? 300).toFixed(0)}
              </p>
            </div>
            <button
              type="button"
              disabled={bookingLoading}
              onClick={handleCompletePaymentAndBook}
              className="py-3.5 px-7 rounded-2xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-black text-sm shadow-lg flex items-center gap-2 shrink-0"
            >
              {bookingLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Processing &amp; Generating Token...</span>
                </>
              ) : paymentMode === "ONLINE" ? (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Complete Online Payment (₹{Number(feeQuote?.final_payable_amount ?? selectedDoctor.consultation_fee ?? 300).toFixed(0)})</span>
                </>
              ) : (
                <>
                  <Ticket className="w-4 h-4" />
                  <span>Confirm Offline Booking &amp; Get Token</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
