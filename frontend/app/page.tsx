"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Stethoscope,
  Sparkles,
  PhoneCall,
  Compass,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import LoginForm from "@/components/LoginForm";
import { getStoredToken, getStoredUser } from "@/lib/auth";

export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    const token = getStoredToken();
    const user = getStoredUser();

    if (token && user) {
      if (user.role === "patient") {
        router.replace("/patient");
        return;
      } else if (user.role === "doctor") {
        router.replace("/doctor");
        return;
      } else if (user.role === "receptionist") {
        router.replace("/receptionist");
        return;
      } else if (user.role === "admin") {
        router.replace("/admin");
        return;
      }
    }
  }, [router]);

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar showEmergencyShortcut={true} />

      <main className="flex-1 flex flex-col justify-center items-center py-10 px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl w-full mx-auto grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          {/* Left Hero Overview */}
          <div className="lg:col-span-6 space-y-6 text-center lg:text-left">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold bg-sky-100 text-sky-800 border border-sky-200 shadow-2xs">
              <Sparkles className="w-4 h-4 text-sky-600" />
              <span>AI-Driven Multi-Hospital Patient Assistance System</span>
            </div>

            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-black text-slate-900 tracking-tight leading-[1.1]">
              Healthcare at your fingertips,{" "}
              <span className="bg-gradient-to-r from-sky-600 via-teal-600 to-emerald-600 bg-clip-text text-transparent">
                tailored to you.
              </span>
            </h1>

            <p className="text-base text-slate-600 max-w-xl mx-auto lg:mx-0 leading-relaxed">
              Describe your symptoms, discover nearby specialized hospitals in real time, and access round-the-clock emergency assistance across multi-hospital networks.
            </p>

            {/* Key feature pills */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div className="p-3.5 rounded-2xl bg-white border border-slate-200/90 shadow-2xs text-left">
                <Compass className="w-5 h-5 text-sky-600 mb-1.5" />
                <p className="text-xs font-bold text-slate-900">GPS Triage</p>
                <p className="text-[11px] text-slate-500">Closest verified facilities</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-white border border-slate-200/90 shadow-2xs text-left">
                <Stethoscope className="w-5 h-5 text-teal-600 mb-1.5" />
                <p className="text-xs font-bold text-slate-900">AI Clinical Search</p>
                <p className="text-[11px] text-slate-500">Symptom-to-specialty NLP</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-white border border-slate-200/90 shadow-2xs text-left">
                <PhoneCall className="w-5 h-5 text-rose-600 mb-1.5" />
                <p className="text-xs font-bold text-slate-900">24/7 Emergency</p>
                <p className="text-[11px] text-slate-500">Immediate trauma dispatch</p>
              </div>
            </div>
          </div>

          {/* Right Form Card */}
          <div className="lg:col-span-6 w-full max-w-md mx-auto">
            <LoginForm role="patient" lockRole={true} />
          </div>
        </div>
      </main>

      <footer className="py-6 text-center text-xs text-slate-400 border-t border-slate-200 bg-white/50">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>MedNexora – AI-Driven Multi-Hospital Patient Assistance System</span>
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span>Hospital Staff:</span>
            <Link href="/doctor/login" className="text-emerald-700 hover:underline font-medium">Doctor Portal</Link>
            <span>·</span>
            <Link href="/receptionist/login" className="text-cyan-700 hover:underline font-medium">Receptionist Portal</Link>
            <span>·</span>
            <Link href="/admin/login" className="text-violet-700 hover:underline font-medium">Admin Console</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
