"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  Building2,
  CalendarCheck2,
  ClipboardList,
  Clock,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { api } from "@/services/api";
import { setAuthSession } from "@/lib/auth";

export default function ReceptionistLoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fillDemo = (recCode: string) => {
    setUsername(recCode);
    setPassword("ReceptionPassword123!");
    setErrorMessage(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMessage("Enter your Receptionist ID or username and password.");
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const response = await api.login({
        username: username.trim(),
        password: password.trim(),
        role: "receptionist",
      });
      setAuthSession(response);
      router.push("/receptionist");
    } catch (err: any) {
      setErrorMessage(err.message || "Authentication failed. Check your receptionist credentials.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-950/90 backdrop-blur-md sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <Link href="/receptionist/login" className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600 to-teal-500 flex items-center justify-center text-white shadow-lg">
              <ClipboardList className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xl font-bold tracking-tight text-white">MedNexora</span>
                <span className="text-[11px] px-2 py-0.5 rounded-full font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                  RECEPTIONIST PORTAL
                </span>
              </div>
              <p className="text-[10px] uppercase tracking-wider text-slate-400 font-medium">
                Hospital Front-Desk, Queue &amp; Admission Desk
              </p>
            </div>
          </Link>

          <Link
            href="/"
            className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-cyan-300 font-semibold py-1.5 px-3 rounded-lg hover:bg-slate-800"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Patient Portal</span>
          </Link>
        </div>
      </header>

      <main className="relative flex-1 flex items-center justify-center p-4 sm:p-6 lg:p-8">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-cyan-950/40 via-slate-950 to-slate-950" />
        <div className="relative mx-auto grid max-w-6xl w-full items-center gap-10 lg:grid-cols-12 py-6">
          <div className="lg:col-span-6 space-y-5 text-center lg:text-left">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-bold bg-cyan-950/80 text-cyan-300 border border-cyan-800/60">
              <Building2 className="w-4 h-4 text-cyan-400" />
              <span>Multi-Counter Hospital Front-Desk Command</span>
            </div>
            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black text-white leading-tight">
              Unified online, offline &amp;{" "}
              <span className="bg-gradient-to-r from-cyan-400 to-teal-300 bg-clip-text text-transparent">
                walk-in coordination.
              </span>
            </h1>
            <p className="text-sm text-slate-300 max-w-xl mx-auto lg:mx-0 leading-relaxed">
              Manage Patient Portal online bookings, offline counter scheduling, walk-in tokens, clinically approved urgent requests, live AI queue telemetry, and emergency arrival coordination for your assigned hospital.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div className="p-3.5 rounded-2xl bg-slate-900 border border-slate-800 text-left">
                <CalendarCheck2 className="w-5 h-5 text-cyan-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Atomic Slots</p>
                <p className="text-[11px] text-slate-400">Zero double bookings</p>
              </div>
              <div className="p-3.5 rounded-2xl bg-slate-900 border border-slate-800 text-left">
                <Clock className="w-5 h-5 text-teal-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Live AI Wait Times</p>
                <p className="text-[11px] text-slate-400">Hybrid ML/DL queue sync</p>
              </div>
              <div className="p-3.5 rounded-2xl bg-slate-900 border border-slate-800 text-left">
                <ShieldCheck className="w-5 h-5 text-cyan-400 mb-1.5" />
                <p className="text-xs font-bold text-white">Hospital Isolation</p>
                <p className="text-[11px] text-slate-400">Multi-receptionist audit</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6 w-full max-w-md mx-auto">
            <form onSubmit={handleLogin} className="bg-white text-slate-900 rounded-3xl p-7 shadow-2xl space-y-5 border border-slate-200">
              <div>
                <p className="text-[11px] font-black uppercase tracking-wider text-cyan-700">Authorized Desk Sign In</p>
                <h2 className="text-xl font-black text-slate-950 mt-0.5">Receptionist Portal</h2>
              </div>

              {errorMessage && (
                <div className="rounded-2xl bg-rose-50 border border-rose-200 p-3 text-xs font-bold text-rose-800 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{errorMessage}</span>
                </div>
              )}

              <div className="space-y-3 text-xs">
                <label className="block font-bold text-slate-700">
                  Receptionist ID or Username
                  <div className="relative mt-1">
                    <UserCheck className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                    <input
                      required
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="e.g. REC1001 or rec_kmch_1"
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm"
                    />
                  </div>
                </label>

                <label className="block font-bold text-slate-700">
                  Password
                  <div className="relative mt-1">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                    <input
                      required
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter staff password"
                      className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-slate-300 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-700"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </label>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-3 rounded-xl bg-cyan-700 hover:bg-cyan-800 text-white font-black text-sm flex items-center justify-center gap-2 shadow-lg"
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Activity className="w-4 h-4" />}
                <span>{loading ? "Signing In..." : "Access Front Desk"}</span>
              </button>

              <div className="pt-3 border-t border-slate-100 space-y-2">
                <p className="text-[10px] font-black uppercase tracking-wider text-slate-400">Quick Hospital Counter Fill</p>
                <div className="grid grid-cols-3 gap-1.5 text-[11px]">
                  <button type="button" onClick={() => fillDemo("REC1001")} className="px-2 py-1.5 rounded-xl bg-cyan-50 hover:bg-cyan-100 text-cyan-900 font-bold border border-cyan-200">
                    KMCH A1
                  </button>
                  <button type="button" onClick={() => fillDemo("REC1002")} className="px-2 py-1.5 rounded-xl bg-cyan-50 hover:bg-cyan-100 text-cyan-900 font-bold border border-cyan-200">
                    KMCH A2
                  </button>
                  <button type="button" onClick={() => fillDemo("REC1003")} className="px-2 py-1.5 rounded-xl bg-cyan-50 hover:bg-cyan-100 text-cyan-900 font-bold border border-cyan-200">
                    PSG B1
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      </main>
    </div>
  );
}
