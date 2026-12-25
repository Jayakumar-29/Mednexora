"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  MapPin,
  LogOut,
  User,
  Shield,
  Stethoscope,
  ChevronDown,
  PhoneCall,
  Menu,
  X,
  CalendarDays,
  LayoutDashboard,
  FileText,
  MessageSquare,
  Search,
  Clock,
  Camera,
  Globe,
  Loader2,
} from "lucide-react";
import { AuthResponse } from "@/types";
import { clearAuthSession } from "@/lib/auth";
import { useLanguage } from "@/components/LanguageProvider";

interface NavbarProps {
  user?: AuthResponse | null;
  currentLocation?: string | null;
  onOpenLocationModal?: () => void;
  showEmergencyShortcut?: boolean;
}

export default function Navbar({
  user,
  currentLocation,
  onOpenLocationModal,
  showEmergencyShortcut = true,
}: NavbarProps) {
  const router = useRouter();
  const [profileOpen, setProfileOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const { languageMeta, isTranslating, openPreferenceModal } = useLanguage();

  const handleLogout = () => {
    const role = user?.role;
    clearAuthSession();
    if (role === "doctor") {
      router.push("/doctor/login");
    } else if (role === "admin") {
      router.push("/admin/login");
    } else if (role === "receptionist") {
      router.push("/receptionist/login");
    } else {
      router.push("/login");
    }
  };

  const getRoleBadge = (role?: string) => {
    switch (role) {
      case "doctor":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-200">
            <Stethoscope className="w-3 h-3" /> Doctor
          </span>
        );
      case "receptionist":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-cyan-100 text-cyan-800 border border-cyan-200">
            <User className="w-3 h-3" /> Receptionist
          </span>
        );
      case "admin":
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-purple-100 text-purple-800 border border-purple-200">
            <Shield className="w-3 h-3" /> Admin
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-100 text-sky-800 border border-sky-200">
            <User className="w-3 h-3" /> Patient
          </span>
        );
    }
  };

  return (
    <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-slate-200 shadow-xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Brand */}
          <div className="flex items-center gap-3">
            <Link
              href={user?.role === "patient" ? "/patient" : user?.role === "doctor" ? "/doctor" : user?.role === "receptionist" ? "/receptionist" : user?.role === "admin" ? "/admin" : "/"}
              className="flex items-center gap-2 group"
            >
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-sky-600 to-teal-500 flex items-center justify-center text-white shadow-md shadow-sky-500/20 group-hover:scale-105 transition-transform duration-200">
                <Activity className="w-6 h-6 stroke-[2.5]" />
              </div>
              <div>
                <span className="text-xl font-bold tracking-tight bg-gradient-to-r from-sky-700 via-sky-600 to-teal-600 bg-clip-text text-transparent">
                  MedNexora
                </span>
                <span className="hidden sm:block text-[10px] uppercase tracking-wider font-semibold text-slate-400">
                  Patient Assistance System
                </span>
              </div>
            </Link>
          </div>

          {/* Center: Location Indicator (when logged in as patient) */}
          {user && user.role === "patient" && (
            <div className="hidden md:flex items-center">
              <button
                type="button"
                onClick={onOpenLocationModal}
                className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-100 hover:bg-slate-200/80 text-slate-700 text-sm font-medium border border-slate-200/80 transition-colors"
                title="Click to change location"
              >
                <MapPin className="w-4 h-4 text-sky-600" />
                <span suppressHydrationWarning className="truncate max-w-[180px]">
                  {currentLocation || "Location Not Set"}
                </span>
                <span className="text-xs text-sky-600 font-semibold underline underline-offset-2 ml-1">
                  Change
                </span>
              </button>
            </div>
          )}

          {/* Right Navigation */}
          <div className="hidden md:flex items-center gap-3">
            {/* Global 29-Language Preference Button */}
            <button
              type="button"
              data-no-translate="true"
              onClick={openPreferenceModal}
              title="Choose app & AI language (29 Indian languages)"
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-200 bg-sky-50/90 hover:bg-sky-100 px-3 py-1.5 text-xs font-bold text-sky-900 transition-colors shadow-2xs"
            >
              {isTranslating ? (
                <Loader2 className="w-3.5 h-3.5 text-teal-600 animate-spin" />
              ) : (
                <Globe className="w-3.5 h-3.5 text-sky-600" />
              )}
              <span>{languageMeta.nativeName}</span>
              <span className="text-[10px] font-semibold text-sky-700">
                ({languageMeta.name})
              </span>
            </button>

            {/* Emergency Access Button */}
            {showEmergencyShortcut && (
              <Link
                href="/emergency"
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold tracking-wide uppercase transition-all duration-200 hover:shadow-xs"
              >
                <PhoneCall className="w-3.5 h-3.5 text-rose-600 animate-pulse" />
                Emergency Help
              </Link>
            )}

            {user?.role === "patient" && (
              <div className="flex items-center gap-2">
                <Link
                  href="/patient/dashboard"
                  className="flex items-center gap-1.5 rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 text-xs font-bold text-teal-800 transition-all hover:border-teal-300 hover:bg-teal-100 shadow-xs"
                >
                  <LayoutDashboard className="h-3.5 w-3.5 text-teal-600" />
                  <span>Patient Dashboard</span>
                </Link>
                <Link
                  href="/patient"
                  className="flex items-center gap-1.5 rounded-lg border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-bold text-sky-800 transition-all hover:border-sky-300 hover:bg-sky-100"
                >
                  <Search className="h-3.5 w-3.5 text-sky-600" />
                  <span>Book Hospitals</span>
                </Link>
              </div>
            )}

            {user?.role === "doctor" && (
              <Link
                href="/doctor"
                className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-bold text-emerald-800 transition-all hover:border-emerald-300 hover:bg-emerald-100"
              >
                <Stethoscope className="h-3.5 w-3.5" />
                Doctor Portal
              </Link>
            )}

            {user?.role === "admin" && (
              <Link
                href="/admin"
                className="flex items-center gap-2 rounded-lg border border-purple-200 bg-purple-50 px-3 py-1.5 text-xs font-bold text-purple-800 transition-all hover:border-purple-300 hover:bg-purple-100"
              >
                <Shield className="h-3.5 w-3.5" />
                Admin Console
              </Link>
            )}

            {user ? (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setProfileOpen(!profileOpen)}
                  className="flex items-center gap-2.5 px-3 py-1.5 rounded-lg hover:bg-slate-100 border border-transparent hover:border-slate-200 transition-colors"
                >
                  <div className="w-8 h-8 rounded-full bg-sky-100 border border-sky-300 text-sky-700 flex items-center justify-center font-bold text-sm">
                    {(user.full_name || user.username).charAt(0).toUpperCase()}
                  </div>
                  <div className="text-left">
                    <p className="text-xs font-semibold text-slate-800 leading-tight">
                      {user.full_name || user.username}
                    </p>
                    <div className="mt-0.5">{getRoleBadge(user.role)}</div>
                  </div>
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                </button>

                {/* Dropdown Menu */}
                {profileOpen && (
                  <div className="absolute right-0 mt-2 w-56 bg-white rounded-xl shadow-lg border border-slate-100 py-1.5 z-50 animate-in fade-in slide-in-from-top-2 duration-150">
                    <div className="px-4 py-2 border-b border-slate-100">
                      <p className="text-xs text-slate-400 font-medium">Signed in as</p>
                      <p className="text-sm font-semibold text-slate-800 truncate">
                        {user.username}
                      </p>
                    </div>

                    {user.role === "patient" && (
                      <div className="py-1">
                        <Link
                          href="/patient/dashboard"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-bold text-teal-800 hover:bg-teal-50 flex items-center gap-2"
                        >
                          <LayoutDashboard className="w-3.5 h-3.5 text-teal-600" />
                          <span>Patient Dashboard</span>
                        </Link>

                        <Link
                          href="/patient"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-medium text-slate-700 hover:bg-sky-50 flex items-center gap-2"
                        >
                          <Search className="w-3.5 h-3.5 text-sky-600" />
                          <span>Find & Book Hospitals</span>
                        </Link>

                        <Link
                          href="/patient/dashboard#waiting_time"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-medium text-slate-700 hover:bg-amber-50 flex items-center gap-2"
                        >
                          <Clock className="w-3.5 h-3.5 text-amber-600" />
                          <span>Waiting Time Prediction</span>
                        </Link>

                        <Link
                          href="/patient/dashboard#converter"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-medium text-slate-700 hover:bg-teal-50 flex items-center gap-2"
                        >
                          <Camera className="w-3.5 h-3.5 text-teal-600" />
                          <span>NexoraLens AI™ (Rx Digitizer)</span>
                        </Link>

                        <Link
                          href="/patient/dashboard#prescriptions"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-medium text-slate-700 hover:bg-indigo-50 flex items-center gap-2"
                        >
                          <FileText className="w-3.5 h-3.5 text-indigo-600" />
                          <span>Digital Prescriptions</span>
                        </Link>

                        <Link
                          href="/patient/dashboard#feedback"
                          onClick={() => setProfileOpen(false)}
                          className="w-full text-left px-4 py-2 text-xs font-medium text-slate-700 hover:bg-emerald-50 flex items-center gap-2"
                        >
                          <MessageSquare className="w-3.5 h-3.5 text-emerald-600" />
                          <span>Feedback & Reviews</span>
                        </Link>

                        <div className="my-1 border-t border-slate-100" />

                        {onOpenLocationModal && (
                          <button
                            type="button"
                            onClick={() => {
                              setProfileOpen(false);
                              onOpenLocationModal();
                            }}
                            className="w-full text-left px-4 py-2 text-xs text-slate-700 hover:bg-slate-50 flex items-center gap-2"
                          >
                            <MapPin className="w-3.5 h-3.5 text-slate-500" />
                            Update Location
                          </button>
                        )}
                        <button
                          type="button"
                          data-no-translate="true"
                          onClick={() => {
                            setProfileOpen(false);
                            openPreferenceModal();
                          }}
                          className="w-full text-left px-4 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-50 flex items-center gap-2"
                        >
                          <Globe className="w-3.5 h-3.5 text-sky-600" />
                          <span>Language: {languageMeta.nativeName} ({languageMeta.name})</span>
                        </button>
                      </div>
                    )}

                    {user.role === "doctor" && (
                      <Link
                        href="/doctor"
                        onClick={() => setProfileOpen(false)}
                        className="w-full text-left px-4 py-2 text-xs text-slate-700 hover:bg-slate-50 flex items-center gap-2"
                      >
                        <Stethoscope className="w-3.5 h-3.5 text-emerald-600" />
                        Doctor Portal
                      </Link>
                    )}

                    {user.role === "admin" && (
                      <Link
                        href="/admin"
                        onClick={() => setProfileOpen(false)}
                        className="w-full text-left px-4 py-2 text-xs text-slate-700 hover:bg-slate-50 flex items-center gap-2"
                      >
                        <Shield className="w-3.5 h-3.5 text-purple-600" />
                        Admin Console
                      </Link>
                    )}

                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full text-left px-4 py-2 text-xs text-rose-600 hover:bg-rose-50 flex items-center gap-2 font-medium"
                    >
                      <LogOut className="w-3.5 h-3.5" />
                      Sign Out
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <Link
                  href="/login"
                  className="px-4 py-2 text-sm font-medium text-slate-700 hover:text-sky-700 transition-colors"
                >
                  Sign In
                </Link>
                <Link
                  href="/register"
                  className="px-4 py-2 text-sm font-medium text-white bg-sky-600 hover:bg-sky-700 rounded-lg shadow-sm transition-colors"
                >
                  Register
                </Link>
              </div>
            )}
          </div>

          {/* Mobile menu button */}
          <div className="flex md:hidden items-center gap-2">
            <button
              type="button"
              data-no-translate="true"
              onClick={openPreferenceModal}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1.5 text-[11px] font-bold text-sky-900"
              title="Language Preference"
            >
              <Globe className="w-3.5 h-3.5 text-sky-600" />
              <span>{languageMeta.nativeName}</span>
            </button>
            <Link
              href="/emergency"
              className="p-2 rounded-lg bg-rose-50 text-rose-600 border border-rose-200"
              title="Emergency"
            >
              <PhoneCall className="w-5 h-5 animate-pulse" />
            </Link>
            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 rounded-lg text-slate-600 hover:bg-slate-100"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="md:hidden border-t border-slate-200 bg-white px-4 pt-2 pb-4 space-y-3">
          {user ? (
            <div className="space-y-2">
              <div className="flex items-center justify-between py-2 border-b border-slate-100">
                <div>
                  <p className="font-semibold text-slate-800 text-sm">
                    {user.full_name || user.username}
                  </p>
                  <p className="text-xs text-slate-500">@{user.username}</p>
                </div>
                {getRoleBadge(user.role)}
              </div>

              {user.role === "patient" && (
                <div className="space-y-1 py-1.5 border-b border-slate-100">
                  <Link
                    href="/patient/dashboard"
                    onClick={() => setMobileMenuOpen(false)}
                    className="w-full flex items-center gap-2.5 px-2 py-2 text-xs font-bold text-teal-800 bg-teal-50 rounded-lg"
                  >
                    <LayoutDashboard className="w-4 h-4 text-teal-600" />
                    Patient Dashboard
                  </Link>
                  <Link
                    href="/patient"
                    onClick={() => setMobileMenuOpen(false)}
                    className="w-full flex items-center gap-2.5 px-2 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <Search className="w-4 h-4 text-sky-600" />
                    Find & Book Hospitals
                  </Link>
                  <Link
                    href="/patient/dashboard#converter"
                    onClick={() => setMobileMenuOpen(false)}
                    className="w-full flex items-center gap-2.5 px-2 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <Camera className="w-4 h-4 text-teal-600" />
                    NexoraLens AI™ (Rx Digitizer)
                  </Link>
                  <Link
                    href="/patient/dashboard#prescriptions"
                    onClick={() => setMobileMenuOpen(false)}
                    className="w-full flex items-center gap-2.5 px-2 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <FileText className="w-4 h-4 text-indigo-600" />
                    Digital Prescriptions
                  </Link>
                  <Link
                    href="/patient/dashboard#feedback"
                    onClick={() => setMobileMenuOpen(false)}
                    className="w-full flex items-center gap-2.5 px-2 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 rounded-lg"
                  >
                    <MessageSquare className="w-4 h-4 text-emerald-600" />
                    Feedback & Reviews
                  </Link>
                </div>
              )}

              {user.role === "patient" && (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    onOpenLocationModal?.();
                  }}
                  className="w-full flex items-center justify-between py-2 text-sm text-slate-700"
                >
                  <span suppressHydrationWarning className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-sky-600" />
                    {currentLocation || "Set Location"}
                  </span>
                  <span className="text-xs text-sky-600 font-semibold">Change</span>
                </button>
              )}

              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2 py-2 text-sm text-rose-600 font-medium"
              >
                <LogOut className="w-4 h-4" />
                Sign Out
              </button>
            </div>
          ) : (
            <div className="flex flex-col gap-2 pt-2">
              <Link
                href="/login"
                className="w-full text-center py-2.5 rounded-lg border border-slate-200 text-slate-700 font-medium text-sm"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="w-full text-center py-2.5 rounded-lg bg-sky-600 text-white font-medium text-sm"
              >
                Register as Patient
              </Link>
            </div>
          )}
        </div>
      )}
    </header>
  );
}
