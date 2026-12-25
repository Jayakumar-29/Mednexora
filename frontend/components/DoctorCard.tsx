"use client";
import { DoctorSummary } from "@/types";
import DoctorStatus from "./DoctorStatus";
import { CalendarDays, Star, Stethoscope } from "lucide-react";

export default function DoctorCard({ doctor, onSelect, selected }: { doctor: DoctorSummary; onSelect: (doctor: DoctorSummary) => void; selected?: boolean }) {
  const canBook = doctor.status === "ACTIVE" || doctor.status === "EMERGENCY_DUTY";
  const rating = Number(doctor.rating ?? 0);
  const reviewCount = Number(doctor.review_count ?? 0);
  const hasReviews = reviewCount > 0;

  return (
    <div className={`rounded-2xl border p-4 transition-all ${selected ? "border-sky-500 bg-sky-50 shadow-sm" : "border-slate-200 bg-white hover:border-sky-300"}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-bold text-slate-900">{doctor.full_name.startsWith("Dr.") ? doctor.full_name : `Dr. ${doctor.full_name}`}</p>
          <p className="mt-1 text-xs text-slate-500 flex items-center gap-1">
            <Stethoscope className="w-3.5 h-3.5 text-sky-600" />
            <span>{doctor.specialization}</span>
          </p>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <DoctorStatus status={doctor.status} />
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[11px] font-black border ${
              hasReviews ? "bg-amber-50 text-amber-800 border-amber-200" : "bg-slate-100 text-slate-600 border-slate-200"
            }`}
          >
            <Star className={`w-3 h-3 ${hasReviews ? "fill-amber-400 text-amber-500" : "text-slate-400"}`} />
            <span>{rating.toFixed(1)}</span>
            <span className="font-semibold opacity-75">({reviewCount})</span>
          </span>
        </div>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-2 text-center text-xs">
        <div><b>{doctor.total_slots}</b><p className="text-slate-400">Slots</p></div>
        <div><b>{doctor.booked_slots}</b><p className="text-slate-400">Booked</p></div>
        <div><b>{doctor.remaining_slots}</b><p className="text-slate-400">Remaining</p></div>
      </div>
      <button
        type="button"
        disabled={!canBook}
        onClick={() => onSelect(doctor)}
        className="mt-4 w-full rounded-xl bg-sky-600 px-3 py-2.5 text-xs font-bold text-white hover:bg-sky-700 disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        <CalendarDays className="mr-1 inline w-3.5 h-3.5" />
        {canBook ? "SELECT DOCTOR" : "BOOKING UNAVAILABLE"}
      </button>
    </div>
  );
}
