"use client";
import React from "react";
import Link from "next/link";
import { Stethoscope, Activity, ArrowLeft, ShieldCheck, HeartPulse, Clock } from "lucide-react";
import LoginForm from "@/components/LoginForm";

export default function DoctorLoginPage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-900 text-slate-100 selection:bg-emerald-500 selection:text-white">
      {/* Dedicated Doctor Header */}
      <header className="border-b border-slate-800 bg-slate-950/80 backdrop-blur-md sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <Link href="/doctor/login" className="flex items-center gap-3 group">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-emerald-600 to-teal-500 flex items-center justify-center text-white shadow-lg shadow-emerald-900/40 group-hover:scale-105 transition-transform">
              <Stethoscope className="w-6 h-6 stroke-[2.2]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xl font-bold tracking-tight text-white">MedNexora</span>
                <span className="text-[11px] px-2 py-0.5 rounded-full font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  DOCTOR PORTAL
                </span>
              </div>
              <p className="text-[10px] uppercase tracking-wider text-slate-400 font-medium">
                Clinical Queue & Consultation Desk
              </p>
            </div>
          </Link>

          <Link
            href="/"
            className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-emerald-400 font-semibold transition-colors py-1.5 px-3 rounded-lg hover:bg-slate-800"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Patient Portal</span>
          </Link>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative flex-1 flex items-center justify-center p-4 sm:p-6 lg:p-8">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-emerald-950/40 via-slate-900 to-slate-950" />

        <div className="relative mx-auto grid max-w-6xl w-full items-center gap-10 lg:grid-cols-12 py-8">
          {/* Left Column: Doctor Clinical Context */}
          <div className="lg:col-span-6 space-y-6 text-center lg:text-left">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold bg-emerald-950/80 text-emerald-300 border border-emerald-800/60 shadow-sm">
              <Activity className="w-4 h-4 text-emerald-400" />
              <span>Medical Practitioner & Consultant Workspace</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black text-white tracking-tight leading-tight">
              Real-time patient queue,{" "}
              <span className="bg-gradient-to-r from-emerald-400 to-teal-300 bg-clip-text text-transparent">
                seamless clinical flow.
              </span>
            </h1>

            <p className="text-sm text-slate-300 max-w-xl mx-auto lg:mx-0 leading-relaxed">
              Secure portal for licensed physicians across affiliated multi-hospital networks. Manage your outpatient queues, triage emergency walk-ins, and update consultation availability in real time.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3">
              <div className="p-3.5 rounded-2xl bg-slate-800/80 border border-slate-700/80 text-left">
                <Clock className="w-5 h-5 text-emerald-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Live Queue</p>
                <p className="text-[11px] text-slate-400">Token tracking & calling</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-slate-800/80 border border-slate-700/80 text-left">
                <HeartPulse className="w-5 h-5 text-teal-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Emergency Triage</p>
                <p className="text-[11px] text-slate-400">Direct casualty alerts</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-slate-800/80 border border-slate-700/80 text-left">
                <ShieldCheck className="w-5 h-5 text-emerald-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Duty Controls</p>
                <p className="text-[11px] text-slate-400">Instant schedule syncing</p>
              </div>
            </div>
          </div>

          {/* Right Column: Dedicated Doctor Login Form */}
          <div className="lg:col-span-6 w-full max-w-md mx-auto">
            <div className="shadow-2xl shadow-emerald-950/50">
              <LoginForm role="doctor" lockRole={true} />
            </div>
          </div>
        </div>
      </main>

      {/* Doctor Footer */}
      <footer className="py-4 text-center text-xs text-slate-500 border-t border-slate-800 bg-slate-950">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>MedNexora Clinical Operations · Authorized Healthcare Staff Only</span>
          <div className="flex items-center gap-3">
            <Link href="/" className="hover:text-emerald-400 transition-colors">Patient Site</Link>
            <span>·</span>
            <Link href="/admin/login" className="hover:text-purple-400 transition-colors">Admin Console</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
