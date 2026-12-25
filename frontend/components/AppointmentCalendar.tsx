"use client";
import { DoctorAvailability } from "@/types";

export default function AppointmentCalendar({ availability, value, onChange }: { availability: DoctorAvailability[]; value?: string; onChange: (date: string) => void }) {
  return <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{availability.map((item) => { const enabled = item.status === "ACTIVE" || item.status === "EMERGENCY_DUTY"; return <button key={item.date} disabled={!enabled} onClick={() => onChange(item.date)} className={`rounded-xl border p-3 text-left text-xs ${value === item.date ? "border-sky-600 bg-sky-50" : "border-slate-200 bg-white"} disabled:opacity-40`}><b>{new Date(`${item.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric", weekday: "short" })}</b><span className="mt-1 block text-slate-500">{enabled ? "Available" : item.status.replace("_", " ")}</span></button>})}</div>;
}
