"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart2,
  BookmarkCheck,
  CheckCircle2,
  Download,
  FileSearch,
  FileText,
  GitCompare,
  Loader2,
  Share2,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/services/api";
import { DirectoryDoctor, MedicalReportItem, ReportParameter } from "@/types";

const REPORT_CATEGORIES = [
  "Blood Test",
  "Lipid & Cardiac",
  "Thyroid & Hormones",
  "Liver & Renal Function",
  "Imaging / X-Ray",
  "Discharge Summary",
  "Other Lab Report",
];

function RangeGauge({ param }: { param: ReportParameter }) {
  if (
    typeof param.measured_value !== "number" ||
    param.reference_low == null ||
    param.reference_high == null ||
    param.reference_high <= param.reference_low
  ) {
    return null;
  }
  const low = param.reference_low;
  const high = param.reference_high;
  const span = high - low;
  const minPlot = low - span * 0.35;
  const maxPlot = high + span * 0.35;
  const normStart = ((low - minPlot) / (maxPlot - minPlot)) * 100;
  const normWidth = ((high - low) / (maxPlot - minPlot)) * 100;
  const markerPos = Math.max(2, Math.min(98, ((param.measured_value - minPlot) / (maxPlot - minPlot)) * 100));
  const isOut =
    param.classification.includes("Above") || param.classification.includes("Below");

  return (
    <div className="mt-1.5 w-32 h-2 rounded-full bg-slate-200 relative overflow-visible">
      <div
        className="absolute top-0 bottom-0 bg-emerald-200 rounded-full"
        style={{ left: `${normStart}%`, width: `${normWidth}%` }}
      />
      <span
        className={`absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-full border-2 border-white shadow ${
          isOut ? "bg-rose-600" : "bg-emerald-600"
        }`}
        style={{ left: `${markerPos}%` }}
      />
    </div>
  );
}

export default function MedicalReportAnalyzerModule() {
  const [reports, setReports] = useState<MedicalReportItem[]>([]);
  const [stats, setStats] = useState<{
    total_reports: number;
    total_abnormal_values: number;
    categories: Record<string, number>;
  }>({
    total_reports: 0,
    total_abnormal_values: 0,
    categories: {},
  });
  const [selectedReport, setSelectedReport] = useState<MedicalReportItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [paramFilter, setParamFilter] = useState<"ALL" | "HIGHLIGHTED" | "NORMAL" | "UNDETERMINED">("ALL");

  // Upload state
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Blood Test");
  const [reportDate, setReportDate] = useState("");
  const [fileObj, setFileObj] = useState<{ name: string; mime: string; b64: string } | null>(null);
  const [pastedText, setPastedText] = useState("");

  // Historical Comparison state
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [comparison, setComparison] = useState<any | null>(null);

  // Doctor Sharing state
  const [doctors, setDoctors] = useState<DirectoryDoctor[]>([]);
  const [shareDocId, setShareDocId] = useState<string>("");

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const [repRes, docRes] = await Promise.all([
        api.getMedicalReports(),
        api.getDoctorsDirectory().catch(() => ({ doctors: [] })),
      ]);
      const list = repRes.reports || [];
      setReports(list);
      setStats({
        total_reports: repRes.total_reports || 0,
        total_abnormal_values: repRes.total_abnormal_values || 0,
        categories: repRes.categories || {},
      });
      setDoctors(docRes.doctors || []);
      setSelectedReport((prev) => {
        if (!list.length) return null;
        if (!prev) return list[0];
        return list.find((item: MedicalReportItem) => item.id === prev.id) || list[0];
      });
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to load medical reports.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (!title.trim()) setTitle(f.name.replace(/\.[^.]+$/, ""));
    const reader = new FileReader();
    reader.onload = () => {
      setFileObj({
        name: f.name,
        mime: f.type || "application/octet-stream",
        b64: String(reader.result || ""),
      });
    };
    reader.readAsDataURL(f);
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fileObj) {
      setErrorMsg("Please select a PDF, JPG, JPEG, or PNG medical report file.");
      return;
    }
    setUploading(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      const analyzed = await api.uploadMedicalReport({
        title: title.trim() || fileObj.name,
        category,
        report_date: reportDate || undefined,
        file_name: fileObj.name,
        file_mime: fileObj.mime,
        file_data_b64: fileObj.b64,
        pasted_text: pastedText.trim() || undefined,
      });
      setSelectedReport(analyzed);
      setParamFilter("ALL");
      setNotice(
        `Report saved to record database (${analyzed.report_code}) & analyzed: ${
          analyzed.analysis?.parameters?.length || 0
        } parameters checked, ${analyzed.analysis?.abnormal_count || 0} highlighted outside range.`
      );
      setTitle("");
      setFileObj(null);
      setPastedText("");
      await loadReports();
    } catch (err: any) {
      setErrorMsg(err.message || "Upload or OCR extraction failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleCompare = async () => {
    if (compareIds.length < 2) {
      setErrorMsg("Select at least 2 reports using the checkboxes to compare trends.");
      return;
    }
    setErrorMsg(null);
    try {
      const res = await api.compareMedicalReports(compareIds);
      setComparison(res);
    } catch (err: any) {
      setErrorMsg(err.message || "Comparison failed.");
    }
  };

  const handleDownloadOriginal = async (reportId: number, fileName: string) => {
    try {
      const detail = await api.getMedicalReportDetail(reportId);
      if (!detail.file_data_b64) return;
      const a = document.createElement("a");
      a.href = `data:${detail.file_mime};base64,${detail.file_data_b64}`;
      a.download = fileName;
      a.click();
    } catch (err: any) {
      setErrorMsg(err.message || "Download failed.");
    }
  };

  const handleShare = async () => {
    if (!selectedReport || !shareDocId) return;
    try {
      const res = await api.shareMedicalReportWithDoctor(selectedReport.id, Number(shareDocId));
      setNotice(`Shared report with ${res.shared_with_doctor}. Original & highlighted findings synced to Doctor Portal.`);
      void loadReports();
    } catch (err: any) {
      setErrorMsg(err.message || "Could not share report.");
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteMedicalReport(id);
      if (selectedReport?.id === id) setSelectedReport(null);
      setNotice("Report removed per patient request.");
      await loadReports();
    } catch (err: any) {
      setErrorMsg(err.message || "Delete failed.");
    }
  };

  const toggleCompare = (id: number) => {
    setCompareIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const badgeClass = (cls: string) => {
    if (cls.includes("Within")) return "bg-emerald-100 text-emerald-800 border-emerald-200";
    if (cls.includes("Above") || cls.includes("Below")) return "bg-rose-100 text-rose-800 border-rose-200";
    return "bg-slate-100 text-slate-700 border-slate-200";
  };

  const filteredParameters = useMemo(() => {
    const params = selectedReport?.analysis?.parameters || [];
    if (paramFilter === "ALL") return params;
    if (paramFilter === "HIGHLIGHTED") {
      return params.filter((p) => p.classification.includes("Above") || p.classification.includes("Below"));
    }
    if (paramFilter === "NORMAL") {
      return params.filter((p) => p.classification.includes("Within"));
    }
    return params.filter((p) => p.classification.includes("Unable"));
  }, [selectedReport, paramFilter]);

  const details = selectedReport?.analysis?.important_details;
  const highlights = selectedReport?.analysis?.highlighted_points || [];

  return (
    <div className="space-y-6 text-xs">
      {/* KPI Dashboard Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-[10px] font-black uppercase tracking-wider text-slate-400">Saved Medical Reports</p>
          <p className="text-2xl font-black text-slate-900 mt-1">{stats.total_reports}</p>
        </div>
        <div className="rounded-2xl border border-rose-200 bg-rose-50/40 p-4 shadow-xs">
          <p className="text-[10px] font-black uppercase tracking-wider text-rose-700">Highlighted Out-of-Range Values</p>
          <p className="text-2xl font-black text-rose-700 mt-1">{stats.total_abnormal_values}</p>
        </div>
        <div className="rounded-2xl border border-teal-200 bg-teal-50/40 p-4 shadow-xs">
          <p className="text-[10px] font-black uppercase tracking-wider text-teal-800">Report Categories Stored</p>
          <p className="text-2xl font-black text-teal-700 mt-1">{Object.keys(stats.categories).length}</p>
        </div>
      </div>

      <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-amber-950 font-semibold flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
        <span>
          Clinical Report Analyzer: Automatically saves uploaded report records, extracts biomarker details, highlights out-of-range values strictly against printed reference limits (never inventing ranges), and prepares doctor questions.
        </span>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-rose-800 font-bold">{errorMsg}</div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-emerald-800 font-bold flex items-center gap-2">
          <BookmarkCheck className="w-4 h-4 text-emerald-700 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {/* Upload Form */}
      <form onSubmit={handleUpload} className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
          <Upload className="w-4 h-4 text-sky-600" /> Upload &amp; Save Medical Report (PDF / JPG / PNG)
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Report Title (e.g. Complete Blood Count)"
            className="rounded-xl border border-slate-300 px-3 py-2"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 bg-white"
          >
            {REPORT_CATEGORIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <input
            type="date"
            value={reportDate}
            onChange={(e) => setReportDate(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2"
          />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <label className="rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-4 cursor-pointer hover:border-sky-400 text-center">
            <input
              type="file"
              accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
              onChange={handleFileChange}
              className="hidden"
            />
            <span className="font-bold text-slate-800 block">
              {fileObj ? `Selected: ${fileObj.name}` : "Click to choose PDF, JPG, JPEG, or PNG (Max 10 MB)"}
            </span>
            <span className="text-[11px] text-slate-500">Original report &amp; extracted details are saved permanently in your vault</span>
          </label>
          <textarea
            rows={2}
            value={pastedText}
            onChange={(e) => setPastedText(e.target.value)}
            placeholder="Optional: paste report lab lines (e.g. Hemoglobin: 10.2 g/dL 12.0-15.5) for low-contrast scans..."
            className="rounded-2xl border border-slate-300 p-3"
          />
        </div>
        <button
          type="submit"
          disabled={uploading}
          className="px-6 py-2.5 rounded-2xl bg-sky-600 hover:bg-sky-700 text-white font-black inline-flex items-center gap-2"
        >
          {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileSearch className="w-4 h-4" />}
          <span>{uploading ? "Saving Record & Highlighting Findings..." : "Upload, Save Record & Highlight Report"}</span>
        </button>
      </form>

      {/* Reports List + Structured Important Details & Highlights View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-4 rounded-3xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
            <h3 className="font-black text-sm text-slate-900">Saved Reports ({reports.length})</h3>
            <button
              type="button"
              onClick={handleCompare}
              disabled={compareIds.length < 2}
              className="px-3 py-1.5 rounded-xl bg-teal-600 disabled:opacity-40 text-white font-bold inline-flex items-center gap-1"
            >
              <GitCompare className="w-3.5 h-3.5" /> Compare ({compareIds.length})
            </button>
          </div>
          {loading ? (
            <div className="py-10 text-center">
              <Loader2 className="w-5 h-5 animate-spin mx-auto text-sky-600" />
            </div>
          ) : reports.length === 0 ? (
            <p className="text-slate-400 text-center py-8">No reports uploaded yet.</p>
          ) : (
            <div className="space-y-2 max-h-[540px] overflow-y-auto">
              {reports.map((r) => (
                <div
                  key={r.id}
                  onClick={() => {
                    setSelectedReport(r);
                    setParamFilter("ALL");
                  }}
                  className={`p-3 rounded-2xl border cursor-pointer space-y-1 transition-all ${
                    selectedReport?.id === r.id ? "bg-sky-50 border-sky-300 shadow-xs" : "bg-slate-50/70 border-slate-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <label className="flex items-center gap-2 font-bold text-slate-900" onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" checked={compareIds.includes(r.id)} onChange={() => toggleCompare(r.id)} />
                      <span className="truncate max-w-[180px]">{r.title}</span>
                    </label>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleDelete(r.id);
                      }}
                      className="text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between text-[11px] text-slate-500">
                    <span>{r.category} · {r.report_date || r.created_at.slice(0, 10)}</span>
                    <span className={`font-bold ${(r.analysis?.abnormal_count || 0) > 0 ? "text-rose-700" : "text-emerald-700"}`}>
                      {r.analysis?.abnormal_count ? `${r.analysis.abnormal_count} highlighted` : r.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-8 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-5">
          {!selectedReport ? (
            <div className="py-16 text-center text-slate-400">
              <FileText className="w-10 h-10 mx-auto mb-2 opacity-50" />
              Select or upload a report to view saved record details &amp; highlighted important points.
            </div>
          ) : (
            <>
              {/* Header + Saved Record Badge */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[10px] font-black uppercase text-sky-700">
                      {selectedReport.report_code} · {selectedReport.category}
                    </span>
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-black text-[10px]">
                      <BookmarkCheck className="w-3 h-3" /> Record Saved
                    </span>
                  </div>
                  <h3 className="text-base font-black text-slate-900 mt-0.5">{selectedReport.title}</h3>
                  <p className="text-[11px] text-slate-500">
                    {details?.lab_name || selectedReport.analysis?.lab_name || "Diagnostic Lab"} · Date:{" "}
                    {details?.report_date || selectedReport.analysis?.extracted_report_date || selectedReport.report_date || "Recorded"} · Extractor:{" "}
                    {selectedReport.analysis?.ai_provider}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void handleDownloadOriginal(selectedReport.id, selectedReport.file_name)}
                  className="px-3 py-1.5 rounded-xl border border-slate-300 font-bold inline-flex items-center gap-1 hover:bg-slate-50"
                >
                  <Download className="w-3.5 h-3.5" /> Original File
                </button>
              </div>

              {selectedReport.analysis && (
                <>
                  {/* Important Details Strip */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3">
                      <span className="text-[10px] font-bold uppercase text-slate-400 block">Patient Name</span>
                      <b className="text-slate-900 truncate block">{details?.patient_name || selectedReport.analysis.extracted_patient_name || "Patient"}</b>
                    </div>
                    <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3">
                      <span className="text-[10px] font-bold uppercase text-slate-400 block">Parameters Checked</span>
                      <b className="text-slate-900">{details?.total_parameters ?? selectedReport.analysis.parameters.length} Extracted</b>
                    </div>
                    <div className="rounded-2xl bg-emerald-50 border border-emerald-200 p-3">
                      <span className="text-[10px] font-bold uppercase text-emerald-700 block">Within Supplied Range</span>
                      <b className="text-emerald-900">{details?.within_range_count ?? 0} Normal</b>
                    </div>
                    <div className="rounded-2xl bg-rose-50 border border-rose-200 p-3">
                      <span className="text-[10px] font-bold uppercase text-rose-700 block">Highlighted Alerts</span>
                      <b className="text-rose-900">{selectedReport.analysis.abnormal_count} Outside Range</b>
                    </div>
                  </div>

                  {/* Highlighted Important Points */}
                  <div className="rounded-2xl border-2 border-amber-300 bg-gradient-to-br from-amber-50/90 via-rose-50/40 to-white p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="text-xs font-black uppercase tracking-wider text-amber-900 flex items-center gap-1.5">
                        <Sparkles className="w-4 h-4 text-amber-600" /> Highlighted Important Points of Your Report
                      </h4>
                      <span className="text-[10px] font-bold text-slate-600">
                        {selectedReport.analysis.doctor_verified ? "Verified by Doctor" : "Informational AI Highlight"}
                      </span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                      {highlights.map((hl, idx) => {
                        const isAlert = hl.direction === "ABOVE" || hl.direction === "BELOW";
                        return (
                          <div
                            key={idx}
                            className={`rounded-2xl p-3 border ${
                              isAlert ? "bg-white border-rose-300 shadow-xs" : "bg-white/90 border-emerald-200"
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <b className="text-slate-900">{hl.test_name}</b>
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-black shrink-0 ${
                                  isAlert ? "bg-rose-100 text-rose-800" : "bg-emerald-100 text-emerald-800"
                                }`}
                              >
                                {hl.measured_value}
                                {hl.deviation_percent ? ` (${hl.deviation_percent}% ${hl.direction.toLowerCase()})` : ""}
                              </span>
                            </div>
                            <p className="text-[11px] font-semibold text-slate-800 mt-1">{hl.summary}</p>
                            {hl.clinical_meaning && (
                              <p className="text-[10px] text-slate-500 mt-1">{hl.clinical_meaning}</p>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    {/* Doctor Follow-Up Questions */}
                    {(selectedReport.analysis.questions_for_doctor || []).length > 0 && (
                      <div className="pt-2 border-t border-amber-200/70">
                        <span className="text-[10px] font-black uppercase text-slate-600 block mb-1.5">
                          Important Questions to Discuss with Your Doctor:
                        </span>
                        <ul className="space-y-1 text-[11px] text-slate-700 list-disc pl-4">
                          {selectedReport.analysis.questions_for_doctor.map((q, qi) => (
                            <li key={qi}>{q}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  {/* Summary Note */}
                  <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3.5 space-y-1">
                    <p className="font-bold text-slate-900">{selectedReport.analysis.summary_text}</p>
                    <p className="text-[11px] text-slate-600">{selectedReport.analysis.follow_up_recommendation}</p>
                    {selectedReport.analysis.doctor_verified && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-black text-emerald-700">
                        <CheckCircle2 className="w-3.5 h-3.5" /> {selectedReport.analysis.verified_note}
                      </span>
                    )}
                  </div>

                  {/* Parameter Filter Tabs + Extracted Table */}
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-black uppercase text-slate-700">
                        Extracted Report Parameters ({filteredParameters.length})
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            { id: "ALL", label: "All" },
                            { id: "HIGHLIGHTED", label: "Highlighted Outside Range" },
                            { id: "NORMAL", label: "Within Range" },
                            { id: "UNDETERMINED", label: "No Range Printed" },
                          ] as const
                        ).map((tab) => (
                          <button
                            key={tab.id}
                            type="button"
                            onClick={() => setParamFilter(tab.id)}
                            className={`px-2.5 py-1 rounded-lg font-bold text-[11px] ${
                              paramFilter === tab.id ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                            }`}
                          >
                            {tab.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="overflow-x-auto border border-slate-200 rounded-2xl">
                      <table className="w-full text-left">
                        <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                          <tr>
                            <th className="px-3 py-2">Test Name</th>
                            <th className="px-3 py-2">Measured &amp; Visual Interval</th>
                            <th className="px-3 py-2">Supplied Ref Range</th>
                            <th className="px-3 py-2">Classification</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {filteredParameters.length === 0 ? (
                            <tr>
                              <td colSpan={4} className="px-3 py-6 text-center text-slate-400">
                                No structured lab rows match this filter.
                              </td>
                            </tr>
                          ) : (
                            filteredParameters.map((p, idx) => {
                              const isAlert =
                                p.classification.includes("Above") || p.classification.includes("Below");
                              return (
                                <tr
                                  key={idx}
                                  title={`${p.explanation} (${p.limitation})`}
                                  className={isAlert ? "bg-rose-50/40" : undefined}
                                >
                                  <td className="px-3 py-2.5 font-bold text-slate-900">
                                    {p.test_name}
                                    <span className="block text-[10px] font-normal text-slate-500">{p.explanation}</span>
                                  </td>
                                  <td className="px-3 py-2.5">
                                    <span className={`font-black ${isAlert ? "text-rose-700" : "text-slate-900"}`}>
                                      {p.measured_value} {p.unit}
                                    </span>
                                    <RangeGauge param={p} />
                                  </td>
                                  <td className="px-3 py-2.5 text-slate-600">{p.reference_text || "Not supplied"}</td>
                                  <td className="px-3 py-2.5">
                                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${badgeClass(p.classification)}`}>
                                      {p.classification}
                                    </span>
                                  </td>
                                </tr>
                              );
                            })
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Doctor Sharing */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
                    <div className="flex items-center gap-2">
                      <select
                        value={shareDocId}
                        onChange={(e) => setShareDocId(e.target.value)}
                        className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white"
                      >
                        <option value="">Share report with authorized doctor...</option>
                        {doctors.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.full_name} ({d.specialization})
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => void handleShare()}
                        disabled={!shareDocId}
                        className="px-3.5 py-1.5 rounded-xl bg-teal-600 disabled:opacity-40 text-white font-bold inline-flex items-center gap-1"
                      >
                        <Share2 className="w-3.5 h-3.5" /> Share
                      </button>
                    </div>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {/* Historical Multi-Report Comparison */}
      {comparison && (
        <div className="rounded-3xl border border-teal-200 bg-white p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2">
              <BarChart2 className="w-4 h-4 text-teal-600" /> Historical Parameter Trends
            </h3>
            <span className="text-[11px] text-slate-500">{comparison.disclaimer}</span>
          </div>
          {(comparison.unit_conflicts || []).map((uc: any, idx: number) => (
            <div key={idx} className="rounded-xl bg-amber-50 border border-amber-200 p-2.5 text-amber-900">
              <b>{uc.test_name}:</b> {uc.reason} ({uc.units_found.join(" vs ")})
            </div>
          ))}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(comparison.comparable_parameters || []).length === 0 ? (
              <p className="text-slate-500">No overlapping parameters with matching units across the selected reports.</p>
            ) : (
              comparison.comparable_parameters.map((cp: any, idx: number) => {
                const maxVal = Math.max(...cp.points.map((pt: any) => Number(pt.value)), 1);
                return (
                  <div key={idx} className="rounded-2xl border border-slate-200 p-3.5 bg-slate-50/70 space-y-2">
                    <div className="flex justify-between">
                      <b>
                        {cp.test_name} ({cp.unit})
                      </b>
                      <span className="font-black text-sky-700">
                        {cp.trend} ({cp.delta >= 0 ? `+${cp.delta}` : cp.delta})
                      </span>
                    </div>
                    <div className="space-y-1.5">
                      {cp.points.map((pt: any, j: number) => (
                        <div key={j} className="flex items-center gap-2 text-[11px]">
                          <span className="w-24 text-slate-500">{pt.date}</span>
                          <div className="flex-1 bg-slate-200 rounded-full h-2.5 overflow-hidden">
                            <div
                              className="bg-teal-600 h-full"
                              style={{ width: `${Math.min(100, Math.round((pt.value / maxVal) * 100))}%` }}
                            />
                          </div>
                          <span className="w-16 text-right font-bold">{pt.value}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
