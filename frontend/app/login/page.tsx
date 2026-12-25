import React from "react";
import Link from "next/link";
import Navbar from "@/components/Navbar";
import LoginForm from "@/components/LoginForm";
import HealthcareVisual from "@/components/HealthcareVisual";

export default function LoginPage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar showEmergencyShortcut={true} />

      <main className="relative flex-1 overflow-hidden p-4 sm:p-6 lg:p-8">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_16%_20%,rgba(14,165,233,.16),transparent_27rem),radial-gradient(circle_at_84%_80%,rgba(20,184,166,.12),transparent_28rem)]" />
        <div className="relative mx-auto grid min-h-[calc(100vh-10rem)] max-w-6xl items-center gap-8 lg:grid-cols-[1.12fr_.88fr]">
          <HealthcareVisual />
          <div className="w-full max-w-md justify-self-center">
            <LoginForm role="patient" lockRole={true} />
          </div>
        </div>
      </main>

      <footer className="py-6 text-center text-xs text-slate-400 border-t border-slate-200">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>MedNexora – AI-Driven Multi-Hospital Patient Assistance System</span>
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span>Hospital Staff:</span>
            <Link href="/doctor/login" className="text-emerald-700 hover:underline font-medium">Doctor Portal</Link>
            <span>·</span>
            <Link href="/admin/login" className="text-violet-700 hover:underline font-medium">Admin Console</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
