import { DoctorSummary } from "@/types";

const styles: Record<DoctorSummary["status"], string> = {
  ACTIVE: "bg-emerald-100 text-emerald-800", INACTIVE: "bg-slate-100 text-slate-700",
  ON_LEAVE: "bg-amber-100 text-amber-800", FULLY_BOOKED: "bg-rose-100 text-rose-800",
  EMERGENCY_DUTY: "bg-violet-100 text-violet-800",
};

export default function DoctorStatus({ status }: { status: DoctorSummary["status"] }) {
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-bold ${styles[status]}`}>{status.replace("_", " ")}</span>;
}
