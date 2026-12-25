"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  User,
  Stethoscope,
  Shield,
  Lock,
  ArrowRight,
  AlertCircle,
  Loader2,
  Check,
  Eye,
  EyeOff,
} from "lucide-react";
import { api } from "@/services/api";
import { setAuthSession } from "@/lib/auth";
import EmergencyButton from "@/components/EmergencyButton";
import { UserRole } from "@/types";

interface LoginFormProps {
  role?: UserRole;
  lockRole?: boolean;
}

export default function LoginForm({ role = "patient", lockRole = false }: LoginFormProps) {
  const router = useRouter();
  const [selectedRole, setSelectedRole] = useState<UserRole>(role);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Quick test fill credentials
  const fillTestCredentials = (targetRole: UserRole, targetUser?: string) => {
    setSelectedRole(targetRole);
    setErrorMessage(null);
    if (targetRole === "patient") {
      setUsername("patient_demo");
      setPassword("PatientPassword123!");
    } else if (targetRole === "doctor") {
      setUsername(targetUser || "DOC1001");
      setPassword("DoctorPassword123!");
    } else if (targetRole === "admin") {
      setUsername("admin");
      setPassword("AdminPassword123!");
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) {
      setErrorMessage("Please enter both username/ID and password.");
      return;
    }

    setLoading(true);
    setErrorMessage(null);

    try {
      const response = await api.login({
        username: username.trim(),
        password: password.trim(),
        role: selectedRole,
      });

      // Save auth session in storage
      setAuthSession(response);

      // Routing based on role and location status
      if (response.role === "patient") {
        if (!response.is_location_set) {
          router.push("/patient?setup_location=true");
        } else {
          router.push("/patient");
        }
      } else if (response.role === "doctor") {
        router.push("/doctor");
      } else if (response.role === "admin") {
        router.push("/admin");
      }
    } catch (err: any) {
      setErrorMessage(
        err.message || "Failed to sign in. Please verify your credentials."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-md mx-auto space-y-6">
      {!lockRole && <div className="bg-slate-100/90 p-1.5 rounded-2xl flex items-center justify-between border border-slate-200/80">
        <button
          type="button"
          onClick={() => {
            setSelectedRole("patient");
            setErrorMessage(null);
          }}
          className={`flex-1 py-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all duration-200 ${
            selectedRole === "patient"
              ? "bg-white text-sky-700 shadow-xs"
              : "text-slate-500 hover:text-slate-900"
          }`}
        >
          <User className="w-3.5 h-3.5" />
          Patient
        </button>

        <button
          type="button"
          onClick={() => {
            setSelectedRole("doctor");
            setErrorMessage(null);
          }}
          className={`flex-1 py-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all duration-200 ${
            selectedRole === "doctor"
              ? "bg-white text-emerald-700 shadow-xs"
              : "text-slate-500 hover:text-slate-900"
          }`}
        >
          <Stethoscope className="w-3.5 h-3.5" />
          Doctor
        </button>

        <button
          type="button"
          onClick={() => {
            setSelectedRole("admin");
            setErrorMessage(null);
          }}
          className={`flex-1 py-2 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all duration-200 ${
            selectedRole === "admin"
              ? "bg-white text-purple-700 shadow-xs"
              : "text-slate-500 hover:text-slate-900"
          }`}
        >
          <Shield className="w-3.5 h-3.5" />
          Admin
        </button>
      </div>}

      {/* Main Login Card */}
      <div className="bg-white rounded-3xl p-7 sm:p-8 shadow-xl shadow-slate-200/50 border border-slate-200/80">
        <div className="text-left mb-6">
          {lockRole && <div className={`mb-3 inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide ${selectedRole === "patient" ? "border-sky-200 bg-sky-50 text-sky-700" : selectedRole === "doctor" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-violet-200 bg-violet-50 text-violet-700"}`}>
            {selectedRole === "patient" ? <User className="h-3.5 w-3.5" /> : selectedRole === "doctor" ? <Stethoscope className="h-3.5 w-3.5" /> : <Shield className="h-3.5 w-3.5" />}
            Secure {selectedRole} access
          </div>}
          <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">
            {selectedRole === "patient"
              ? "Patient Sign In"
              : selectedRole === "doctor"
              ? "Doctor Portal Access"
              : "Administrator Console"}
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            {selectedRole === "patient"
              ? "Enter your MedNexora account credentials to access care."
              : selectedRole === "doctor"
              ? "Sign in with your authorized Doctor ID or staff username."
              : "System administration and clinical directory management."}
          </p>
        </div>

        {errorMessage && (
          <div className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2 animate-in fade-in">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5" />
            <span className="leading-snug">{errorMessage}</span>
          </div>
        )}

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
              {selectedRole === "doctor"
                ? "Doctor ID / Username"
                : selectedRole === "admin"
                ? "Admin ID / Username"
                : "Username or Mobile Number"}
            </label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                <User className="w-4 h-4" />
              </div>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={
                  selectedRole === "doctor"
                    ? "e.g. DOC1001 or dr.sharma"
                    : selectedRole === "admin"
                    ? "e.g. admin"
                    : "e.g. patient_demo or 9876543210"
                }
                required
                className="w-full pl-10 pr-4 py-3 rounded-xl border border-slate-300 text-sm text-slate-900 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-sky-500 focus:border-sky-500 transition-colors"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
              Password
            </label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                <Lock className="w-4 h-4" />
              </div>
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                required
                className="w-full pl-10 pr-10 py-3 rounded-xl border border-slate-300 text-sm text-slate-900 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-sky-500 focus:border-sky-500 transition-colors"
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
            className={`w-full mt-2 py-3.5 px-4 rounded-xl text-white font-bold text-sm shadow-md transition-all duration-200 flex items-center justify-center gap-2 hover:scale-[1.01] active:scale-[0.99] disabled:opacity-70 ${
              selectedRole === "doctor"
                ? "bg-gradient-to-r from-emerald-700 to-teal-700 hover:from-emerald-800 hover:to-teal-800 shadow-emerald-700/20"
                : selectedRole === "admin"
                ? "bg-gradient-to-r from-violet-700 to-indigo-800 hover:from-violet-800 hover:to-indigo-900 shadow-violet-700/20"
                : "bg-gradient-to-r from-sky-600 to-teal-600 hover:from-sky-700 hover:to-teal-700 shadow-sky-600/20"
            }`}
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Authenticating...</span>
              </>
            ) : (
              <>
                <span>Sign In to {selectedRole === "doctor" ? "Doctor Portal" : selectedRole === "admin" ? "Admin Console" : "Patient Account"}</span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </form>

        {/* New Patient Register Section */}
        {selectedRole === "patient" && (
          <div className="mt-6 pt-5 border-t border-slate-100 text-center">
            <p className="text-xs text-slate-600 font-medium">
              New Patient?{" "}
              <Link
                href="/register"
                className="text-sky-600 hover:text-sky-700 font-bold hover:underline ml-1"
              >
                Register Here
              </Link>
            </p>
          </div>
        )}

        {/* Quick Demo Credentials Autofill Helper */}
        <div className="mt-5 pt-4 border-t border-slate-100">
          <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-2 text-center">
            Quick Test Accounts (Click to Fill)
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2">
            {selectedRole === "patient" && (
              <button
                type="button"
                onClick={() => fillTestCredentials("patient")}
                className="text-[11px] px-3 py-1.5 rounded-lg bg-sky-50 hover:bg-sky-100 text-sky-700 font-medium border border-sky-200 transition-colors"
              >
                Demo Patient (patient_demo)
              </button>
            )}

            {selectedRole === "doctor" && (
              <>
                <button
                  type="button"
                  onClick={() => fillTestCredentials("doctor", "DOC1001")}
                  className="text-[11px] px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-medium border border-emerald-200 transition-colors"
                >
                  Dr. Sharma (DOC1001)
                </button>
                <button
                  type="button"
                  onClick={() => fillTestCredentials("doctor", "DOC1002")}
                  className="text-[11px] px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-medium border border-emerald-200 transition-colors"
                >
                  Dr. Anita (DOC1002)
                </button>
                <button
                  type="button"
                  onClick={() => fillTestCredentials("doctor", "DOC1003")}
                  className="text-[11px] px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 font-medium border border-emerald-200 transition-colors"
                >
                  Dr. Kumar (DOC1003)
                </button>
              </>
            )}

            {selectedRole === "admin" && (
              <button
                type="button"
                onClick={() => fillTestCredentials("admin")}
                className="text-[11px] px-3 py-1.5 rounded-lg bg-purple-50 hover:bg-purple-100 text-purple-700 font-medium border border-purple-200 transition-colors"
              >
                Platform Admin (admin)
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Emergency Option Below Login Section (Patient Portal Only) */}
      {selectedRole === "patient" && <EmergencyButton variant="banner" />}
    </div>
  );
}
