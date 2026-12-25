"use client";
import { AppointmentSlot } from "@/types";

export default function TimeSlotSelector({ slots, selected, onSelect }: { slots: AppointmentSlot[]; selected?: number; onSelect: (slot: AppointmentSlot) => void }) {
  return <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">{slots.map((slot) => { const available = slot.status === "AVAILABLE" && slot.remaining_capacity > 0; return <button key={slot.id} disabled={!available} onClick={() => onSelect(slot)} className={`rounded-xl border p-3 text-left text-xs ${selected === slot.id ? "border-sky-600 bg-sky-50" : "border-slate-200"} disabled:bg-slate-50 disabled:text-slate-400`}><b>{new Date(slot.starts_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</b><span className="mt-1 block">{available ? `${slot.remaining_capacity} remaining` : slot.status.replace("_", " ")}</span></button>})}</div>;
}
