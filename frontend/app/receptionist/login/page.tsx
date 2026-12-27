"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function ReceptionistLoginRedirectPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/hospital/login?role=receptionist");
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 text-xs font-semibold">
      Redirecting to unified Hospital Staff Login (/hospital/login)...
    </div>
  );
}
