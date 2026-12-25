"use client";

import React, { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import {
  Star,
  Sparkles,
  AlertCircle,
  CheckCircle2,
  Send,
  Loader2,
  Building2,
  Stethoscope,
  Smile,
  Meh,
  Frown,
  RefreshCw,
  Lock,
  CalendarCheck2,
  ArrowRight,
} from "lucide-react";
import { Appointment, ConsultationFeedback } from "@/types";
import { api } from "@/services/api";

interface FeedbackAnalysisSectionProps {
  completedAppointments?: Appointment[];
  onFeedbackSubmitted?: () => void;
}

interface ConsultationFeedbackState {
  rating: number;
  waitTimeRating: number;
  category: string;
  comment: string;
}

export default function FeedbackAnalysisSection({
  completedAppointments = [],
  onFeedbackSubmitted,
}: FeedbackAnalysisSectionProps) {
  const [analysisData, setAnalysisData] = useState<any>(null);
  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(true);
  const [submittingAptId, setSubmittingAptId] = useState<number | null>(null);
  const [submitBanner, setSubmitBanner] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Per-consultation isolated draft form state keyed by appointment_id
  const [drafts, setDrafts] = useState<Record<number, ConsultationFeedbackState>>({});

  const loadAnalysis = useCallback(async () => {
    setLoadingAnalysis(true);
    try {
      const data = await api.getPatientFeedbackAnalysis();
      setAnalysisData(data);
    } catch (err) {
      console.warn("Failed to load consultation feedback:", err);
    } finally {
      setLoadingAnalysis(false);
    }
  }, []);

  useEffect(() => {
    loadAnalysis();
  }, [loadAnalysis, completedAppointments.length]);

  const getDraft = (aptId: number): ConsultationFeedbackState =>
    drafts[aptId] || {
      rating: 5,
      waitTimeRating: 5,
      category: "DOCTOR_CARE",
      comment: "",
    };

  const updateDraft = (aptId: number, patch: Partial<ConsultationFeedbackState>) => {
    setDrafts((prev) => ({
      ...prev,
      [aptId]: {
        ...(prev[aptId] || {
          rating: 5,
          waitTimeRating: 5,
          category: "DOCTOR_CARE",
          comment: "",
        }),
        ...patch,
      },
    }));
  };

  const handleSubmitConsultationFeedback = async (
    e: React.FormEvent,
    consultation: {
      appointment_id: number;
      hospital_id?: number;
      doctor_id?: number;
      doctor_name?: string;
    }
  ) => {
    e.preventDefault();
    const draft = getDraft(consultation.appointment_id);
    if (!draft.comment.trim() || draft.comment.trim().length < 2) {
      setSubmitBanner({
        type: "error",
        text: "Please enter a brief review of your doctor consultation before submitting.",
      });
      return;
    }

    setSubmittingAptId(consultation.appointment_id);
    setSubmitBanner(null);

    try {
      const res = await api.submitPatientFeedback({
        appointment_id: consultation.appointment_id,
        hospital_id: consultation.hospital_id,
        doctor_id: consultation.doctor_id,
        rating: draft.rating,
        wait_time_rating: draft.waitTimeRating,
        category: draft.category,
        comment: draft.comment.trim(),
      });

      setSubmitBanner({
        type: "success",
        text: `${res.message} Your verified rating for ${consultation.doctor_name || "Doctor"} (${draft.rating}/5 ★) has been synced.`,
      });
      await loadAnalysis();
      if (onFeedbackSubmitted) onFeedbackSubmitted();
    } catch (err: any) {
      setSubmitBanner({
        type: "error",
        text: err.message || "Unable to submit consultation feedback.",
      });
    } finally {
      setSubmittingAptId(null);
    }
  };

  const renderResonanceBadge = (classification: string, score?: number) => {
    const scoreSuffix = score != null ? ` · ${Math.round(score)}%` : "";
    switch (classification) {
      case "POSITIVE":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-emerald-100 text-emerald-800 border border-emerald-200">
            <Smile className="w-3.5 h-3.5 text-emerald-600" /> Positive{scoreSuffix}
          </span>
        );
      case "NEEDS_ATTENTION":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-rose-100 text-rose-800 border border-rose-200">
            <Frown className="w-3.5 h-3.5 text-rose-600" /> Constructive{scoreSuffix}
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-amber-100 text-amber-800 border border-amber-200">
            <Meh className="w-3.5 h-3.5 text-amber-600" /> Neutral{scoreSuffix}
          </span>
        );
    }
  };

  const apiConsultations: any[] = analysisData?.completed_consultations || [];
  const consultationsList =
    apiConsultations.length > 0
      ? apiConsultations
      : completedAppointments.map((apt) => ({
          appointment_id: apt.id,
          appointment_code: apt.appointment_code,
          hospital_id: apt.hospital_id,
          hospital_name: apt.hospital_name || "MedNexora Partner Hospital",
          doctor_id: apt.doctor_id,
          doctor_name: apt.doctor_name || "Specialist Physician",
          doctor_specialization: apt.department,
          department: apt.department,
          appointment_type: apt.appointment_type || "General Consultation",
          diagnosis: apt.diagnosis,
          symptoms: apt.symptoms || apt.requirement,
          scheduled_label: new Date(apt.scheduled_at).toLocaleString(),
          feedback_submitted: Boolean(apt.feedback_submitted),
          feedback: apt.feedback || null,
        }));

  const completedCount = consultationsList.length;
  const pendingCount = consultationsList.filter((c) => !c.feedback_submitted).length;
  const reviewedCount = consultationsList.filter((c) => c.feedback_submitted).length;

  return (
    <section className="rounded-3xl border border-sky-100 bg-white p-6 sm:p-8 shadow-xl shadow-sky-950/5 relative overflow-hidden space-y-6">
      {/* Decorative aura */}
      <div className="absolute top-0 right-0 w-96 h-96 bg-gradient-to-br from-teal-50 via-sky-50 to-transparent rounded-full blur-3xl pointer-events-none" />

      {/* Section Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-5 relative z-10">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="p-1.5 rounded-lg bg-teal-100 text-teal-800">
              <Sparkles className="w-4 h-4" />
            </span>
            <span className="text-xs font-black uppercase tracking-wider text-teal-700">
              POST-CONSULTATION FEEDBACK &amp; NEURAL CARE RESONANCE
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black bg-slate-100 text-slate-700 border border-slate-200">
              {completedCount} Completed Consultation{completedCount === 1 ? "" : "s"}
            </span>
            {pendingCount > 0 && (
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black bg-amber-100 text-amber-800 border border-amber-200">
                {pendingCount} Awaiting Your Feedback
              </span>
            )}
          </div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900 mt-1.5">
            Post-Consultation Patient Feedback
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Submit verified care feedback for each consultation after your appointment and doctor consultation are completed.
          </p>
        </div>

        <button
          type="button"
          onClick={loadAnalysis}
          className="self-start sm:self-center px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 transition-colors flex items-center gap-1.5 text-xs font-bold"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loadingAnalysis ? "animate-spin text-teal-600" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Feedback Submission Status Banner */}
      {submitBanner && (
        <div
          className={`relative z-10 p-4 rounded-2xl border text-xs font-semibold flex items-center gap-2.5 ${
            submitBanner.type === "success"
              ? "bg-emerald-50 border-emerald-200 text-emerald-900"
              : "bg-rose-50 border-rose-200 text-rose-900"
          }`}
        >
          {submitBanner.type === "success" ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
          )}
          <span>{submitBanner.text}</span>
        </div>
      )}

      {/* GATE STATE: No completed consultations yet */}
      {completedCount === 0 ? (
        <div className="relative z-10 rounded-3xl border-2 border-dashed border-sky-200 bg-gradient-to-br from-slate-50 via-sky-50/40 to-teal-50/40 p-7 text-center">
          <div className="w-14 h-14 rounded-2xl bg-slate-900 text-teal-300 flex items-center justify-center mx-auto shadow-lg shadow-slate-900/15">
            <Lock className="w-6 h-6" />
          </div>
          <span className="inline-block mt-4 px-3 py-1 rounded-full text-[10px] font-black uppercase tracking-wider bg-sky-100 text-sky-800 border border-sky-200">
            CONSULTATION COMPLETION REQUIRED
          </span>
          <h3 className="text-lg font-black text-slate-900 mt-2">
            Feedback Unlocks After Appointment &amp; Consultation Completion
          </h3>
          <p className="text-xs text-slate-600 max-w-xl mx-auto mt-1.5 leading-relaxed">
            Once your booked appointment is attended and marked <b className="text-emerald-700">COMPLETED</b> by your doctor, your consultation feedback card and Neural Care Resonance analysis appear here automatically.
          </p>

          <div className="mt-6 grid grid-cols-2 sm:grid-cols-4 gap-3 max-w-3xl mx-auto text-left">
            {[
              { step: "1. Book Slot", desc: "Select doctor & appointment slot" },
              { step: "2. Consult Doctor", desc: "Attend live appointment queue" },
              { step: "3. Marked Completed", desc: "Doctor concludes consultation" },
              { step: "4. Submit Review", desc: "Unlock Neural Care Resonance" },
            ].map((item, i) => (
              <div key={i} className="rounded-2xl bg-white border border-slate-200/90 p-3 shadow-2xs">
                <p className="text-[11px] font-black text-teal-700">{item.step}</p>
                <p className="text-[11px] text-slate-600 mt-0.5">{item.desc}</p>
              </div>
            ))}
          </div>

          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link
              href="/patient#hospital-booking-section"
              className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-extrabold text-xs shadow-md shadow-teal-600/20 transition-all"
            >
              <span>Book an Appointment</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      ) : (
        /* PER-CONSULTATION CARDS: One section for each completed consultation */
        <div className="relative z-10 space-y-4">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <CalendarCheck2 className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-black uppercase tracking-wider text-slate-800">
                Completed Consultations ({completedCount}) · Per-Visit Feedback
              </h3>
            </div>
            <span className="text-[11px] font-semibold text-slate-500">
              {reviewedCount} submitted · {pendingCount} pending review
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4">
            {consultationsList.map((c) => {
              const aptId = Number(c.appointment_id);
              const draft = getDraft(aptId);
              const fb: ConsultationFeedback | null = c.feedback || null;

              return (
                <div
                  key={aptId}
                  className={`rounded-3xl border p-5 transition-all ${
                    fb
                      ? "border-emerald-200 bg-gradient-to-br from-emerald-50/40 via-white to-teal-50/30"
                      : "border-amber-300 bg-gradient-to-br from-amber-50/50 via-white to-orange-50/30 shadow-md shadow-amber-900/5"
                  }`}
                >
                  {/* Top Consultation Header */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200/70 pb-3.5">
                    <div className="flex items-start gap-3">
                      <div
                        className={`w-10 h-10 rounded-2xl flex items-center justify-center shrink-0 ${
                          fb ? "bg-emerald-600 text-white" : "bg-amber-500 text-white"
                        }`}
                      >
                        <Stethoscope className="w-5 h-5" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-black text-slate-900">{c.doctor_name}</span>
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                            COMPLETED
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 mt-0.5 flex items-center gap-1.5 flex-wrap">
                          <Building2 className="w-3.5 h-3.5 text-sky-600" />
                          <span>{c.hospital_name}</span>
                          <span>· {c.doctor_specialization || c.department}</span>
                          <span>· #{c.appointment_code}</span>
                          <span className="text-slate-400">· {c.scheduled_label}</span>
                        </p>
                        {c.diagnosis && (
                          <p className="text-[11px] text-teal-800 font-semibold mt-1">
                            Diagnosis: {c.diagnosis}
                          </p>
                        )}
                      </div>
                    </div>

                    {fb ? (
                      <div className="self-start sm:self-center">
                        {renderResonanceBadge(fb.sentiment, fb.sentiment_score)}
                      </div>
                    ) : (
                      <span className="self-start sm:self-center px-3 py-1 rounded-full text-[11px] font-black bg-amber-100 text-amber-900 border border-amber-300">
                        Feedback Unlocked · Action Needed
                      </span>
                    )}
                  </div>

                  {/* Body: Either Patient's Submitted Feedback & Neural Care Resonance OR Pending Form */}
                  {fb ? (
                    <div className="mt-4 space-y-3">
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                        <div className="rounded-2xl bg-white border border-slate-200/80 p-3.5">
                          <p className="text-[10px] font-black uppercase tracking-wider text-slate-500">
                            Doctor Care Rating
                          </p>
                          <div className="flex items-center gap-1 mt-1.5">
                            {[1, 2, 3, 4, 5].map((s) => (
                              <Star
                                key={s}
                                className={`w-4 h-4 ${
                                  s <= fb.rating ? "fill-amber-400 text-amber-400" : "text-slate-200"
                                }`}
                              />
                            ))}
                            <span className="ml-1.5 text-sm font-black text-slate-900">{fb.rating}/5</span>
                          </div>
                        </div>

                        <div className="rounded-2xl bg-white border border-slate-200/80 p-3.5">
                          <p className="text-[10px] font-black uppercase tracking-wider text-slate-500">
                            Wait-Time Accuracy
                          </p>
                          <div className="flex items-center gap-1 mt-1.5">
                            {[1, 2, 3, 4, 5].map((s) => (
                              <Star
                                key={s}
                                className={`w-4 h-4 ${
                                  s <= fb.wait_time_rating ? "fill-teal-500 text-teal-500" : "text-slate-200"
                                }`}
                              />
                            ))}
                            <span className="ml-1.5 text-sm font-black text-teal-700">
                              {fb.wait_time_rating}/5
                            </span>
                          </div>
                        </div>

                        <div className="rounded-2xl bg-slate-900 text-white p-3.5">
                          <p className="text-[10px] font-black uppercase tracking-wider text-teal-300">
                            Neural Care Resonance
                          </p>
                          <div className="flex items-baseline justify-between mt-1">
                            <span className="text-xl font-black">{Math.round(fb.sentiment_score)}%</span>
                            <span className="text-[11px] font-bold text-slate-300">{fb.category}</span>
                          </div>
                          <div className="mt-2 h-1.5 rounded-full bg-white/15 overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                fb.sentiment === "POSITIVE"
                                  ? "bg-emerald-400"
                                  : fb.sentiment === "NEEDS_ATTENTION"
                                  ? "bg-rose-400"
                                  : "bg-amber-400"
                              }`}
                              style={{ width: `${Math.min(100, Math.max(5, fb.sentiment_score))}%` }}
                            />
                          </div>
                        </div>
                      </div>

                      <div className="rounded-2xl bg-white border border-slate-200 p-4 space-y-2">
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className="text-[11px] font-black uppercase tracking-wider text-teal-700 flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5" /> Per-Consultation Neural Care Resonance
                          </span>
                          <span className="text-[10px] text-slate-400">{fb.created_at}</span>
                        </div>
                        <p className="text-xs font-semibold text-slate-800">{fb.sentiment_summary}</p>
                        <p className="text-xs text-slate-600 italic bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                          &ldquo;{fb.comment}&rdquo;
                        </p>
                        {fb.aspect_tags && fb.aspect_tags.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {fb.aspect_tags.map((tag, idx) => (
                              <span
                                key={idx}
                                className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border ${
                                  tag.tone === "positive"
                                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                    : tag.tone === "critical"
                                    ? "bg-rose-50 text-rose-700 border-rose-200"
                                    : "bg-amber-50 text-amber-700 border-amber-200"
                                }`}
                              >
                                {tag.aspect}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  ) : (
                    /* Pending Feedback Form for THIS Completed Consultation */
                    <form
                      onSubmit={(e) => handleSubmitConsultationFeedback(e, c)}
                      className="mt-4 space-y-4"
                    >
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div className="rounded-2xl bg-white border border-slate-200 p-3.5">
                          <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                            Rate {c.doctor_name} (1–5 ★)
                          </label>
                          <div className="flex items-center gap-1.5">
                            {[1, 2, 3, 4, 5].map((star) => (
                              <button
                                key={star}
                                type="button"
                                onClick={() => updateDraft(aptId, { rating: star })}
                                className="p-1 hover:scale-110 transition-transform"
                              >
                                <Star
                                  className={`w-6 h-6 ${
                                    star <= draft.rating
                                      ? "fill-amber-400 text-amber-400"
                                      : "text-slate-300"
                                  }`}
                                />
                              </button>
                            ))}
                            <span className="ml-2 text-sm font-black text-slate-800">
                              {draft.rating} / 5
                            </span>
                          </div>
                        </div>

                        <div className="rounded-2xl bg-white border border-slate-200 p-3.5">
                          <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                            Wait-Time Prediction Accuracy (1–5 ★)
                          </label>
                          <div className="flex items-center gap-1.5">
                            {[1, 2, 3, 4, 5].map((star) => (
                              <button
                                key={star}
                                type="button"
                                onClick={() => updateDraft(aptId, { waitTimeRating: star })}
                                className="p-1 hover:scale-110 transition-transform"
                              >
                                <Star
                                  className={`w-6 h-6 ${
                                    star <= draft.waitTimeRating
                                      ? "fill-teal-500 text-teal-500"
                                      : "text-slate-300"
                                  }`}
                                />
                              </button>
                            ))}
                            <span className="ml-2 text-sm font-black text-teal-700">
                              {draft.waitTimeRating} / 5
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
                        <div className="md:col-span-4">
                          <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                            Review Focus
                          </label>
                          <div className="grid grid-cols-2 gap-1.5">
                            {[
                              { id: "DOCTOR_CARE", label: "Doctor Care" },
                              { id: "WAIT_TIME", label: "Wait Time" },
                              { id: "FACILITIES", label: "Facilities" },
                              { id: "GENERAL", label: "Overall" },
                            ].map((cat) => (
                              <button
                                key={cat.id}
                                type="button"
                                onClick={() => updateDraft(aptId, { category: cat.id })}
                                className={`py-2 px-2 rounded-xl text-[11px] font-bold border transition-all ${
                                  draft.category === cat.id
                                    ? "bg-teal-600 text-white border-teal-600 shadow-xs"
                                    : "bg-white text-slate-700 border-slate-200 hover:border-slate-300"
                                }`}
                              >
                                {cat.label}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div className="md:col-span-8">
                          <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-1.5">
                            Consultation Experience Review
                          </label>
                          <div className="flex flex-col sm:flex-row gap-2">
                            <textarea
                              rows={2}
                              value={draft.comment}
                              onChange={(e) => updateDraft(aptId, { comment: e.target.value })}
                              placeholder={`How was your completed consultation with ${c.doctor_name}?`}
                              className="flex-1 p-2.5 text-xs rounded-xl border border-slate-200 bg-white text-slate-800 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-teal-500/30"
                            />
                            <button
                              type="submit"
                              disabled={submittingAptId === aptId || draft.comment.trim().length < 2}
                              className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-extrabold text-xs shadow-md shadow-teal-600/20 transition-all flex items-center justify-center gap-2 disabled:opacity-50 shrink-0"
                            >
                              {submittingAptId === aptId ? (
                                <>
                                  <Loader2 className="w-4 h-4 animate-spin" />
                                  <span>Analyzing...</span>
                                </>
                              ) : (
                                <>
                                  <Send className="w-4 h-4" />
                                  <span>Submit Feedback</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      </div>
                    </form>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
