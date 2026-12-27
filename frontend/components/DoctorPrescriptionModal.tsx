"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  X,
  Plus,
  Trash2,
  Sparkles,
  FileText,
  Pill,
  UploadCloud,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  Search,
} from "lucide-react";
import { api } from "@/services/api";
import {
  DoctorAppointment,
  DoctorPrescriptionAssist,
  MedicationTiming,
} from "@/types";

interface MedicationDraft {
  name: string;
  brand: string;
  type: string;
  route: string;
  dosage: string;
  frequency: string;
  duration: string;
  meal_relation: "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD";
  timing: MedicationTiming;
  purpose: string;
  instructions: string;
}

interface DoctorPrescriptionModalProps {
  appointment: DoctorAppointment | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}

function emptyMed(): MedicationDraft {
  return {
    name: "",
    brand: "",
    type: "Tablet",
    route: "Oral (By Mouth)",
    dosage: "1 Tablet",
    frequency: "Twice daily (1-0-1)",
    duration: "5 Days",
    meal_relation: "AFTER_FOOD",
    timing: { morning: true, afternoon: false, evening: false, night: true },
    purpose: "",
    instructions: "",
  };
}

function computeFreqLabel(timing: MedicationTiming): string {
  const m = timing.morning ? 1 : 0;
  const a = timing.afternoon ? 1 : 0;
  const e = timing.evening ? 1 : 0;
  const n = timing.night ? 1 : 0;
  const count = m + a + e + n;
  const code = e ? `${m}-${a}-${e}-${n}` : `${m}-${a}-${n}`;
  if (count === 0) return "As directed";
  if (count === 1) return `Once daily (${code})`;
  if (count === 2) return `Twice daily (${code})`;
  if (count === 3) return `Thrice daily (${code})`;
  return `Four times daily (${code})`;
}

export default function DoctorPrescriptionModal({
  appointment,
  onClose,
  onSaved,
}: DoctorPrescriptionModalProps) {
  const [diagnosis, setDiagnosis] = useState("");
  const [plainSummary, setPlainSummary] = useState("");
  const [advice, setAdvice] = useState("");
  const [cautions, setCautions] = useState("");
  const [whenToSeekHelp, setWhenToSeekHelp] = useState("");
  const [followUpDate, setFollowUpDate] = useState("Review in 5 days or earlier if symptoms worsen");
  const [vitals, setVitals] = useState({
    blood_pressure: "120/80 mmHg",
    pulse: "76 bpm",
    temperature: "98.6°F",
    spo2: "99%",
  });
  const [medications, setMedications] = useState<MedicationDraft[]>([emptyMed()]);
  const [markCompleted, setMarkCompleted] = useState(true);

  const [assistQuery, setAssistQuery] = useState("");
  const [assistData, setAssistData] = useState<DoctorPrescriptionAssist | null>(null);
  const [loadingAssist, setLoadingAssist] = useState(false);

  const [scanningUpload, setScanningUpload] = useState(false);
  const [uploadedScanName, setUploadedScanName] = useState<string | null>(null);
  const scanFileRef = useRef<HTMLInputElement | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchAssist = useCallback(async (queryText: string, symptomsText?: string) => {
    if (!queryText.trim()) return;
    setLoadingAssist(true);
    try {
      const res = await api.getDoctorPrescriptionAssist(queryText.trim(), symptomsText);
      setAssistData(res);
    } catch {
      setAssistData(null);
    } finally {
      setLoadingAssist(false);
    }
  }, []);

  useEffect(() => {
    if (!appointment) return;
    setError(null);
    setUploadedScanName(null);

    let parsed: any = null;
    if (appointment.prescription) {
      try {
        parsed = JSON.parse(appointment.prescription);
      } catch {
        parsed = null;
      }
    }

    const initialSymptom = parsed?.diagnosis || appointment.diagnosis || appointment.symptoms || appointment.requirement || "Fever";
    setDiagnosis(parsed?.diagnosis || appointment.diagnosis || appointment.symptoms || "");
    setPlainSummary(parsed?.patient_plain_summary || "");
    setAdvice(
      parsed?.advice ||
        "Take prescribed medicines on time, stay hydrated with clean water, and monitor temperature/symptoms daily."
    );
    setCautions(parsed?.cautions || "");
    setWhenToSeekHelp(parsed?.when_to_seek_help || "");
    setFollowUpDate(parsed?.follow_up || "Review in 5–7 days or sooner if symptoms worsen");
    if (parsed?.vitals) {
      setVitals({
        blood_pressure: parsed.vitals.blood_pressure || "120/80 mmHg",
        pulse: parsed.vitals.pulse || "76 bpm",
        temperature: parsed.vitals.temperature || "98.6°F",
        spo2: parsed.vitals.spo2 || "99%",
      });
    }

    if (parsed?.medications && Array.isArray(parsed.medications) && parsed.medications.length > 0) {
      setMedications(
        parsed.medications.map((m: any) => ({
          name: m.brand || m.name || "",
          brand: m.brand || m.name || "",
          type: m.type || "Tablet",
          route: m.route || "Oral (By Mouth)",
          dosage: m.dosage || "1 Tablet",
          frequency: m.frequency || "Twice daily (1-0-1)",
          duration: m.duration || "5 Days",
          meal_relation: (m.meal_relation || "AFTER_FOOD") as "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD",
          timing: m.timing || { morning: true, afternoon: false, evening: false, night: true },
          purpose: m.purpose || "",
          instructions: m.instructions || "",
        }))
      );
    } else {
      setMedications([emptyMed()]);
    }

    setAssistQuery(initialSymptom);
    void fetchAssist(initialSymptom, appointment.symptoms || appointment.requirement);
  }, [appointment, fetchAssist]);

  const applyAssistStarters = () => {
    if (!assistData) return;
    if (!diagnosis.trim()) {
      setDiagnosis(assistData.health_issue);
    }
    if (!plainSummary.trim() && assistData.usual_treatment) {
      setPlainSummary(assistData.usual_treatment);
    }
    if (assistData.important_cautions) {
      setCautions(assistData.important_cautions);
    }
    if (assistData.when_to_seek_help) {
      setWhenToSeekHelp(assistData.when_to_seek_help);
    }
    if (assistData.starter_medications && assistData.starter_medications.length > 0) {
      setMedications(
        assistData.starter_medications.map((s) => ({
          name: s.name,
          brand: s.name,
          type: s.type || "Tablet",
          route: s.route || "Oral (By Mouth)",
          dosage: s.dosage || "1 Tablet",
          frequency: s.frequency || computeFreqLabel(s.timing || {}),
          duration: s.duration || "5 Days",
          meal_relation: (s.meal_relation || "AFTER_FOOD") as "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD",
          timing: s.timing || { morning: true, afternoon: false, evening: false, night: true },
          purpose: s.purpose || "",
          instructions: s.instructions || "",
        }))
      );
    }
  };

  const handleUploadPaperScan = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !appointment) return;
    setScanningUpload(true);
    setError(null);
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const res = await api.convertPrescription({
          image_data: reader.result as string,
          file_name: file.name,
          patient_name: appointment.patient_name,
        });
        setUploadedScanName(file.name);
        if (res.diagnosis) setDiagnosis(res.diagnosis);
        if (res.patient_plain_summary) setPlainSummary(res.patient_plain_summary);
        if (res.clinical_advice) setAdvice(res.clinical_advice);
        if (res.cautions) setCautions(res.cautions);
        if (res.when_to_seek_help) setWhenToSeekHelp(res.when_to_seek_help);
        if (res.follow_up) setFollowUpDate(res.follow_up);
        if (res.vitals) {
          setVitals((prev) => ({ ...prev, ...res.vitals }));
        }
        if (res.medications && res.medications.length > 0) {
          setMedications(
            res.medications.map((m) => ({
              name: m.brand || m.name,
              brand: m.brand || m.name,
              type: m.type || "Tablet",
              route: m.route || "Oral (By Mouth)",
              dosage: m.dosage || "1 Tablet",
              frequency: m.frequency || "Twice daily (1-0-1)",
              duration: m.duration || "5 Days",
              meal_relation: (m.meal_relation || "AFTER_FOOD") as "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD",
              timing: m.timing || { morning: true, afternoon: false, evening: false, night: true },
              purpose: m.purpose || "",
              instructions: m.instructions || "",
            }))
          );
        }
      } catch (err: any) {
        setError(err.message || "Could not extract data from scanned prescription file.");
      } finally {
        setScanningUpload(false);
      }
    };
    reader.readAsDataURL(file);
  };

  const updateMed = (index: number, patch: Partial<MedicationDraft>) => {
    setMedications((prev) =>
      prev.map((m, i) => {
        if (i !== index) return m;
        const next = { ...m, ...patch };
        if (patch.name !== undefined && patch.brand === undefined) {
          next.brand = patch.name;
        }
        if (patch.timing) {
          next.frequency = computeFreqLabel(patch.timing);
        }
        return next;
      })
    );
  };

  const toggleTimingSlot = (index: number, slot: keyof MedicationTiming) => {
    const current = medications[index]?.timing || {};
    const nextTiming = { ...current, [slot]: !current[slot] };
    updateMed(index, { timing: nextTiming });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!appointment) return;
    if (!diagnosis.trim()) {
      setError("Please enter a clinical diagnosis before issuing the digital prescription.");
      return;
    }

    const validMeds = medications.filter((m) => m.name.trim().length > 0);
    if (validMeds.length === 0) {
      setError("Please add at least one prescribed medicine or upload a prescription scan.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const res = await api.uploadDoctorPrescription(appointment.id, {
        diagnosis: diagnosis.trim(),
        patient_plain_summary: plainSummary.trim() || undefined,
        clinical_advice: advice.trim() || undefined,
        follow_up_date: followUpDate.trim() || undefined,
        cautions: cautions.trim() || undefined,
        when_to_seek_help: whenToSeekHelp.trim() || undefined,
        vitals,
        medications: validMeds,
        mark_completed: markCompleted,
        source: uploadedScanName ? "DOCTOR_PORTAL_SCANNED_UPLOAD" : "DOCTOR_PORTAL",
        uploaded_scan_name: uploadedScanName || undefined,
      });
      onSaved(res.message);
    } catch (err: any) {
      setError(err.message || "Failed to save digital prescription.");
    } finally {
      setSubmitting(false);
    }
  };

  if (!appointment) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl rounded-3xl bg-white shadow-2xl border border-slate-200 overflow-hidden my-6">
        {/* Hidden Paper Rx Scanner Input */}
        <input
          ref={scanFileRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={handleUploadPaperScan}
          className="hidden"
        />

        {/* Header */}
        <div className="bg-gradient-to-r from-emerald-900 via-teal-800 to-slate-900 px-6 py-4 text-white flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-emerald-400/20 border border-emerald-400/40 text-emerald-200 flex items-center justify-center">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-black uppercase tracking-widest text-emerald-300">
                  DIGITAL E-RX AUTHORING · DOCTOR TO PATIENT SYNC
                </span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-white/10 text-white">
                  Token {appointment.token || `T-${appointment.id}`}
                </span>
              </div>
              <h2 className="text-lg font-extrabold">
                Patient: {appointment.patient_name} ({appointment.appointment_code})
              </h2>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={scanningUpload}
              onClick={() => scanFileRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 hover:bg-white/25 border border-white/25 px-3 py-2 text-xs font-bold text-white transition"
            >
              {scanningUpload ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <UploadCloud className="w-3.5 h-3.5 text-emerald-300" />
              )}
              <span>{uploadedScanName ? `Loaded: ${uploadedScanName}` : "Upload / Scan Rx Image"}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-xl text-slate-300 hover:text-white hover:bg-white/10"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-6 max-h-[82vh] overflow-y-auto">
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-800 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          )}

          {/* Trained 433-Issue Medicine Clinical Guide */}
          <div className="rounded-2xl border border-teal-200 bg-teal-50/60 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-teal-900">
                <Sparkles className="w-4 h-4 text-teal-600" />
                <span className="text-xs font-black uppercase tracking-wider">
                  Trained 433-Issue Medicine Intelligence Reference
                </span>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={assistQuery}
                  onChange={(e) => setAssistQuery(e.target.value)}
                  placeholder="Lookup condition (e.g. Fever, Acid reflux)"
                  className="rounded-lg border border-teal-300 bg-white px-2.5 py-1 text-xs text-slate-800 w-56"
                />
                <button
                  type="button"
                  onClick={() => fetchAssist(assistQuery)}
                  className="inline-flex items-center gap-1 rounded-lg bg-teal-700 hover:bg-teal-800 px-2.5 py-1 text-xs font-bold text-white"
                >
                  <Search className="w-3 h-3" /> Lookup
                </button>
              </div>
            </div>

            {loadingAssist ? (
              <p className="text-xs text-teal-700 flex items-center gap-1.5">
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Matching clinical medicine guidance...
              </p>
            ) : assistData ? (
              <div className="bg-white rounded-xl border border-teal-200/80 p-3.5 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-extrabold text-slate-900">
                      #{assistData.issue_no} {assistData.health_issue}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 font-bold text-[10px]">
                      {assistData.medicine_category}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold text-[10px]">
                      {assistData.prescription_status}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={applyAssistStarters}
                    className="rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3 py-1.5 text-[11px] font-bold text-white transition"
                  >
                    Populate Clinician Template & Cautions
                  </button>
                </div>
                <p className="text-slate-600">
                  <b>Common approach:</b> {assistData.common_examples}
                </p>
                <p className="text-amber-800 bg-amber-50 rounded-lg px-2.5 py-1.5 border border-amber-200">
                  <b>Important Cautions:</b> {assistData.important_cautions} ·{" "}
                  <span className="text-slate-600">{assistData.dose_guidance}</span>
                </p>
              </div>
            ) : null}
          </div>

          {/* Diagnosis + Vitals */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="block text-xs font-bold text-slate-700">
                Clinical Diagnosis *
                <input
                  required
                  type="text"
                  value={diagnosis}
                  onChange={(e) => setDiagnosis(e.target.value)}
                  placeholder="e.g. Acute Upper Respiratory Infection & Fever"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-900 focus:ring-2 focus:ring-teal-500"
                />
              </label>
              <label className="block text-xs font-bold text-slate-700">
                Patient-Understandable Summary (&quot;What this means for you&quot;)
                <textarea
                  rows={2}
                  value={plainSummary}
                  onChange={(e) => setPlainSummary(e.target.value)}
                  placeholder="Simple explanation of diagnosis and expected recovery for the patient..."
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-800"
                />
              </label>
            </div>

            <div className="space-y-2">
              <span className="block text-xs font-bold text-slate-700">Recorded Vitals</span>
              <div className="grid grid-cols-2 gap-2.5 bg-slate-50 p-3 rounded-2xl border border-slate-200">
                <label className="text-[11px] font-semibold text-slate-600">
                  Blood Pressure
                  <input
                    type="text"
                    value={vitals.blood_pressure}
                    onChange={(e) => setVitals((v) => ({ ...v, blood_pressure: e.target.value }))}
                    className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </label>
                <label className="text-[11px] font-semibold text-slate-600">
                  Pulse Rate
                  <input
                    type="text"
                    value={vitals.pulse}
                    onChange={(e) => setVitals((v) => ({ ...v, pulse: e.target.value }))}
                    className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </label>
                <label className="text-[11px] font-semibold text-slate-600">
                  Temperature
                  <input
                    type="text"
                    value={vitals.temperature}
                    onChange={(e) => setVitals((v) => ({ ...v, temperature: e.target.value }))}
                    className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </label>
                <label className="text-[11px] font-semibold text-slate-600">
                  SpO2 Oxygen
                  <input
                    type="text"
                    value={vitals.spo2}
                    onChange={(e) => setVitals((v) => ({ ...v, spo2: e.target.value }))}
                    className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </label>
              </div>
            </div>
          </div>

          {/* Medications Builder */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
                <Pill className="w-4 h-4 text-teal-600" />
                <span>Prescribed Medicines ({medications.length})</span>
              </h3>
              <button
                type="button"
                onClick={() => setMedications((prev) => [...prev, emptyMed()])}
                className="inline-flex items-center gap-1 rounded-xl bg-slate-900 hover:bg-slate-800 px-3 py-1.5 text-xs font-bold text-white"
              >
                <Plus className="w-3.5 h-3.5" /> Add Medicine
              </button>
            </div>

            <div className="space-y-3">
              {medications.map((med, idx) => (
                <div
                  key={idx}
                  className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-black text-teal-800 uppercase tracking-wider">
                      Medicine #{idx + 1}
                    </span>
                    {medications.length > 1 && (
                      <button
                        type="button"
                        onClick={() =>
                          setMedications((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-rose-600 hover:text-rose-800 text-xs font-bold inline-flex items-center gap-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Remove
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                    <label className="text-[11px] font-semibold text-slate-600 lg:col-span-2">
                      Medicine Name &amp; Strength *
                      <input
                        required
                        type="text"
                        value={med.name}
                        onChange={(e) => updateMed(idx, { name: e.target.value })}
                        placeholder="e.g. Paracetamol 650mg (Dolo 650)"
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-bold text-slate-900"
                      />
                    </label>
                    <label className="text-[11px] font-semibold text-slate-600">
                      Form / Route
                      <select
                        value={med.type}
                        onChange={(e) =>
                          updateMed(idx, {
                            type: e.target.value,
                            route:
                              e.target.value === "Inhaler"
                                ? "Inhalation"
                                : e.target.value === "Eye Drops"
                                ? "Ophthalmic (Into Eye)"
                                : e.target.value === "Cream / Gel"
                                ? "Topical (External Skin)"
                                : "Oral (By Mouth)",
                          })
                        }
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      >
                        <option>Tablet</option>
                        <option>Capsule</option>
                        <option>Syrup</option>
                        <option>Inhaler</option>
                        <option>Eye Drops</option>
                        <option>Cream / Gel</option>
                        <option>Injection</option>
                        <option>Powder / Sachet</option>
                      </select>
                    </label>
                    <label className="text-[11px] font-semibold text-slate-600">
                      Dose Per Intake
                      <input
                        type="text"
                        value={med.dosage}
                        onChange={(e) => updateMed(idx, { dosage: e.target.value })}
                        placeholder="e.g. 1 Tablet"
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                    </label>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 items-end">
                    <div>
                      <span className="block text-[11px] font-semibold text-slate-600 mb-1">
                        Daily Schedule ({med.frequency})
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {(["morning", "afternoon", "evening", "night"] as const).map((slot) => (
                          <button
                            key={slot}
                            type="button"
                            onClick={() => toggleTimingSlot(idx, slot)}
                            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border transition ${
                              med.timing?.[slot]
                                ? "bg-teal-600 text-white border-teal-700"
                                : "bg-white text-slate-600 border-slate-300"
                            }`}
                          >
                            {slot.charAt(0).toUpperCase() + slot.slice(1)}
                          </button>
                        ))}
                      </div>
                    </div>

                    <label className="text-[11px] font-semibold text-slate-600">
                      Meal Timing
                      <select
                        value={med.meal_relation}
                        onChange={(e) =>
                          updateMed(idx, {
                            meal_relation: e.target.value as "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD",
                          })
                        }
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      >
                        <option value="AFTER_FOOD">After Food</option>
                        <option value="BEFORE_FOOD">Before Food (Empty Stomach)</option>
                        <option value="WITH_FOOD">With Food</option>
                      </select>
                    </label>

                    <label className="text-[11px] font-semibold text-slate-600">
                      Duration
                      <input
                        type="text"
                        value={med.duration}
                        onChange={(e) => updateMed(idx, { duration: e.target.value })}
                        placeholder="e.g. 5 Days"
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                    </label>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <label className="text-[11px] font-semibold text-slate-600">
                      Why Prescribed (Patient-Understandable Purpose)
                      <input
                        type="text"
                        value={med.purpose}
                        onChange={(e) => updateMed(idx, { purpose: e.target.value })}
                        placeholder="e.g. Reduces fever and throat discomfort"
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                    </label>
                    <label className="text-[11px] font-semibold text-slate-600">
                      Special Patient Instructions
                      <input
                        type="text"
                        value={med.instructions}
                        onChange={(e) => updateMed(idx, { instructions: e.target.value })}
                        placeholder="e.g. Swallow with warm water; do not skip doses"
                        className="mt-0.5 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                    </label>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Cautions, Advice & Follow-up */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <label className="text-xs font-bold text-slate-700">
              Home Care &amp; Dietary Advice
              <textarea
                rows={2}
                value={advice}
                onChange={(e) => setAdvice(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
              />
            </label>
            <label className="text-xs font-bold text-slate-700">
              Important Cautions / Avoid
              <textarea
                rows={2}
                value={cautions}
                onChange={(e) => setCautions(e.target.value)}
                placeholder="e.g. Do not combine paracetamol products; finish full course."
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
              />
            </label>
            <label className="text-xs font-bold text-slate-700">
              Follow-Up / Review Date
              <textarea
                rows={2}
                value={followUpDate}
                onChange={(e) => setFollowUpDate(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
              />
            </label>
          </div>

          {/* Footer Controls */}
          <div className="pt-4 border-t border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={markCompleted}
                onChange={(e) => setMarkCompleted(e.target.checked)}
                className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
              />
              <span>Complete consultation &amp; publish immediately to Patient Portal</span>
            </label>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2.5 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white text-xs font-extrabold shadow-lg shadow-emerald-600/20 disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Publishing to Patient e-Rx...</span>
                  </>
                ) : (
                  <>
                    <ShieldCheck className="w-4 h-4" />
                    <span>Sign &amp; Send Digital Prescription</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
