"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  Pill,
  Printer,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "@/services/api";

interface DoctorPrescriptionsModuleProps {
  onOpenRxModal: (apt: any) => void;
  onSyncTrigger?: () => void;
}

export default function DoctorPrescriptionsModule({
  onOpenRxModal,
  onSyncTrigger,
}: DoctorPrescriptionsModuleProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<"ISSUED" | "PENDING" | "SAFETY" | "CATALOG">("ISSUED");
  const [notice, setNotice] = useState<string | null>(null);

  // Interactive Safety Validator state
  const [valPatientId, setValPatientId] = useState<string>("");
  const [valMedInput, setValMedInput] = useState("Paracetamol 650mg, Ibuprofen 400mg");
  const [valDosageInput, setValDosageInput] = useState("1 Tablet");
  const [valDurationInput, setValDurationInput] = useState("5 Days");
  const [safetyReport, setSafetyReport] = useState<any>(null);
  const [validating, setValidating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorPrescriptionsPortal(search || undefined);
      setData(res);
    } catch (err: any) {
      setNotice(err.message || "Failed to load prescriptions.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRenew = async (aptId: number) => {
    try {
      const res = await api.renewDoctorPrescription(aptId);
      setNotice(res.message);
      await load();
      if (onSyncTrigger) onSyncTrigger();
    } catch (err: any) {
      setNotice(err.message || "Prescription renewal failed.");
    }
  };

  const handleRunSafety = async (e: React.FormEvent) => {
    e.preventDefault();
    setValidating(true);
    try {
      const meds = valMedInput
        .split(",")
        .map((n) => n.trim())
        .filter(Boolean)
        .map((name) => ({ name, dosage: valDosageInput, duration: valDurationInput }));
      const res = await api.validateDoctorPrescriptionSafety({
        patient_id: valPatientId ? Number(valPatientId) : undefined,
        medications: meds,
      });
      setSafetyReport(res);
    } catch (err: any) {
      setNotice(err.message || "Safety validation error.");
    } finally {
      setValidating(false);
    }
  };

  const handlePrintRx = (rx: any) => {
    const win = window.open("", "_blank", "width=800,height=900");
    if (!win) return;
    const medsHtml = (rx.medications || [])
      .map(
        (m: any, i: number) =>
          `<tr><td>${i + 1}</td><td><b>${m.name}</b></td><td>${m.dosage || ""}</td><td>${m.frequency || ""}</td><td>${m.duration || ""}</td><td>${m.instructions || m.purpose || ""}</td></tr>`
      )
      .join("");
    win.document.write(`
      <html><head><title>${rx.prescription_id}</title>
      <style>body{font-family:Arial,sans-serif;padding:32px;color:#0f172a} h1{margin:0;color:#0f766e} table{width:100%;border-collapse:collapse;margin-top:16px} th,td{border:1px solid #cbd5e1;padding:8px;font-size:12px;text-align:left} th{background:#f1f5f9}</style>
      </head><body>
      <h1>MedNexora Verified Digital Prescription</h1>
      <p><b>Rx ID:</b> ${rx.prescription_id} &nbsp;|&nbsp; <b>Date:</b> ${rx.date}</p>
      <p><b>Patient:</b> ${rx.patient_name} &nbsp;|&nbsp; <b>Hospital:</b> ${rx.hospital_name}</p>
      <p><b>Diagnosis:</b> ${rx.diagnosis || "Clinical Evaluation"}</p>
      <table><thead><tr><th>#</th><th>Medicine</th><th>Dosage</th><th>Frequency</th><th>Duration</th><th>Instructions</th></tr></thead><tbody>${medsHtml}</tbody></table>
      <p style="margin-top:16px"><b>Advice:</b> ${rx.advice || "Follow prescribed regimen."}</p>
      <p><b>Follow-Up:</b> ${rx.follow_up || "As advised"}</p>
      <script>window.print();</script></body></html>
    `);
    win.document.close();
  };

  const issued = data?.issued || [];
  const pending = data?.pending || [];
  const catalog = data?.medicine_catalog || [];

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-bold text-teal-900 flex justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-black text-slate-900">Digital Prescription Management &amp; Clinical Safety</h2>
            <p className="text-xs text-slate-500">Issue e-Rx, validate allergies/drug interactions/duplicates/dosages, renew prescriptions, and export PDFs</p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search patient or diagnosis..."
                className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 text-xs"
              />
            </div>
            <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200 text-slate-600">
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-teal-600" : ""}`} />
            </button>
          </div>
        </div>

        <div className="flex gap-2 flex-wrap">
          {[
            { id: "ISSUED", label: `Issued Prescriptions (${issued.length})` },
            { id: "PENDING", label: `Pending e-Rx (${pending.length})` },
            { id: "SAFETY", label: "Allergy & Drug Interaction Checker" },
            { id: "CATALOG", label: `Medicine Reference (${catalog.length})` },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id as any)}
              className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border ${
                tab === t.id ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-700 border-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-teal-600" /></div>
        ) : tab === "ISSUED" ? (
          <div className="space-y-3">
            {issued.length === 0 ? (
              <p className="text-xs text-slate-500 py-6 text-center">No issued prescriptions match your search.</p>
            ) : (
              issued.map((rx: any) => (
                <div key={rx.appointment_id} className="rounded-2xl border border-slate-200 p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="px-2 py-0.5 rounded-lg bg-teal-600 text-white text-[10px] font-black mr-2">{rx.prescription_id}</span>
                      <b className="text-xs text-slate-900">{rx.patient_name}</b>
                      <span className="text-xs text-slate-500 ml-2">· {rx.diagnosis} · {rx.date}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onOpenRxModal({ id: rx.appointment_id, appointment_code: rx.appointment_code, patient_name: rx.patient_name, diagnosis: rx.diagnosis, prescription: rx.raw_prescription })}
                        className="px-3 py-1 rounded-xl bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-200 text-xs font-bold"
                      >
                        Edit / View
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRenew(rx.appointment_id)}
                        className="px-3 py-1 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-bold"
                      >
                        Renew Rx
                      </button>
                      <button
                        type="button"
                        onClick={() => handlePrintRx(rx)}
                        className="px-3 py-1 rounded-xl bg-slate-900 text-white text-xs font-bold inline-flex items-center gap-1"
                      >
                        <Printer className="w-3 h-3" /> Print / PDF
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(rx.medications || []).map((m: any, idx: number) => (
                      <span key={idx} className="px-2.5 py-1 rounded-xl bg-slate-50 border border-slate-200 text-[11px] font-semibold text-slate-800">
                        <Pill className="w-3 h-3 inline text-teal-600 mr-1" />
                        {m.name} · {m.dosage} · {m.frequency} · {m.duration}
                      </span>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        ) : tab === "PENDING" ? (
          <div className="space-y-2.5">
            {pending.length === 0 ? (
              <p className="text-xs text-slate-500 py-6 text-center">No pending consultations awaiting prescriptions.</p>
            ) : (
              pending.map((p: any) => (
                <div key={p.appointment_id} className="rounded-2xl border border-amber-200 bg-amber-50/40 p-4 flex items-center justify-between">
                  <div>
                    <b className="text-xs text-slate-900">{p.patient_name} ({p.appointment_code})</b>
                    <p className="text-[11px] text-slate-600">{p.scheduled_at} · {p.symptoms || p.department} · {p.status}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenRxModal({ id: p.appointment_id, appointment_code: p.appointment_code, patient_name: p.patient_name, symptoms: p.symptoms, diagnosis: p.diagnosis })}
                    className="px-3.5 py-1.5 rounded-xl bg-teal-600 text-white text-xs font-bold inline-flex items-center gap-1"
                  >
                    <FileText className="w-3.5 h-3.5" /> Create e-Rx
                  </button>
                </div>
              ))
            )}
          </div>
        ) : tab === "SAFETY" ? (
          <div className="space-y-4">
            <form onSubmit={handleRunSafety} className="rounded-2xl bg-slate-50 border border-slate-200 p-4 space-y-3">
              <p className="text-xs font-black text-slate-800">Pre-Sign Safety Screen: Allergies, Drug-Drug Interactions, Duplicate Therapy &amp; Dosage Bounds</p>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
                <input type="text" placeholder="Optional Patient ID" value={valPatientId} onChange={(e) => setValPatientId(e.target.value)} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
                <input required type="text" placeholder="Medicines (comma separated)" value={valMedInput} onChange={(e) => setValMedInput(e.target.value)} className="sm:col-span-2 rounded-xl border border-slate-300 bg-white px-3 py-2" />
                <input type="text" placeholder="Dosage (e.g. 1 Tablet)" value={valDosageInput} onChange={(e) => setValDosageInput(e.target.value)} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
              </div>
              <div className="flex justify-between items-center">
                <input type="text" placeholder="Duration" value={valDurationInput} onChange={(e) => setValDurationInput(e.target.value)} className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs" />
                <button type="submit" disabled={validating} className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold">
                  {validating ? "Checking..." : "Run Safety Check"}
                </button>
              </div>
            </form>
            {safetyReport && (
              <div className={`rounded-2xl border p-4 space-y-2 ${safetyReport.safe_to_sign ? "border-emerald-200 bg-emerald-50" : "border-rose-200 bg-rose-50"}`}>
                <div className="flex items-center gap-2 text-xs font-black">
                  {safetyReport.safe_to_sign ? <CheckCircle2 className="w-4 h-4 text-emerald-600" /> : <AlertTriangle className="w-4 h-4 text-rose-600" />}
                  <span>{safetyReport.safe_to_sign ? "No High/Critical Safety Conflicts Detected" : `${safetyReport.alert_count} Clinical Safety Alert(s) Detected`}</span>
                </div>
                {(safetyReport.alerts || []).map((a: any, i: number) => (
                  <div key={i} className="rounded-xl bg-white border border-slate-200 p-3 text-xs">
                    <span className="font-black text-rose-700">[{a.severity} · {a.type}] {a.title}</span>
                    <p className="text-slate-600 mt-0.5">{a.detail}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[420px] overflow-y-auto pr-1">
            {catalog.map((c: any, idx: number) => (
              <div key={idx} className="rounded-2xl border border-slate-200 p-3.5 space-y-1">
                <div className="flex justify-between items-center text-xs">
                  <b className="text-slate-900">{c.canonical_name}</b>
                  <span className="px-2 py-0.5 rounded bg-teal-50 text-teal-800 text-[10px] font-bold">{c.category}</span>
                </div>
                <p className="text-[11px] text-slate-600">Generic: {c.generic_name} · Route: {c.route} · Default: {c.default_dosage}, {c.default_frequency}</p>
                <p className="text-[11px] text-amber-800 font-semibold">Caution: {c.caution}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
