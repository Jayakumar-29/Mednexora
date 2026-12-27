"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Building2,
  ClipboardList,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Shield,
  Stethoscope,
  UserCheck,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser, setAuthSession } from "@/lib/auth";

type StaffRole = "doctor" | "admin" | "receptionist";

const STAFF_ROLES_META: Record<
  StaffRole,
  {
    label: string;
    title: string;
    subtitle: string;
    idLabel: string;
    placeholder: string;
    badgeClass: string;
    activeTabClass: string;
    buttonClass: string;
    icon: any;
    demos: Array<{ label: string; user: string; pass: string }>;
  }
> = {
  doctor: {
    label: "Doctor",
    title: "Doctor Portal",
    subtitle: "Manage consultations, live queues, schedules, AI waiting-time & e-Rx.",
    idLabel: "Doctor ID / Username",
    placeholder: "e.g. DOC1001 or dr.sharma",
    badgeClass: "bg-emerald-50 text-emerald-700 border-emerald-200",
    activeTabClass: "bg-white text-emerald-700 shadow-xs border border-emerald-200/70",
    buttonClass: "from-emerald-700 to-teal-700 hover:from-emerald-800 hover:to-teal-800 shadow-emerald-700/20",
    icon: Stethoscope,
    demos: [
      { label: "Dr. Sharma (DOC1001)", user: "DOC1001", pass: "DoctorPassword123!" },
      { label: "Dr. Anita (DOC1002)", user: "DOC1002", pass: "DoctorPassword123!" },
      { label: "Dr. Kumar (DOC1003)", user: "DOC1003", pass: "DoctorPassword123!" },
    ],
  },
  admin: {
    label: "Admin",
    title: "Admin Console",
    subtitle: "Oversee hospitals, doctor verification, AI monitoring, audits & reports.",
    idLabel: "Admin Username",
    placeholder: "e.g. admin",
    badgeClass: "bg-violet-50 text-violet-700 border-violet-200",
    activeTabClass: "bg-white text-violet-700 shadow-xs border border-violet-200/70",
    buttonClass: "from-violet-700 to-indigo-800 hover:from-violet-800 hover:to-indigo-900 shadow-violet-700/20",
    icon: Shield,
    demos: [{ label: "Platform Admin (admin)", user: "admin", pass: "AdminPassword123!" }],
  },
  receptionist: {
    label: "Receptionist",
    title: "Receptionist Desk",
    subtitle: "Coordinate walk-ins, check-ins, payment verification & live queues.",
    idLabel: "Receptionist ID / Username",
    placeholder: "e.g. REC1001 or rec_kmch_1",
    badgeClass: "bg-cyan-50 text-cyan-800 border-cyan-200",
    activeTabClass: "bg-white text-cyan-800 shadow-xs border border-cyan-200/70",
    buttonClass: "from-cyan-700 to-teal-700 hover:from-cyan-800 hover:to-teal-800 shadow-cyan-700/20",
    icon: ClipboardList,
    demos: [
      { label: "KMCH A1 (REC1001)", user: "REC1001", pass: "ReceptionPassword123!" },
      { label: "KMCH A2 (REC1002)", user: "REC1002", pass: "ReceptionPassword123!" },
      { label: "PSG B1 (REC1003)", user: "REC1003", pass: "ReceptionPassword123!" },
    ],
  },
};

function HospitalStaffLoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialRoleParam = searchParams.get("role")?.toLowerCase();
  const defaultRole: StaffRole =
    initialRoleParam === "admin" || initialRoleParam === "receptionist" || initialRoleParam === "doctor"
      ? initialRoleParam
      : "doctor";

  const [selectedRole, setSelectedRole] = useState<StaffRole>(defaultRole);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    const param = searchParams.get("role")?.toLowerCase();
    if (param === "doctor" || param === "admin" || param === "receptionist") {
      setSelectedRole(param);
    }
  }, [searchParams]);

  // Auto-forward already authenticated hospital staff straight to their portal
  useEffect(() => {
    const token = getStoredToken();
    const user = getStoredUser();
    if (!token || !user) return;
    if (user.role === "doctor") router.replace("/doctor");
    else if (user.role === "admin") router.replace("/admin");
    else if (user.role === "receptionist") router.replace("/receptionist");
  }, [router]);

  const meta = STAFF_ROLES_META[selectedRole];
  const ActiveIcon = meta.icon;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMessage("Please enter your staff ID/username and password.");
      return;
    }

    setLoading(true);
    setErrorMessage(null);
    try {
      const response = await api.hospitalLogin({
        username: username.trim(),
        password: password.trim(),
        role: selectedRole,
      });

      setAuthSession(response);

      // Role-based automatic routing from verified server JWT role
      if (response.role === "doctor") {
        router.push("/doctor");
      } else if (response.role === "admin") {
        router.push("/admin");
      } else if (response.role === "receptionist") {
        router.push("/receptionist");
      } else {
        setErrorMessage("This portal is exclusively for hospital staff. Please use the Patient Login page.");
      }
    } catch (err: any) {
      setErrorMessage(err?.message || "Invalid hospital staff credentials.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar showEmergencyShortcut={true} />

      <main className="relative flex-1 overflow-hidden p-4 sm:p-6 lg:p-10 flex items-center justify-center">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_15%_15%,rgba(13,148,136,.12),transparent_28rem),radial-gradient(circle_at_85%_85%,rgba(79,70,229,.10),transparent_28rem)]" />

        <div className="relative w-full max-w-6xl grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          {/* Left Hospital Operations Hub */}
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-slate-900 text-teal-300 text-xs font-bold shadow-sm">
              <Building2 className="w-4 h-4" />
              <span>MedNexora · Unified Hospital Staff Gateway</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black text-slate-900 tracking-tight leading-tight">
              One secure login for your entire{" "}
              <span className="bg-gradient-to-r from-emerald-700 via-teal-600 to-indigo-700 bg-clip-text text-transparent">
                hospital team.
              </span>
            </h1>

            <p className="text-sm sm:text-base text-slate-600 leading-relaxed max-w-xl">
              Doctors, Administrators, and Receptionists sign in here. Role-based authorization verifies your credentials and opens your assigned workspace automatically.
            </p>

            {/* Interactive Role Cards */}
            <div className="space-y-3 pt-1">
              {(["doctor", "admin", "receptionist"] as StaffRole[]).map((r) => {
                const info = STAFF_ROLES_META[r];
                const Icon = info.icon;
                const active = selectedRole === r;
                return (
                  <button
                    key={r}
                    type="button"
                    onClick={() => {
                      setSelectedRole(r);
                      setErrorMessage(null);
                    }}
                    className={`w-full p-4 rounded-2xl border text-left transition-all flex items-start gap-4 ${
                      active
                        ? "bg-white border-slate-900 shadow-md shadow-slate-200/70"
                        : "bg-white/70 border-slate-200 hover:bg-white hover:border-slate-300"
                    }`}
                  >
                    <div
                      className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${info.badgeClass}`}
                    >
                      <Icon className="w-5 h-5" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-extrabold text-slate-900">{info.title}</p>
                        {active && (
                          <span className="text-[10px] font-black uppercase tracking-wider text-teal-700">
                            Selected
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5 leading-snug">{info.subtitle}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right Unified Staff Sign-In Card */}
          <div className="lg:col-span-6 w-full max-w-md mx-auto space-y-4">
            {/* Segmented Role Selector */}
            <div className="bg-slate-200/70 p-1.5 rounded-2xl grid grid-cols-3 gap-1 border border-slate-200">
              {(["doctor", "admin", "receptionist"] as StaffRole[]).map((r) => {
                const info = STAFF_ROLES_META[r];
                const Icon = info.icon;
                const active = selectedRole === r;
                return (
                  <button
                    key={r}
                    type="button"
                    onClick={() => {
                      setSelectedRole(r);
                      setErrorMessage(null);
                    }}
                    className={`py-2 px-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                      active ? info.activeTabClass : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    <span className="truncate">{info.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="bg-white rounded-3xl p-7 sm:p-8 shadow-xl shadow-slate-200/60 border border-slate-200/90 space-y-5">
              <div>
                <div className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide ${meta.badgeClass}`}>
                  <ActiveIcon className="w-3.5 h-3.5" />
                  <span>Role-Based Staff Access</span>
                </div>
                <h2 className="text-2xl font-extrabold text-slate-900 mt-3 tracking-tight">
                  Hospital Staff Sign In
                </h2>
                <p className="text-xs text-slate-500 mt-1">
                  Enter your credentials — we route you automatically to your authorized portal.
                </p>
              </div>

              {errorMessage && (
                <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5" />
                  <div className="space-y-1">
                    <p className="leading-snug">{errorMessage}</p>
                    {errorMessage.toLowerCase().includes("patient") && (
                      <Link href="/login" className="inline-flex font-bold text-sky-700 underline">
                        Go to Patient Sign In →
                      </Link>
                    )}
                  </div>
                </div>
              )}

              <form onSubmit={handleLogin} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
                    {meta.idLabel}
                  </label>
                  <div className="relative">
                    <UserCheck className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5 pointer-events-none" />
                    <input
                      type="text"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder={meta.placeholder}
                      required
                      className="w-full pl-10 pr-4 py-3 rounded-xl border border-slate-300 text-sm text-slate-900 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5 pointer-events-none" />
                    <input
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••••"
                      required
                      className="w-full pl-10 pr-10 py-3 rounded-xl border border-slate-300 text-sm text-slate-900 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className={`w-full mt-2 py-3.5 px-4 rounded-xl text-white font-bold text-sm shadow-md transition-all flex items-center justify-center gap-2 bg-gradient-to-r disabled:opacity-70 ${meta.buttonClass}`}
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Verifying role &amp; access...</span>
                    </>
                  ) : (
                    <>
                      <span>Sign In to {meta.title}</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </form>

              {/* Quick Demo Credentials for Active Role */}
              <div className="pt-4 border-t border-slate-100">
                <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-2 text-center">
                  Quick {meta.label} Test Accounts
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2">
                  {meta.demos.map((demo) => (
                    <button
                      key={demo.user}
                      type="button"
                      onClick={() => {
                        setUsername(demo.user);
                        setPassword(demo.pass);
                        setErrorMessage(null);
                      }}
                      className={`text-[11px] px-2.5 py-1.5 rounded-lg border font-semibold transition-colors ${meta.badgeClass} hover:opacity-90`}
                    >
                      {demo.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100 text-center">
                <p className="text-xs text-slate-500">
                  Are you a patient?{" "}
                  <Link href="/login" className="text-sky-700 hover:underline font-bold">
                    Go to Patient Sign In →
                  </Link>
                </p>
              </div>
            </div>
          </div>
        </div>
      </main>

      <footer className="py-5 text-center text-xs text-slate-400 border-t border-slate-200 bg-white/60">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-500">
            <Activity className="w-3.5 h-3.5 text-teal-600" />
            MedNexora Hospital Staff Portal · Role-Based Access Control
          </span>
          <Link href="/login" className="text-sky-700 hover:underline font-medium">
            Patient Login (/login)
          </Link>
        </div>
      </footer>
    </div>
  );
}

export default function HospitalLoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-500 text-xs font-semibold">
          Loading Hospital Staff Portal...
        </div>
      }
    >
      <HospitalStaffLoginContent />
    </Suspense>
  );
}
