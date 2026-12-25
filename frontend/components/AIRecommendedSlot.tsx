import { AppointmentSlot } from "@/types";
import { Sparkles } from "lucide-react";

export default function AIRecommendedSlot({ slot, wait, onBook }: { slot: AppointmentSlot; wait: number; onBook: () => void }) {
  return <div className="rounded-2xl border border-violet-200 bg-violet-50 p-4"><div className="flex gap-2 text-violet-900"><Sparkles className="w-4 h-4" /><div><b className="text-sm">Recommended appointment</b><p className="mt-1 text-xs">{new Date(slot.starts_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })} · {slot.remaining_capacity} remaining · about {wait} min wait</p></div></div><button type="button" onClick={onBook} className="mt-3 rounded-xl bg-violet-700 px-3 py-2 text-xs font-bold text-white">BOOK RECOMMENDED SLOT</button></div>;
}
