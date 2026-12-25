"use client";
import React from "react";
import Link from "next/link";
import { Shield, Activity, ArrowLeft, Building2, UserCheck, FileText } from "lucide-react";
import LoginForm from "@/components/LoginForm";

export default function AdminLoginPage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100 selection:bg-purple-600 selection:text-white">
      {/* Dedicated Admin Header */}
      <header className="border-b border-slate-850 bg-slate-950/90 backdrop-blur-md sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <Link href="/admin/login" className="flex items-center gap-3 group">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-700 to-indigo-600 flex items-center justify-center text-white shadow-lg shadow-purple-950/50 group-hover:scale-105 transition-transform">
              <Shield className="w-6 h-6 stroke-[2.2]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xl font-bold tracking-tight text-white">MedNexora</span>
                <span className="text-[11px] px-2 py-0.5 rounded-full font-bold bg-purple-500/20 text-purple-300 border border-purple-500/30">
                  ADMIN CONSOLE
                </span>
              </div>
              <p className="text-[10px] uppercase tracking-wider text-slate-400 font-medium">
                System Governance & Directory Operations
              </p>
            </div>
          </Link>

          <Link
            href="/"
            className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-purple-300 font-semibold transition-colors py-1.5 px-3 rounded-lg hover:bg-slate-900"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Patient Portal</span>
          </Link>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative flex-1 flex items-center justify-center p-4 sm:p-6 lg:p-8">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-purple-950/40 via-slate-950 to-slate-950" />

        <div className="relative mx-auto grid max-w-6xl w-full items-center gap-10 lg:grid-cols-12 py-8">
          {/* Left Column: Admin Governance Context */}
          <div className="lg:col-span-6 space-y-6 text-center lg:text-left">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold bg-purple-950/90 text-purple-300 border border-purple-800/60 shadow-sm">
              <Activity className="w-4 h-4 text-purple-400" />
              <span>Restricted Platform Operations Console</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black text-white tracking-tight leading-tight">
              Hospital networks &{" "}
              <span className="bg-gradient-to-r from-purple-400 to-indigo-300 bg-clip-text text-transparent">
                clinical audit control.
              </span>
            </h1>

            <p className="text-sm text-slate-300 max-w-xl mx-auto lg:mx-0 leading-relaxed">
              Authorized access for MedNexora system administrators. Verify partner healthcare facilities, manage doctor credentials, resolve clinical help tickets, and monitor network-wide emergency triage metrics.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3">
              <div className="p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 text-left">
                <Building2 className="w-5 h-5 text-purple-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Hospital Registry</p>
                <p className="text-[11px] text-slate-400">Verification & beds audit</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 text-left">
                <UserCheck className="w-5 h-5 text-indigo-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Doctor Licensing</p>
                <p className="text-[11px] text-slate-400">Role assignment & access</p>
              </div>

              <div className="p-3.5 rounded-2xl bg-slate-900/90 border border-slate-800 text-left">
                <FileText className="w-5 h-5 text-purple-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Full Audit Trail</p>
                <p className="text-[11px] text-slate-400">Tamper-evident logs</p>
              </div>
            </div>
          </div>

          {/* Right Column: Dedicated Admin Login Form */}
          <div className="lg:col-span-6 w-full max-w-md mx-auto">
            <div className="shadow-2xl shadow-purple-950/50">
              <LoginForm role="admin" lockRole={true} />
            </div>
          </div>
        </div>
      </main>

      {/* Admin Footer */}
      <footer className="py-4 text-center text-xs text-slate-500 border-t border-slate-850 bg-slate-950">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>MedNexora Platform Administration · Security Audit Logging Active</span>
          <div className="flex items-center gap-3">
            <Link href="/" className="hover:text-purple-400 transition-colors">Patient Site</Link>
            <span>·</span>
            <Link href="/doctor/login" className="hover:text-emerald-400 transition-colors">Doctor Portal</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
