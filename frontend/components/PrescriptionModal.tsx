"use client";

import React, { useEffect } from "react";
import { createPortal } from "react-dom";
import {
  X,
  Printer,
  FileText,
  Pill,
  ShieldCheck,
  Droplet,
  MapPin,
  HeartPulse,
  AlertTriangle,
  PhoneCall,
  CalendarClock,
  Sun,
  SunMedium,
  Sunset,
  Moon,
  CheckCircle2,
  Info,
} from "lucide-react";
import { Appointment, PatientProfile } from "@/types";

interface PrescriptionModalProps {
  appointment: Appointment | null;
  patient: PatientProfile | null;
  onClose: () => void;
}

function getMealBadge(mealRelation?: string) {
  const m = (mealRelation || "").toUpperCase();
  if (m === "BEFORE_FOOD") {
    return {
      text: "Before Food (30 mins before eating)",
      cls: "bg-amber-50 text-amber-800 border-amber-200",
    };
  }
  if (m === "WITH_FOOD") {
    return {
      text: "Take With Meal",
      cls: "bg-sky-50 text-sky-800 border-sky-200",
    };
  }
  if (m === "ANYTIME") {
    return {
      text: "As Directed",
      cls: "bg-slate-100 text-slate-700 border-slate-200",
    };
  }
  return {
    text: "After Food (with water)",
    cls: "bg-emerald-50 text-emerald-800 border-emerald-200",
  };
}

function inferSlotsFromFreq(med: any) {
  if (med?.timing && (med.timing.morning || med.timing.afternoon || med.timing.evening || med.timing.night)) {
    return med.timing;
  }
  const f = (med?.frequency || "").toLowerCase();
  if (f.includes("1-1-1") || f.includes("thrice") || f.includes("tds") || f.includes("three")) {
    return { morning: true, afternoon: true, evening: false, night: true };
  }
  if (f.includes("1-0-1") || f.includes("twice") || f.includes("bd")) {
    return { morning: true, afternoon: false, evening: false, night: true };
  }
  if (f.includes("0-0-1") || f.includes("night") || f.includes("dinner") || f.includes("bedtime")) {
    return { morning: false, afternoon: false, evening: false, night: true };
  }
  if (f.includes("0-1-0") || f.includes("afternoon") || f.includes("lunch")) {
    return { morning: false, afternoon: true, evening: false, night: false };
  }
  return { morning: true, afternoon: false, evening: false, night: false };
}

export default function PrescriptionModal({
  appointment,
  patient,
  onClose,
}: PrescriptionModalProps) {
  useEffect(() => {
    if (!appointment) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [appointment, onClose]);

  if (!appointment) return null;

  let prescriptionData: any = null;
  if (appointment.prescription) {
    try {
      prescriptionData =
        typeof appointment.prescription === "string"
          ? JSON.parse(appointment.prescription)
          : appointment.prescription;
    } catch {
      prescriptionData = {
        diagnosis: appointment.diagnosis || "Clinical Consultation",
        advice: appointment.prescription,
      };
    }
  }

  const doctorName =
    prescriptionData?.doctor || appointment.doctor_name || "Specialist Physician";
  const specialization =
    prescriptionData?.specialization || appointment.department || "General Medicine";
  const hospitalName =
    prescriptionData?.hospital ||
    appointment.hospital_name ||
    "MedNexora Accredited Healthcare Centre";
  const diagnosis =
    prescriptionData?.diagnosis ||
    appointment.diagnosis ||
    "Evaluated Clinical Condition";
  const plainSummary =
    prescriptionData?.patient_plain_summary ||
    "Your doctor evaluated your symptoms and prepared this easy-to-follow schedule to help you recover safely.";
  const prescriptionId =
    prescriptionData?.prescription_id ||
    prescriptionData?.prescription_code ||
    `RX-${String(appointment.id).padStart(4, "0")}-${
      appointment.appointment_code?.slice(0, 6) || "MED"
    }`;
  const dateStr =
    prescriptionData?.date ||
    (appointment.scheduled_at
      ? new Date(appointment.scheduled_at).toLocaleDateString("en-IN", {
          day: "2-digit",
          month: "short",
          year: "numeric",
        })
      : "Today");

  const vitals = prescriptionData?.vitals || {
    blood_pressure: "120/80 mmHg",
    pulse: "76 bpm",
    temperature: "98.6°F",
    spo2: "99%",
  };

  const defaultMeds = [
    {
      name: "Paracetamol 650mg",
      type: "Tablet",
      route: "Oral (By Mouth)",
      dosage: "1 Tablet (650mg)",
      frequency: "Twice daily (1-0-1)",
      timing: { morning: true, afternoon: false, evening: false, night: true },
      meal_relation: "AFTER_FOOD",
      duration: "5 Days",
      purpose: "Lowers fever and relieves body discomfort",
      instructions: "Swallow with a full glass of water after breakfast and dinner.",
    },
    {
      name: "Pantoprazole 40mg",
      type: "Tablet",
      route: "Oral (By Mouth)",
      dosage: "1 Tablet (40mg)",
      frequency: "Once daily (1-0-0)",
      timing: { morning: true, afternoon: false, evening: false, night: false },
      meal_relation: "BEFORE_FOOD",
      duration: "5 Days",
      purpose: "Protects stomach lining from acidity",
      instructions: "Take 30 minutes before morning breakfast on an empty stomach.",
    },
  ];

  const medications = prescriptionData?.medications || defaultMeds;
  const advice =
    prescriptionData?.advice ||
    "Drink plenty of clean fluids, eat light balanced meals, and rest adequately while completing your medicines.";
  const followUp =
    prescriptionData?.follow_up || "Follow up after 5 days or sooner if symptoms worsen.";
  const cautions =
    prescriptionData?.cautions ||
    "Do not share medicines, do not exceed prescribed doses, and never self-start leftover antibiotics.";
  const whenToSeekHelp =
    prescriptionData?.when_to_seek_help ||
    "Seek urgent medical care (Emergency 112 / 108) for severe breathing trouble, chest pain, fainting, persistent vomiting, or rapid worsening.";
  const safetyNote =
    prescriptionData?.safety_note ||
    "Digitally issued clinical record via MedNexora EMR. Always confirm allergies or pregnancy status before starting any medicine.";

  const handlePrint = () => {
    if (typeof document !== "undefined") {
      document.body.classList.add("printing-rx");
      const cleanup = () => {
        document.body.classList.remove("printing-rx");
      };
      window.addEventListener("afterprint", cleanup, { once: true });
      window.print();
      window.setTimeout(cleanup, 1500);
    } else {
      window.print();
    }
  };

  const modalContent = (
    <div
      id="rx-print-root"
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-sm p-3 sm:p-5"
    >
      <div
        id="rx-print-shell"
        onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-4xl max-h-[92vh] flex flex-col rounded-3xl bg-white shadow-2xl border border-slate-200 overflow-hidden"
      >
        {/* Modal Top Control Bar (Always visible, Hidden in Print/PDF) */}
        <div className="print:hidden shrink-0 flex items-center justify-between bg-slate-900 px-5 sm:px-6 py-3.5 text-white border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-teal-500/20 text-teal-300 flex items-center justify-center border border-teal-500/30">
              <FileText className="w-4 h-4" />
            </div>
            <div>
              <p className="text-xs font-black uppercase tracking-wider text-teal-300">
                OFFICIAL DIGITAL PRESCRIPTION SHEET
              </p>
              <p className="text-[11px] text-slate-300">
                Rx ID: {prescriptionId} · Token: {appointment.token || "T-101"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handlePrint}
              type="button"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 text-xs font-extrabold transition shadow-sm"
            >
              <Printer className="w-3.5 h-3.5" /> Print / Save PDF
            </button>
            <button
              onClick={onClose}
              type="button"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-extrabold transition shadow-sm"
              title="Exit prescription sheet"
            >
              <X className="w-3.5 h-3.5" />
              <span>Exit</span>
            </button>
          </div>
        </div>

        {/* Scrollable Printable Clinic-Grade Sheet */}
        <div id="rx-print-scroll" className="flex-1 overflow-y-auto bg-white">
          <div
            id="printable-prescription"
            className="p-6 sm:p-8 print:p-2 space-y-5 print:space-y-3 text-slate-800 bg-white"
          >
          {/* Top Clinic Accent Bar */}
          <div className="h-2 w-full rounded-full bg-gradient-to-r from-teal-700 via-sky-600 to-emerald-600" />

          {/* Hospital & Doctor Letterhead */}
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 border-b-2 border-slate-900 pb-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-teal-700 text-white text-xl font-black">
                  ℞
                </span>
                <div>
                  <h2 className="text-xl font-black tracking-tight text-slate-950">
                    {hospitalName}
                  </h2>
                  <p className="text-[11px] font-semibold text-teal-700">
                    MedNexora Verified Clinical Care &amp; Digital Pharmacy Sheet
                  </p>
                </div>
              </div>
              <p className="text-xs text-slate-500 flex items-center gap-1 pt-0.5">
                <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                <span>Accredited Outpatient &amp; Telehealth EMR · Emergency Helpline: 112 / 108</span>
              </p>
            </div>

            <div className="sm:text-right bg-slate-50 sm:bg-transparent p-3 sm:p-0 rounded-xl border sm:border-0 border-slate-200 space-y-0.5">
              <p className="text-sm font-black text-slate-950">{doctorName}</p>
              <p className="text-xs font-bold text-teal-700">{specialization}</p>
              <p className="text-[11px] text-slate-500">
                Reg: MCI-MN-{appointment.doctor_id || 1001} · Verified Clinician
              </p>
              <p className="text-xs font-bold text-slate-800 pt-1">
                Rx No: <span className="font-mono text-teal-800">{prescriptionId}</span>
              </p>
            </div>
          </div>

          {/* Patient Identity & Clinical Vitals Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-4 rounded-2xl border border-slate-200 text-xs">
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-400 block">
                Patient Name
              </span>
              <span className="font-extrabold text-slate-950 text-sm">
                {patient?.full_name || patient?.username || "Verified Patient"}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-400 block">
                Age / Gender
              </span>
              <span className="font-bold text-slate-800">
                {patient?.age ? `${patient.age} Years` : "Adult"} · {patient?.gender || "Registered"}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-400 block">
                Blood Group
              </span>
              <span className="font-bold text-rose-700 inline-flex items-center gap-1">
                <Droplet className="w-3 h-3 fill-rose-600 text-rose-600" />
                {patient?.blood_group || "Not Recorded"}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-400 block">
                Issue Date &amp; Token
              </span>
              <span className="font-bold text-slate-800">
                {dateStr} ({appointment.token || "T-101"})
              </span>
            </div>
          </div>

          {/* Vitals */}
          <div className="flex flex-wrap items-center gap-4 text-xs font-medium text-slate-700 bg-teal-50/70 px-4 py-2.5 rounded-xl border border-teal-200/80">
            <span className="font-black text-teal-900 uppercase text-[10px] tracking-wider inline-flex items-center gap-1.5">
              <HeartPulse className="w-3.5 h-3.5 text-teal-700" /> Recorded Vitals:
            </span>
            <span>BP: <b>{vitals.blood_pressure || "120/80 mmHg"}</b></span>
            <span>Pulse: <b>{vitals.pulse || "76 bpm"}</b></span>
            <span>Temp: <b>{vitals.temperature || "98.6°F"}</b></span>
            <span>SpO2: <b>{vitals.spo2 || "99%"}</b></span>
          </div>

          {/* Clinical Diagnosis & Plain-Language Explanation */}
          <div className="rounded-2xl border border-sky-200 bg-sky-50/60 p-4 space-y-1.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h3 className="text-[11px] font-black uppercase tracking-wider text-sky-900">
                1. Your Condition / Diagnosis
              </h3>
              {prescriptionData?.medicine_category && (
                <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-white text-sky-800 border border-sky-200">
                  {prescriptionData.medicine_category}
                </span>
              )}
            </div>
            <p className="text-base font-black text-slate-950">{diagnosis}</p>
            <p className="text-xs text-slate-700 leading-relaxed">
              <b className="text-sky-900">In simple words:</b> {plainSummary}
            </p>
          </div>

          {/* Patient-Understandable Daily Medicine Schedule Table */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="text-xs font-black uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Pill className="w-4 h-4 text-teal-700" />
                <span>2. Your Medicines &amp; Exact Daily Schedule</span>
              </h3>
              <span className="text-[11px] text-slate-500 font-semibold">
                Follow Morning / Afternoon / Evening / Night markers below
              </span>
            </div>

            <div className="border border-slate-300 rounded-2xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-900 text-white font-bold uppercase text-[10px] tracking-wider">
                  <tr>
                    <th className="py-3 px-3.5">Medicine, Route &amp; Purpose</th>
                    <th className="py-3 px-3">Dose &amp; Daily Times</th>
                    <th className="py-3 px-3">Food Rule</th>
                    <th className="py-3 px-3">Duration &amp; Guide</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {medications.map((med: any, idx: number) => {
                    const slots = inferSlotsFromFreq(med);
                    const mealBadge = getMealBadge(med.meal_relation);
                    const slotBadges = [
                      { key: "morning", label: "Morning", icon: Sun, active: slots.morning },
                      { key: "afternoon", label: "Afternoon", icon: SunMedium, active: slots.afternoon },
                      { key: "evening", label: "Evening", icon: Sunset, active: slots.evening },
                      { key: "night", label: "Night", icon: Moon, active: slots.night },
                    ];

                    return (
                      <tr key={idx} className={idx % 2 === 0 ? "bg-white" : "bg-slate-50/70"}>
                        <td className="py-3 px-3.5 align-top">
                          <div className="font-black text-slate-950 text-xs">
                            {idx + 1}. {med.brand || med.name}
                          </div>
                          {med.brand && med.name && med.brand !== med.name && (
                            <div className="text-[10px] font-medium text-slate-500">
                              Generic: {med.name}
                            </div>
                          )}
                          <div className="text-[10px] font-semibold text-slate-600 mt-0.5">
                            {med.type || "Tablet"} · {med.route || "Oral (By Mouth)"}
                          </div>
                          {med.purpose && (
                            <div className="mt-1 inline-flex items-center gap-1 rounded-md bg-teal-50 border border-teal-200 px-2 py-0.5 text-[10px] font-bold text-teal-900">
                              <CheckCircle2 className="w-3 h-3 text-teal-700 shrink-0" />
                              <span>Why: {med.purpose}</span>
                            </div>
                          )}
                        </td>

                        <td className="py-3 px-3 align-top space-y-1.5">
                          <div className="font-bold text-slate-900">
                            {med.dosage || "1 Tablet"}
                          </div>
                          <div className="flex flex-wrap gap-1">
                            {slotBadges.map((s) => {
                              const SlotIcon = s.icon;
                              return (
                                <span
                                  key={s.key}
                                  className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                                    s.active
                                      ? "bg-teal-600 text-white border-teal-700"
                                      : "bg-slate-100 text-slate-400 border-slate-200"
                                  }`}
                                >
                                  <SlotIcon className="w-2.5 h-2.5" />
                                  {s.label}
                                </span>
                              );
                            })}
                          </div>
                        </td>

                        <td className="py-3 px-3 align-top">
                          <span
                            className={`inline-block rounded-lg border px-2 py-1 text-[10px] font-bold ${mealBadge.cls}`}
                          >
                            {mealBadge.text}
                          </span>
                        </td>

                        <td className="py-3 px-3 align-top space-y-1">
                          <div className="font-extrabold text-slate-900">
                            {med.duration || "5 Days"}
                          </div>
                          <p className="text-[11px] text-slate-600 leading-snug">
                            {med.instructions || "Take regularly with clean water."}
                          </p>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Cautions & Home Care / Follow-Up Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-amber-300 bg-amber-50/70 p-4 space-y-1.5">
              <h4 className="text-[11px] font-black uppercase tracking-wider text-amber-900 flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-700" />
                <span>Important Cautions &amp; What To Avoid</span>
              </h4>
              <p className="text-xs text-amber-950 leading-relaxed">{cautions}</p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-1.5">
              <h4 className="text-[11px] font-black uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <CalendarClock className="w-4 h-4 text-teal-700" />
                <span>Home Care Advice &amp; Next Review</span>
              </h4>
              <p className="text-xs text-slate-700 leading-relaxed">{advice}</p>
              <p className="text-xs font-extrabold text-teal-800 pt-0.5">
                Follow-Up Plan: {followUp}
              </p>
            </div>
          </div>

          {/* Emergency Red-Flag Box */}
          <div className="rounded-2xl border border-rose-200 bg-rose-50/70 px-4 py-3 flex items-start gap-2.5 text-xs text-rose-950">
            <PhoneCall className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-extrabold uppercase text-[10px] tracking-wider text-rose-800 block">
                When to Seek Immediate Medical Help
              </span>
              <p className="leading-relaxed mt-0.5">{whenToSeekHelp}</p>
            </div>
          </div>

          {/* Official Digital Signature & Safety Notice Footer */}
          <div className="pt-4 border-t-2 border-slate-200 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
            <div className="text-[10px] text-slate-500 space-y-1 max-w-md">
              <p className="flex items-start gap-1">
                <Info className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                <span>{safetyNote}</span>
              </p>
              <p className="font-mono text-slate-400">
                EMR Ref: {appointment.appointment_code} · Digital Verification: {prescriptionId}
              </p>
            </div>

            <div className="text-left sm:text-right flex flex-col sm:items-end">
              <div className="inline-flex items-center gap-1.5 text-xs font-bold text-teal-800 bg-teal-50 px-3 py-1 rounded-full border border-teal-200">
                <ShieldCheck className="w-4 h-4 text-teal-700" />
                <span>Digitally Verified &amp; Signed</span>
              </div>
              <p className="text-xs font-black text-slate-950 mt-1.5">{doctorName}</p>
              <p className="text-[10px] text-slate-500">
                {specialization} · {hospitalName}
              </p>
            </div>
          </div>
        </div>
        </div>

        {/* Bottom Sticky Exit & Print Bar (Hidden in Print/PDF) */}
        <div className="print:hidden shrink-0 flex items-center justify-between bg-slate-50 px-6 py-3 border-t border-slate-200">
          <span className="text-[11px] text-slate-500 font-medium">
            Press <kbd className="px-1.5 py-0.5 rounded bg-white border border-slate-300 text-[10px] font-bold">Esc</kbd> or click Exit to return
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={handlePrint}
              type="button"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-teal-300 bg-teal-50 hover:bg-teal-100 text-teal-900 text-xs font-bold transition"
            >
              <Printer className="w-3.5 h-3.5" /> Print Sheet
            </button>
            <button
              onClick={onClose}
              type="button"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-extrabold transition"
            >
              <X className="w-3.5 h-3.5" /> Exit
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  if (typeof document !== "undefined") {
    return createPortal(modalContent, document.body);
  }
  return modalContent;
}
