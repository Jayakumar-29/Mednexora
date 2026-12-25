"use client";

import React, { useState } from "react";
import {
  Award,
  BarChart3,
  CheckCircle2,
  Clock,
  Frown,
  Meh,
  MessageSquare,
  RefreshCw,
  Smile,
  Sparkles,
  Star,
  TrendingUp,
} from "lucide-react";

interface AdminFeedbackTelemetryProps {
  telemetry: any;
  onRefresh: () => void;
}

export default function AdminFeedbackTelemetry({
  telemetry,
  onRefresh,
}: AdminFeedbackTelemetryProps) {
  const [doctorFilter, setDoctorFilter] = useState<"RATED" | "ALL">("RATED");

  const totalReviews = Number(telemetry?.total_reviews ?? 0);
  const distribution = telemetry?.distribution || {
    POSITIVE: 0,
    NEUTRAL: 0,
    NEEDS_ATTENTION: 0,
  };
  const posPct =
    totalReviews > 0
      ? Math.round(((distribution.POSITIVE || 0) / totalReviews) * 100)
      : 0;
  const neuPct =
    totalReviews > 0
      ? Math.round(((distribution.NEUTRAL || 0) / totalReviews) * 100)
      : 0;
  const negPct = totalReviews > 0 ? Math.max(0, 100 - posPct - neuPct) : 0;

  const doctorRatings: any[] = telemetry?.doctor_ratings || [];
  const ratedDoctors = doctorRatings.filter((d) => Number(d.review_count || 0) > 0);
  const displayedDoctors = doctorFilter === "RATED" ? ratedDoctors : doctorRatings;

  const renderResonanceBadge = (classification: string, score?: number) => {
    const scoreSuffix = score != null ? ` · ${Math.round(score)}%` : "";
    switch (classification) {
      case "POSITIVE":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-extrabold bg-emerald-100 text-emerald-800 border border-emerald-200">
            <Smile className="w-3.5 h-3.5 text-emerald-600" /> Positive{scoreSuffix}
          </span>
        );
      case "NEEDS_ATTENTION":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-extrabold bg-rose-100 text-rose-800 border border-rose-200">
            <Frown className="w-3.5 h-3.5 text-rose-600" /> Constructive{scoreSuffix}
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-extrabold bg-amber-100 text-amber-800 border border-amber-200">
            <Meh className="w-3.5 h-3.5 text-amber-600" /> Neutral{scoreSuffix}
          </span>
        );
    }
  };

  return (
    <section className="rounded-3xl border border-violet-200/80 bg-white p-6 shadow-sm space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-1.5 rounded-xl bg-violet-100 text-violet-800">
              <BarChart3 className="w-4 h-4" />
            </span>
            <span className="text-xs font-black uppercase tracking-wider text-violet-700">
              ADMIN QUALITY GOVERNANCE · POST-CONSULTATION ONLY
            </span>
          </div>
          <h2 className="text-xl font-black text-slate-900 mt-1">
            Neural Care Resonance Telemetry &amp; Averaged Doctor Ratings
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Overall experience telemetry across completed consultations and individual averaged doctor scores (0.0 baseline until reviewed).
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          className="self-start sm:self-center inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-bold text-slate-700 transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5 text-violet-600" />
          <span>Refresh Telemetry</span>
        </button>
      </div>

      {/* 4 Live KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="rounded-2xl border border-amber-100 bg-gradient-to-br from-amber-50/70 to-white p-4">
          <div className="flex items-center justify-between text-xs font-bold text-amber-800">
            <span>Overall Satisfaction</span>
            <Star className="w-4 h-4 fill-amber-400 text-amber-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-3xl font-black text-slate-900">
              {Number(telemetry?.overall_satisfaction_score ?? 0).toFixed(1)}
            </span>
            <span className="text-xs font-bold text-slate-400">/ 5.0</span>
          </div>
          <p className="mt-1 text-[11px] text-amber-800 font-semibold">
            {telemetry?.positive_percentage ?? 0}% positive reviews
          </p>
        </div>

        <div className="rounded-2xl border border-violet-100 bg-gradient-to-br from-violet-50/70 to-white p-4">
          <div className="flex items-center justify-between text-xs font-bold text-violet-800">
            <span>Neural Care Resonance</span>
            <TrendingUp className="w-4 h-4 text-violet-600" />
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-3xl font-black text-slate-900">
              {Math.round(Number(telemetry?.neural_care_resonance ?? 0))}%
            </span>
          </div>
          <p className="mt-1 text-[11px] text-violet-700 font-semibold">
            Quantum clinical NLP resonance index
          </p>
        </div>

        <div className="rounded-2xl border border-indigo-100 bg-gradient-to-br from-indigo-50/70 to-white p-4">
          <div className="flex items-center justify-between text-xs font-bold text-indigo-800">
            <span>Wait-Time Accuracy</span>
            <Clock className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-3xl font-black text-slate-900">
              {Number(telemetry?.average_wait_time_accuracy ?? 0).toFixed(1)}
            </span>
            <span className="text-xs font-bold text-slate-400">/ 5.0</span>
          </div>
          <p className="mt-1 text-[11px] text-indigo-700 font-semibold">
            Queue forecast agreement
          </p>
        </div>

        <div className="rounded-2xl border border-emerald-100 bg-gradient-to-br from-emerald-50/70 to-white p-4">
          <div className="flex items-center justify-between text-xs font-bold text-emerald-800">
            <span>Evaluated Visits</span>
            <MessageSquare className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-3xl font-black text-slate-900">{totalReviews}</span>
            <span className="text-xs font-bold text-slate-400">verified</span>
          </div>
          <p className="mt-1 text-[11px] text-emerald-700 font-semibold">
            {ratedDoctors.length} / {doctorRatings.length} doctors rated
          </p>
        </div>
      </div>

      {/* Neural Care Resonance Spectrum + Insights */}
      <div className="rounded-2xl bg-gradient-to-r from-slate-900 via-violet-950 to-slate-900 text-white p-5 shadow-lg space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-violet-300 text-xs font-black uppercase tracking-wider">
            <Sparkles className="w-4 h-4 text-cyan-300" />
            <span>Neural Care Resonance Spectrum &amp; Clinical Insights</span>
          </div>
          <div className="flex items-center gap-3 text-[11px] font-bold">
            <span className="text-emerald-300">Positive {posPct}% ({distribution.POSITIVE || 0})</span>
            <span className="text-amber-300">Neutral {neuPct}% ({distribution.NEUTRAL || 0})</span>
            <span className="text-rose-300">Constructive {negPct}% ({distribution.NEEDS_ATTENTION || 0})</span>
          </div>
        </div>

        <div className="h-2.5 rounded-full bg-white/10 overflow-hidden flex">
          {totalReviews === 0 ? (
            <div className="bg-white/20 h-full w-full" />
          ) : (
            <>
              {posPct > 0 && <div className="bg-emerald-400 h-full" style={{ width: `${posPct}%` }} />}
              {neuPct > 0 && <div className="bg-amber-400 h-full" style={{ width: `${neuPct}%` }} />}
              {negPct > 0 && <div className="bg-rose-400 h-full" style={{ width: `${negPct}%` }} />}
            </>
          )}
        </div>

        {totalReviews === 0 ? (
          <p className="text-xs text-slate-300 bg-white/5 p-3 rounded-xl border border-white/10">
            All doctors begin cleanly at 0.0 ★. Telemetry insights populate automatically as patients complete consultations and submit post-visit feedback.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs text-slate-200">
            {(telemetry?.ai_insights || []).map((insight: string, idx: number) => (
              <div key={idx} className="flex items-start gap-2 bg-white/5 p-2.5 rounded-xl border border-white/10">
                <CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />
                <span>{insight}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Bottom Split: Averaged Doctor Ratings Directory + Recent Verified Reviews */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Individual Doctor Ratings (averaged per doctor) */}
        <div className="lg:col-span-6 rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
          <div className="flex items-center justify-between gap-2 mb-4 border-b border-slate-200 pb-3">
            <div className="flex items-center gap-2">
              <Award className="w-4 h-4 text-amber-500" />
              <h3 className="text-sm font-extrabold text-slate-900">
                Averaged Doctor Ratings
              </h3>
            </div>
            <div className="flex rounded-xl bg-white border border-slate-200 p-0.5 text-[11px] font-bold">
              <button
                type="button"
                onClick={() => setDoctorFilter("RATED")}
                className={`px-2.5 py-1 rounded-lg ${
                  doctorFilter === "RATED" ? "bg-slate-900 text-white" : "text-slate-600"
                }`}
              >
                Rated ({ratedDoctors.length})
              </button>
              <button
                type="button"
                onClick={() => setDoctorFilter("ALL")}
                className={`px-2.5 py-1 rounded-lg ${
                  doctorFilter === "ALL" ? "bg-slate-900 text-white" : "text-slate-600"
                }`}
              >
                All ({doctorRatings.length})
              </button>
            </div>
          </div>

          <div className="space-y-2.5 max-h-[360px] overflow-y-auto pr-1">
            {displayedDoctors.length === 0 ? (
              <div className="rounded-2xl bg-white border border-slate-200 p-5 text-center text-xs text-slate-500">
                No doctors have received post-consultation feedback yet. Switch to &ldquo;All ({doctorRatings.length})&rdquo; to inspect 0.0 baseline ratings.
              </div>
            ) : (
              displayedDoctors.map((doc: any) => {
                const hasReviews = Number(doc.review_count || 0) > 0;
                return (
                  <div
                    key={doc.doctor_id}
                    className="p-3 rounded-2xl bg-white border border-slate-200/80 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-extrabold text-slate-900 truncate">{doc.doctor_name}</p>
                      <p className="text-[11px] text-slate-500 truncate">
                        {doc.specialization} · {doc.hospital_name}
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-xl text-xs font-black border ${
                          hasReviews
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : "bg-slate-100 text-slate-600 border-slate-200"
                        }`}
                      >
                        <Star
                          className={`w-3.5 h-3.5 ${
                            hasReviews ? "fill-amber-400 text-amber-500" : "text-slate-400"
                          }`}
                        />
                        {Number(doc.rating ?? 0).toFixed(1)}
                      </span>
                      <p className="text-[10px] text-slate-500 mt-0.5 font-semibold">
                        {doc.review_count} review{doc.review_count === 1 ? "" : "s"}
                        {hasReviews ? ` · ${Math.round(doc.positive_percentage || 0)}% pos` : ""}
                      </p>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right: Verified Post-Consultation Review Feed */}
        <div className="lg:col-span-6 rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between mb-4 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-violet-600" />
              <h3 className="text-sm font-extrabold text-slate-900">
                Verified Consultation Feedback Log
              </h3>
            </div>
            <span className="text-[11px] font-bold text-slate-400">Completed Visits Only</span>
          </div>

          <div className="space-y-3 max-h-[360px] overflow-y-auto pr-1">
            {totalReviews === 0 ? (
              <div className="rounded-2xl bg-slate-50 border border-slate-200 p-6 text-center text-xs text-slate-500">
                No post-consultation reviews recorded yet. Patient feedback submitted after completed visits will appear here.
              </div>
            ) : (
              (telemetry?.recent_reviews || []).map((review: any) => (
                <div
                  key={review.id}
                  className="p-3.5 rounded-2xl border border-slate-100 bg-slate-50/70 space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-xs font-black text-slate-900">
                        {review.doctor_name}{" "}
                        <span className="font-semibold text-slate-500">· {review.hospital_name}</span>
                      </p>
                      <div className="flex items-center gap-1 mt-1">
                        {[...Array(5)].map((_, i) => (
                          <Star
                            key={i}
                            className={`w-3.5 h-3.5 ${
                              i < review.rating ? "fill-amber-400 text-amber-400" : "text-slate-200"
                            }`}
                          />
                        ))}
                        <span className="text-[10px] font-bold text-slate-500 ml-1">
                          Wait: {review.wait_time_rating}/5
                        </span>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1">
                      {renderResonanceBadge(review.sentiment, review.sentiment_score)}
                      <span className="text-[10px] text-slate-400">{review.created_at}</span>
                    </div>
                  </div>
                  <p className="text-xs text-slate-700 leading-relaxed italic bg-white p-2.5 rounded-xl border border-slate-100">
                    &ldquo;{review.comment}&rdquo;
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
