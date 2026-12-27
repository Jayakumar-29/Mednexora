"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, Loader2 } from "lucide-react";
import HospitalDetails from "@/components/HospitalDetails";
import HospitalBookingSection from "@/components/HospitalBookingSection";
import MyAppointments from "@/components/MyAppointments";
import CustomerCare from "@/components/CustomerCare";
import FloatingHelpDesk from "@/components/FloatingHelpDesk";
import { Hospital } from "@/types";
import { api } from "@/services/api";
import { getStoredLocation } from "@/lib/auth";

export default function PatientHospitalPage() {
  const params = useParams<{ hospitalId: string }>(); const search = useSearchParams();
  const [hospital, setHospital] = useState<Hospital>(); const [error, setError] = useState("");
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  useEffect(() => {
    const id = Number(params.hospitalId);
    if (!Number.isFinite(id)) return;
    const location = getStoredLocation();
    api.getHospitalById(id, location?.latitude, location?.longitude)
      .then(setHospital)
      .catch((e) => setError(e instanceof Error ? e.message : "Unable to load hospital."));
  }, [params.hospitalId]);
  if (error) return <main className="mx-auto max-w-5xl p-8 text-sm text-rose-700">{error}</main>;
  if (!hospital) return <main className="flex min-h-screen items-center justify-center"><Loader2 className="w-7 animate-spin text-sky-600" /></main>;
  const department = search.get("department") || undefined; const requirement = search.get("requirement") || undefined;
  return (
    <>
      <main className="mx-auto max-w-5xl space-y-6 p-4 sm:p-8">
        <Link href="/patient" className="inline-flex gap-1 text-xs font-bold text-sky-700">
          <ArrowLeft className="w-4" />Back to hospitals
        </Link>
        <HospitalDetails hospital={hospital} />
        <HospitalBookingSection
          hospitals={[hospital]}
          selectedHospital={hospital}
          onSelectHospital={() => {}}
          initialSymptom={requirement || ""}
          detectedSpecialty={department || null}
          onAppointmentBooked={() => setRefreshTrigger((p) => p + 1)}
        />
        <MyAppointments refreshTrigger={refreshTrigger} />
        <CustomerCare />
      </main>
      <FloatingHelpDesk />
    </>
  );
}
