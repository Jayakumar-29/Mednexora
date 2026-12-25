import React from "react";
import Navbar from "@/components/Navbar";
import RegisterForm from "@/components/RegisterForm";
import HealthcareVisual from "@/components/HealthcareVisual";

export default function RegisterPage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar showEmergencyShortcut={true} />

      <main className="relative flex-1 overflow-hidden p-4 sm:p-6 lg:p-8">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_16%_20%,rgba(14,165,233,.16),transparent_27rem),radial-gradient(circle_at_84%_80%,rgba(20,184,166,.12),transparent_28rem)]" />
        <div className="relative mx-auto grid min-h-[calc(100vh-10rem)] max-w-6xl items-center gap-8 lg:grid-cols-[1.12fr_.88fr]">
          <HealthcareVisual mode="register" />
          <div className="w-full max-w-lg justify-self-center">
          <RegisterForm />
          </div>
        </div>
      </main>

      <footer className="py-6 text-center text-xs text-slate-400 border-t border-slate-200">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>MedNexora – Patient Registration & Healthcare Triage</span>
          <span className="text-[11px]">Secure Patient Registration</span>
        </div>
      </footer>
    </div>
  );
}
