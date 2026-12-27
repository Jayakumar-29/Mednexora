"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  Bell,
  Brain,
  Calendar,
  CalendarCheck2,
  Clock,
  FileText,
  LayoutDashboard,
  RefreshCw,
  Settings,
  ShieldAlert,
  Sparkles,
  Stethoscope,
  UserCheck,
  Users,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import DoctorPrescriptionModal from "@/components/DoctorPrescriptionModal";
import DoctorDashboardModule from "@/components/doctor/DoctorDashboardModule";
import DoctorPatientsModule from "@/components/doctor/DoctorPatientsModule";
import DoctorAppointmentsModule from "@/components/doctor/DoctorAppointmentsModule";
import DoctorScheduleModule from "@/components/doctor/DoctorScheduleModule";
import DoctorWaitingTimeAIModule from "@/components/doctor/DoctorWaitingTimeAIModule";
import DoctorEmergencyModule from "@/components/doctor/DoctorEmergencyModule";
import DoctorPrescriptionsModule from "@/components/doctor/DoctorPrescriptionsModule";
import DoctorAIAssistantModule from "@/components/doctor/DoctorAIAssistantModule";
import DoctorAnalyticsModule from "@/components/doctor/DoctorAnalyticsModule";
import DoctorNotificationsModule from "@/components/doctor/DoctorNotificationsModule";
import DoctorProfileModule from "@/components/doctor/DoctorProfileModule";
import DoctorSettingsModule from "@/components/doctor/DoctorSettingsModule";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser } from "@/lib/auth";
import { AuthResponse, DoctorAppointment } from "@/types";

type DoctorModuleId =
  | "dashboard"
  | "patients"
  | "appointments"
  | "schedule"
  | "ai_waiting_time"
  | "emergencies"
  | "prescriptions"
  | "ai_assistant"
  | "analytics"
  | "notifications"
  | "profile"
  | "settings";

const MODULES: Array<{ id: DoctorModuleId; label: string; icon: any }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "patients", label: "Patient Management", icon: Users },
  { id: "appointments", label: "Appointments", icon: CalendarCheck2 },
  { id: "schedule", label: "Availability & Schedule", icon: Calendar },
  { id: "ai_waiting_time", label: "AI Waiting-Time", icon: Clock },
  { id: "emergencies", label: "Emergency Management", icon: ShieldAlert },
  { id: "prescriptions", label: "Prescriptions (e-Rx)", icon: FileText },
  { id: "ai_assistant", label: "AI Medical Assistant", icon: Sparkles },
  { id: "analytics", label: "Reports & Analytics", icon: BarChart3 },
  { id: "notifications", label: "Notifications", icon: Bell },
  { id: "profile", label: "Doctor Profile", icon: UserCheck },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function DoctorPortalPage() {
  const router = useRouter();
  const [user, setUser] = useState<AuthResponse | null>(null);
  const [activeModule, setActiveModule] = useState<DoctorModuleId>("dashboard");
  const [dashboardData, setDashboardData] = useState<any>(null);
  const [loadingDash, setLoadingDash] = useState(true);
  const [unreadCount, setUnreadCount] = useState(0);
  const [bannerMsg, setBannerMsg] = useState<string | null>(null);
  const [rxAppointment, setRxAppointment] = useState<DoctorAppointment | null>(null);
  const [aiPatientId, setAiPatientId] = useState<number | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  const refreshDashboard = useCallback(async () => {
    setLoadingDash(true);
    try {
      const [dash, notifs] = await Promise.all([
        api.getDoctorPortalDashboard(),
        api.getDoctorNotifications("ALL", false).catch(() => ({ unread_count: 0 })),
      ]);
      setDashboardData(dash);
      setUnreadCount(notifs?.unread_count ?? dash?.kpis?.unread_notifications ?? 0);
    } catch (err: any) {
      setBannerMsg(err.message || "Unable to synchronize doctor portal telemetry.");
    } finally {
      setLoadingDash(false);
    }
  }, []);

  useEffect(() => {
    const current = getStoredUser();
    if (!getStoredToken() || !current || current.role !== "doctor") {
      router.replace("/hospital/login?role=doctor");
      return;
    }
    setUser(current);
    refreshDashboard();
    const timer = setInterval(refreshDashboard, 25000);
    return () => clearInterval(timer);
  }, [refreshDashboard, router]);

  const handleQuickAction = async (appointmentId: number, action: string) => {
    try {
      const res = await api.performDoctorAppointmentAction(appointmentId, { action });
      setBannerMsg(res.message || `Updated appointment (${action}).`);
      await refreshDashboard();
    } catch (err: any) {
      setBannerMsg(err.message || "Action failed.");
    }
  };

  const doc = dashboardData?.doctor || {};
  const docDisplayName = doc.full_name
    ? doc.full_name.startsWith("Dr.")
      ? doc.full_name
      : `Dr. ${doc.full_name}`
    : "MedNexora Clinician";

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-600 text-xs font-bold">
        Verifying Doctor Portal Session...
      </div>
    );
  }

  return (
    <div className={`min-h-screen transition-colors ${theme === "dark" ? "bg-slate-950 text-slate-100" : "bg-slate-50 text-slate-900"}`}>
      <Navbar user={user} />

      <div className="mx-auto max-w-[1440px] px-4 sm:px-6 lg:px-8 py-6 space-y-5">
        {/* Top Clinical Identity Header */}
        <header className="rounded-3xl bg-gradient-to-r from-emerald-950 via-teal-900 to-slate-900 p-5 sm:p-6 text-white shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-13 h-13 rounded-2xl bg-white/10 border border-white/15 flex items-center justify-center shrink-0 p-3">
              <Stethoscope className="w-7 h-7 text-emerald-300" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[11px] font-black uppercase tracking-wider text-emerald-300">
                  MEDNEXORA DOCTORS PORTAL · {doc.doctor_id || "MD"}
                </span>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-200 border border-emerald-400/30">
                  ● {(dashboardData?.availability?.status || "AVAILABLE").replaceAll("_", " ")}
                </span>
              </div>
              <h1 className="text-xl sm:text-2xl font-black mt-0.5">{docDisplayName}</h1>
              <p className="text-xs text-emerald-100/90">
                {doc.specialization || "Specialist"} · {doc.hospital_name || "Partner Hospital"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setActiveModule("notifications")}
              className="relative inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-xs font-bold border border-white/15"
            >
              <Bell className="w-4 h-4 text-amber-300" />
              <span>Alerts</span>
              {unreadCount > 0 && (
                <span className="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-black">
                  {unreadCount}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setActiveModule("ai_waiting_time")}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 text-xs font-black"
            >
              <Brain className="w-4 h-4" />
              <span>AI Wait Engine</span>
            </button>
            <button
              type="button"
              onClick={refreshDashboard}
              className="p-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15"
              title="Sync All Telemetry"
            >
              <RefreshCw className={`w-4 h-4 ${loadingDash ? "animate-spin" : ""}`} />
            </button>
          </div>
        </header>

        {bannerMsg && (
          <div className="rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs font-bold text-sky-950 flex justify-between items-center">
            <span>{bannerMsg}</span>
            <button type="button" onClick={() => setBannerMsg(null)} className="underline">Dismiss</button>
          </div>
        )}

        {/* Mobile Horizontal Module Bar */}
        <div className="flex lg:hidden gap-1.5 overflow-x-auto pb-1">
          {MODULES.map((m) => {
            const Icon = m.icon;
            const active = activeModule === m.id;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setActiveModule(m.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold whitespace-nowrap border ${
                  active
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-700 border-slate-200"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{m.label}</span>
              </button>
            );
          })}
        </div>

        {/* Main 12-Module Sidebar + Content Workspace */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Desktop Sidebar Navigation */}
          <aside className="hidden lg:block lg:col-span-3 xl:col-span-2 rounded-3xl border border-slate-200 bg-white p-3 shadow-sm sticky top-20 space-y-1">
            <p className="px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-slate-400">
              12 Clinical Modules
            </p>
            {MODULES.map((m) => {
              const Icon = m.icon;
              const active = activeModule === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setActiveModule(m.id)}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-2xl text-xs font-bold transition-all text-left ${
                    active
                      ? "bg-slate-900 text-white shadow-sm"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <Icon className={`w-4 h-4 shrink-0 ${active ? "text-teal-400" : "text-slate-500"}`} />
                    <span className="truncate">{m.label}</span>
                  </span>
                  {m.id === "notifications" && unreadCount > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-rose-500 text-white text-[10px] font-black">
                      {unreadCount}
                    </span>
                  )}
                  {m.id === "emergencies" && (dashboardData?.kpis?.emergency_cases ?? 0) > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-rose-600 text-white text-[10px] font-black">
                      {dashboardData.kpis.emergency_cases}
                    </span>
                  )}
                </button>
              );
            })}
          </aside>

          {/* Active Module Content Canvas */}
          <section className="lg:col-span-9 xl:col-span-10 min-w-0">
            {activeModule === "dashboard" && (
              <DoctorDashboardModule
                data={dashboardData}
                loading={loadingDash}
                onRefresh={refreshDashboard}
                onNavigateModule={(id) => setActiveModule(id as DoctorModuleId)}
                onQuickAction={handleQuickAction}
                onOpenRx={(apt) => setRxAppointment(apt)}
              />
            )}

            {activeModule === "patients" && (
              <DoctorPatientsModule
                onOpenAIAssistant={(pid) => {
                  setAiPatientId(pid);
                  setActiveModule("ai_assistant");
                }}
              />
            )}

            {activeModule === "appointments" && (
              <DoctorAppointmentsModule
                onOpenRx={(apt) => setRxAppointment(apt)}
                onSyncTrigger={refreshDashboard}
              />
            )}

            {activeModule === "schedule" && (
              <DoctorScheduleModule onScheduleChanged={refreshDashboard} />
            )}

            {activeModule === "ai_waiting_time" && (
              <DoctorWaitingTimeAIModule onSyncTrigger={refreshDashboard} />
            )}

            {activeModule === "emergencies" && (
              <DoctorEmergencyModule onSyncTrigger={refreshDashboard} />
            )}

            {activeModule === "prescriptions" && (
              <DoctorPrescriptionsModule
                onOpenRxModal={(apt) => setRxAppointment(apt)}
                onSyncTrigger={refreshDashboard}
              />
            )}

            {activeModule === "ai_assistant" && (
              <DoctorAIAssistantModule initialPatientId={aiPatientId} />
            )}

            {activeModule === "analytics" && <DoctorAnalyticsModule />}

            {activeModule === "notifications" && (
              <DoctorNotificationsModule onUnreadCountChange={setUnreadCount} />
            )}

            {activeModule === "profile" && (
              <DoctorProfileModule onProfileUpdated={refreshDashboard} />
            )}

            {activeModule === "settings" && (
              <DoctorSettingsModule theme={theme} onThemeChange={setTheme} />
            )}
          </section>
        </div>
      </div>

      {/* Shared Doctor Digital Prescription Authoring Modal */}
      {rxAppointment && (
        <DoctorPrescriptionModal
          appointment={rxAppointment}
          onClose={() => setRxAppointment(null)}
          onSaved={async (msg) => {
            setRxAppointment(null);
            setBannerMsg(msg);
            await refreshDashboard();
          }}
        />
      )}
    </div>
  );
}
