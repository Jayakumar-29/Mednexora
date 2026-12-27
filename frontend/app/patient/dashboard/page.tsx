"use client";

import React, { useState, useEffect, Suspense, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Activity,
  Bell,
  Building2,
  Calendar,
  Clock,
  CreditCard,
  FileSearch,
  FileText,
  Headphones,
  LayoutDashboard,
  MapPin,
  MessageSquare,
  PhoneCall,
  RefreshCw,
  Settings,
  ShieldAlert,
  Sparkles,
  User,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import PatientProfileCard from "@/components/PatientProfileCard";
import TreatmentInformationSection from "@/components/patient/TreatmentInformationSection";
import ComplaintSupportModule from "@/components/patient/ComplaintSupportModule";
import WaitingTimePredictionBar from "@/components/WaitingTimePredictionBar";
import MyAppointments from "@/components/MyAppointments";
import DigitalPrescriptionsList from "@/components/DigitalPrescriptionsList";
import PrescriptionConverter from "@/components/PrescriptionConverter";
import FeedbackAnalysisSection from "@/components/FeedbackAnalysisSection";
import LocationPermission from "@/components/LocationPermission";
import FloatingHelpDesk from "@/components/FloatingHelpDesk";
import MedicalReportAnalyzerModule from "@/components/patient/MedicalReportAnalyzerModule";
import LiveQueueMonitorModule from "@/components/patient/LiveQueueMonitorModule";
import PatientPaymentsBillingModule from "@/components/patient/PatientPaymentsBillingModule";
import {
  FindHospitalsModule,
  PatientNotificationsModule,
  PatientProfileSettingsModule,
} from "@/components/patient/PatientWorkspaceModules";
import { AuthResponse, PatientProfile, Appointment } from "@/types";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser, getStoredLocation, setStoredLocation } from "@/lib/auth";

type PatientModuleId =
  | "dashboard"
  | "find_hospitals"
  | "appointments"
  | "live_queue"
  | "report_analyzer"
  | "prescriptions"
  | "payments"
  | "emergency"
  | "notifications"
  | "profile"
  | "support"
  | "settings";

const PATIENT_SIDEBAR: Array<{ id: PatientModuleId; label: string; icon: any }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "find_hospitals", label: "Find Hospitals", icon: Building2 },
  { id: "appointments", label: "Appointments", icon: Calendar },
  { id: "live_queue", label: "Live Queue", icon: Clock },
  { id: "report_analyzer", label: "Medical Report Analyzer", icon: FileSearch },
  { id: "prescriptions", label: "Prescriptions", icon: FileText },
  { id: "payments", label: "Payments & Billing", icon: CreditCard },
  { id: "emergency", label: "Emergency Assistance", icon: ShieldAlert },
  { id: "notifications", label: "Notifications", icon: Bell },
  { id: "profile", label: "Patient Profile", icon: User },
  { id: "support", label: "Complaint & Support", icon: Headphones },
  { id: "settings", label: "Settings", icon: Settings },
];

function PatientDashboardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [user, setUser] = useState<AuthResponse | null>(null);
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [locationName, setLocationName] = useState<string>("Coimbatore, Tamil Nadu");
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>({ lat: 11.028, lon: 77.004 });
  const [showLocationModal, setShowLocationModal] = useState<boolean>(false);

  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [activeAppointment, setActiveAppointment] = useState<Appointment | null>(null);
  const [reportsCount, setReportsCount] = useState<number>(0);
  const [abnormalCount, setAbnormalCount] = useState<number>(0);
  const [paymentsTotal, setPaymentsTotal] = useState<number>(0);
  const [unreadNotifications, setUnreadNotifications] = useState<number>(0);
  const [emergencies, setEmergencies] = useState<any[]>([]);
  const [doctorClinicalEntries, setDoctorClinicalEntries] = useState<any[]>([]);
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);

  const [activeModule, setActiveModule] = useState<PatientModuleId>("dashboard");

  const loadDashboardData = useCallback(async () => {
    try {
      const [aptsRes, repsRes, payRes, notifRes, emgRes, medRecRes] = await Promise.all([
        api.getMyAppointments().catch(() => []),
        api.getMedicalReports().catch(() => ({ total_reports: 0, total_abnormal_values: 0 })),
        api.getPaymentHistory().catch(() => ({ transactions: [] })),
        api.getPatientNotifications().catch(() => ({ unread_count: 0 })),
        api.getMyEmergencyRequests().catch(() => []),
        api.getPatientMedicalRecords("ALL").catch(() => ({ records: [] })),
      ]);
      const aptList = aptsRes || [];
      setAppointments(aptList);
      setActiveAppointment(
        aptList.find((a) => ["WAITING", "IN_CONSULTATION", "CONFIRMED", "CHECKED_IN"].includes(a.status)) || null
      );
      setReportsCount(repsRes.total_reports || 0);
      setAbnormalCount(repsRes.total_abnormal_values || 0);
      const txs = payRes.transactions || [];
      setPaymentsTotal(txs.length);
      setUnreadNotifications(notifRes.unread_count || 0);
      setEmergencies(emgRes || []);
      setDoctorClinicalEntries(medRecRes?.records || []);
    } catch {
      // gracefully handled
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    const storedUser = getStoredUser();
    if (!token || !storedUser || storedUser.role !== "patient") {
      router.push("/login");
      return;
    }
    setUser(storedUser);
    const cachedLoc = getStoredLocation();
    if (cachedLoc) {
      setLocationName(cachedLoc.name);
      setCoords({ lat: cachedLoc.latitude, lon: cachedLoc.longitude });
    }
    api.getPatientProfile()
      .then((p) => {
        setProfile(p);
        if (p.location) setLocationName(p.location);
        if (p.latitude && p.longitude) setCoords({ lat: p.latitude, lon: p.longitude });
      })
      .catch(() => {});
    loadDashboardData();
  }, [router, refreshTrigger, loadDashboardData]);

  // Preserve hash links (#waiting_time, #converter, #appointments, #prescriptions, #feedback, #info) & ?tab=
  useEffect(() => {
    if (typeof window === "undefined") return;
    const tabParam = searchParams.get("tab") as PatientModuleId | null;
    if (tabParam && PATIENT_SIDEBAR.some((m) => m.id === tabParam)) {
      setActiveModule(tabParam);
      return;
    }
    const hash = window.location.hash.replace("#", "").toLowerCase();
    const mapHash: Record<string, PatientModuleId> = {
      waiting_time: "live_queue",
      appointments: "appointments",
      converter: "prescriptions",
      prescriptions: "prescriptions",
      info: "profile",
      feedback: "appointments",
      reports: "report_analyzer",
      payments: "payments",
      support: "support",
      complaints: "support",
    };
    if (mapHash[hash]) {
      setActiveModule(mapHash[hash]);
    }
  }, [searchParams]);

  const handleLocationConfirmed = (name: string, lat: number, lon: number) => {
    setLocationName(name);
    setCoords({ lat, lon });
    setStoredLocation({ latitude: lat, longitude: lon, name });
    setShowLocationModal(false);
    if (profile) {
      api.updatePatientProfile({ location: name, latitude: lat, longitude: lon }).then(setProfile).catch(() => {});
    }
  };

  const upcomingCount = appointments.filter((a) => ["CONFIRMED", "WAITING", "CHECKED_IN", "IN_CONSULTATION"].includes(a.status)).length;
  const completedAppointments = appointments.filter((a) => a.status === "COMPLETED");

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <Navbar
        user={user}
        currentLocation={locationName}
        onOpenLocationModal={() => setShowLocationModal(true)}
        showEmergencyShortcut={true}
      />

      <div className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* 14-Module Patient Sidebar Navigation */}
        <aside className="lg:col-span-3 xl:col-span-2">
          <div className="sticky top-20 rounded-3xl border border-slate-200 bg-white p-3 shadow-xs space-y-1">
            <div className="px-3 py-2 border-b border-slate-100 mb-1">
              <span className="text-[10px] font-black uppercase tracking-wider text-sky-700">Patient Portal</span>
              <p className="text-xs font-extrabold text-slate-900 truncate">{profile?.full_name || user?.full_name || "Patient Care Hub"}</p>
            </div>
            {PATIENT_SIDEBAR.map((item) => {
              const Icon = item.icon;
              const isActive = activeModule === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveModule(item.id)}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs font-bold transition-all text-left ${
                    isActive
                      ? "bg-slate-900 text-white shadow-sm"
                      : item.id === "emergency"
                      ? "text-rose-700 hover:bg-rose-50"
                      : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-teal-400" : item.id === "emergency" ? "text-rose-600" : "text-slate-400"}`} />
                    <span className="truncate">{item.label}</span>
                  </span>
                  {item.id === "notifications" && unreadNotifications > 0 && (
                    <span className="px-1.5 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-black">{unreadNotifications}</span>
                  )}
                </button>
              );
            })}
          </div>
        </aside>

        {/* Main Workspace Area */}
        <main className="lg:col-span-9 xl:col-span-10 space-y-6">
          {/* Welcome Header */}
          <header className="rounded-3xl bg-gradient-to-r from-slate-900 via-sky-950 to-teal-950 p-5 sm:p-6 text-white shadow-md flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-[10px] font-black uppercase tracking-wider text-teal-300">
                <span>MEDNEXORA PATIENT PORTAL</span>
                <span>·</span>
                <span className="inline-flex items-center gap-1"><MapPin className="w-3 h-3" /> {locationName}</span>
              </div>
              <h1 className="text-xl sm:text-2xl font-black mt-0.5">
                Welcome back, {profile?.full_name || user?.full_name || "Patient"}
              </h1>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link href="/emergency" className="px-3.5 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-black text-xs inline-flex items-center gap-1.5">
                <PhoneCall className="w-4 h-4" /> Emergency 112
              </Link>
              <button type="button" onClick={() => setRefreshTrigger((p) => p + 1)} className="p-2 rounded-xl bg-white/10 hover:bg-white/20" title="Refresh Portal">
                <RefreshCw className="w-4 h-4" />
              </button>
            </div>
          </header>

          {/* MODULE 1: DASHBOARD OVERVIEW */}
          {activeModule === "dashboard" && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <button type="button" onClick={() => setActiveModule("appointments")} className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs hover:border-sky-300">
                  <span className="text-[10px] font-black uppercase text-slate-400">Upcoming / Completed</span>
                  <p className="text-2xl font-black text-slate-900 mt-1">{upcomingCount} / {completedAppointments.length}</p>
                  <span className="text-[11px] text-sky-700 font-bold">View Appointments →</span>
                </button>
                <button type="button" onClick={() => setActiveModule("live_queue")} className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs hover:border-teal-300">
                  <span className="text-[10px] font-black uppercase text-slate-400">Live Queue Wait</span>
                  <p className="text-2xl font-black text-teal-700 mt-1">{activeAppointment ? `~${Math.round(activeAppointment.waiting_time ?? activeAppointment.estimated_wait_minutes ?? 0)}m` : "None"}</p>
                  <span className="text-[11px] text-teal-700 font-bold">{activeAppointment ? `Token ${activeAppointment.token}` : "Open Queue Monitor →"}</span>
                </button>
                <button type="button" onClick={() => setActiveModule("report_analyzer")} className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs hover:border-indigo-300">
                  <span className="text-[10px] font-black uppercase text-slate-400">Medical Reports</span>
                  <p className="text-2xl font-black text-slate-900 mt-1">{reportsCount} <span className="text-xs font-bold text-rose-600">({abnormalCount} outside)</span></p>
                  <span className="text-[11px] text-indigo-700 font-bold">Analyze Reports →</span>
                </button>
                <button type="button" onClick={() => setActiveModule("payments")} className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs hover:border-emerald-300">
                  <span className="text-[10px] font-black uppercase text-slate-400">Payment Records</span>
                  <p className="text-2xl font-black text-slate-900 mt-1">{paymentsTotal}</p>
                  <span className="text-[11px] text-emerald-700 font-bold">Billing &amp; Receipts →</span>
                </button>
              </div>

              <div id="info">
                <PatientProfileCard profile={profile} user={user} currentLocation={locationName} onProfileUpdated={setProfile} />
              </div>
              <TreatmentInformationSection records={doctorClinicalEntries} />
              <div id="waiting_time">
                <WaitingTimePredictionBar
                  activeAppointment={activeAppointment}
                  city={locationName}
                  onRefresh={loadDashboardData}
                  onBookClick={() => router.push("/patient#hospital-booking-section")}
                />
              </div>
              <div id="appointments">
                <MyAppointments compact={true} patient={profile} refreshTrigger={refreshTrigger} onFeedbackSubmitted={() => setRefreshTrigger((p) => p + 1)} />
              </div>
            </div>
          )}

          {/* MODULE 2: FIND HOSPITALS */}
          {activeModule === "find_hospitals" && (
            <FindHospitalsModule
              coords={coords}
              locationName={locationName}
              onOpenLocationModal={() => setShowLocationModal(true)}
              onSelectForBooking={async (h) => {
                if (typeof h.id !== "number" || h.source !== "mednexora") {
                  try {
                    const resolved = await api.ensureBookableHospital(h);
                    router.push(`/patient/hospitals/${resolved.id}`);
                    return;
                  } catch {
                    // fallback to router push
                  }
                }
                router.push(`/patient/hospitals/${h.id}`);
              }}
            />
          )}

          {/* MODULE 4: APPOINTMENTS & FEEDBACK */}
          {activeModule === "appointments" && (
            <div className="space-y-6">
              <div className="flex justify-between items-center bg-white rounded-2xl border border-slate-200 p-4">
                <div>
                  <h2 className="text-sm font-black text-slate-900">Your Appointments &amp; Consultation Feedback</h2>
                  <p className="text-xs text-slate-500">Digital check-in, reschedule, cancel, receipts, and post-consultation doctor ratings</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setActiveModule("support")}
                    className="px-3.5 py-2 rounded-xl border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-800 font-bold text-xs inline-flex items-center gap-1.5"
                  >
                    <Headphones className="w-3.5 h-3.5" /> Need Support?
                  </button>
                  <Link href="/patient#hospital-booking-section" className="px-4 py-2 rounded-xl bg-teal-600 text-white font-black text-xs">+ Book New Appointment</Link>
                </div>
              </div>
              <div id="appointments">
                <MyAppointments patient={profile} refreshTrigger={refreshTrigger} onFeedbackSubmitted={() => setRefreshTrigger((p) => p + 1)} />
              </div>
              <div id="feedback">
                <FeedbackAnalysisSection completedAppointments={completedAppointments} onFeedbackSubmitted={() => setRefreshTrigger((p) => p + 1)} />
              </div>
            </div>
          )}

          {/* MODULE 5: LIVE QUEUE MONITOR */}
          {activeModule === "live_queue" && (
            <div id="waiting_time" className="space-y-6">
              <LiveQueueMonitorModule appointments={appointments} onRefresh={loadDashboardData} />
              <WaitingTimePredictionBar activeAppointment={activeAppointment} city={locationName} onRefresh={loadDashboardData} onBookClick={() => router.push("/patient#hospital-booking-section")} />
            </div>
          )}

          {/* MODULE 7: AI MEDICAL REPORT ANALYZER */}
          {activeModule === "report_analyzer" && <MedicalReportAnalyzerModule />}

          {/* MODULE 9: DIGITAL PRESCRIPTIONS & NEXORALENS */}
          {activeModule === "prescriptions" && (
            <div className="space-y-6">
              <div id="converter">
                <PrescriptionConverter patient={profile} onSavedToPrescriptions={() => setRefreshTrigger((p) => p + 1)} />
              </div>
              <div id="prescriptions">
                <DigitalPrescriptionsList appointments={appointments} patient={profile} />
              </div>
            </div>
          )}

          {/* MODULE 10: PAYMENTS & BILLING */}
          {activeModule === "payments" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-indigo-200 bg-indigo-50/70 px-4 py-3 text-xs">
                <span className="font-semibold text-indigo-950">Facing a payment, double-charge, or refund issue?</span>
                <button
                  type="button"
                  onClick={() => setActiveModule("support")}
                  className="px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold inline-flex items-center gap-1.5"
                >
                  <Headphones className="w-3.5 h-3.5" /> Raise Payment Support Ticket
                </button>
              </div>
              <PatientPaymentsBillingModule onChanged={() => setRefreshTrigger((p) => p + 1)} />
            </div>
          )}

          {/* MODULE 11: EMERGENCY ASSISTANCE OVERVIEW */}
          {activeModule === "emergency" && (
            <div className="space-y-5 text-xs">
              <div className="rounded-3xl border border-rose-300 bg-rose-50 p-6 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-black text-rose-950">Emergency Assistance (Call India 112 Immediately for Life-Threatening Emergencies)</h2>
                  <p className="text-rose-800 mt-1">MedNexora coordinates hospital alerts without payment barriers, and never replaces 112 emergency response.</p>
                </div>
                <Link href="/emergency" className="px-5 py-3 rounded-2xl bg-rose-600 text-white font-black inline-flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4" /> Open SOS Emergency Console
                </Link>
              </div>
              <div className="rounded-3xl border border-slate-200 bg-white p-5 space-y-3">
                <h3 className="text-sm font-black text-slate-900">Your Emergency Request History ({emergencies.length})</h3>
                {emergencies.length === 0 ? (
                  <p className="text-slate-400">No emergency requests submitted.</p>
                ) : (
                  emergencies.map((em: any) => (
                    <div key={em.id} className="rounded-2xl border border-slate-200 p-3 flex justify-between items-center bg-slate-50">
                      <div><b className="font-mono">{em.case_id}</b> · {em.hospital_name} · {em.emergency_category}</div>
                      <span className="font-black text-rose-700">{em.status}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* MODULE 12: NOTIFICATIONS */}
          {activeModule === "notifications" && (
            <PatientNotificationsModule onUnreadChange={setUnreadNotifications} />
          )}

          {/* MODULE 13: PATIENT PROFILE */}
          {activeModule === "profile" && (
            <PatientProfileSettingsModule profile={profile} onProfileUpdated={setProfile} mode="PROFILE" />
          )}

          {/* MODULE 13B: COMPLAINT & SUPPORT */}
          {activeModule === "support" && (
            <ComplaintSupportModule appointments={appointments} />
          )}

          {/* MODULE 14: SETTINGS & PRIVACY (includes Complaint & Support) */}
          {activeModule === "settings" && (
            <div className="space-y-6">
              <PatientProfileSettingsModule profile={profile} onProfileUpdated={setProfile} mode="SETTINGS" />
              <div id="support">
                <ComplaintSupportModule appointments={appointments} />
              </div>
            </div>
          )}
        </main>
      </div>

      <FloatingHelpDesk />
      {showLocationModal && (
        <LocationPermission onLocationConfirmed={handleLocationConfirmed} isModal={true} onClose={() => setShowLocationModal(false)} />
      )}
    </div>
  );
}

export default function PatientDashboardPage() {
  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-400 text-xs font-semibold">Loading Patient Dashboard...</div>}>
      <PatientDashboardContent />
    </Suspense>
  );
}
