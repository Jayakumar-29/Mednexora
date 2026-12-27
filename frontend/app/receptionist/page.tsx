"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  Bell,
  Calendar,
  CalendarCheck2,
  ClipboardList,
  Clock,
  CreditCard,
  LayoutDashboard,
  RefreshCw,
  Settings,
  ShieldAlert,
  Users,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import ReceptionistDashboardModule from "@/components/receptionist/ReceptionistDashboardModule";
import ReceptionistPatientsModule from "@/components/receptionist/ReceptionistPatientsModule";
import ReceptionistAppointmentsModule from "@/components/receptionist/ReceptionistAppointmentsModule";
import ReceptionistAvailabilityModule from "@/components/receptionist/ReceptionistAvailabilityModule";
import ReceptionistQueueModule from "@/components/receptionist/ReceptionistQueueModule";
import ReceptionistEmergencyModule from "@/components/receptionist/ReceptionistEmergencyModule";
import ReceptionistPaymentsModule from "@/components/receptionist/ReceptionistPaymentsModule";
import {
  ReceptionistNotificationsBillingModule,
  ReceptionistProfileSettingsModule,
  ReceptionistReportsModule,
} from "@/components/receptionist/ReceptionistOpsModules";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser } from "@/lib/auth";
import { AuthResponse } from "@/types";

type RecModuleId =
  | "dashboard"
  | "patients"
  | "appointments"
  | "availability"
  | "queue"
  | "emergencies"
  | "payments"
  | "notifications_billing"
  | "reports"
  | "profile";

const REC_MODULES: Array<{ id: RecModuleId; label: string; icon: any }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "patients", label: "Patient Registration", icon: Users },
  { id: "appointments", label: "Appointments & Walk-In", icon: CalendarCheck2 },
  { id: "availability", label: "Doctor Availability", icon: Calendar },
  { id: "queue", label: "Live Patient Queue", icon: Clock },
  { id: "emergencies", label: "Emergency Coordination", icon: ShieldAlert },
  { id: "payments", label: "Payments (Online & Offline)", icon: CreditCard },
  { id: "notifications_billing", label: "Notices & Fee Slips", icon: Bell },
  { id: "reports", label: "Reports & Analytics", icon: BarChart3 },
  { id: "profile", label: "Profile & Settings", icon: Settings },
];

export default function ReceptionistPortalPage() {
  const router = useRouter();
  const [user, setUser] = useState<AuthResponse | null>(null);
  const [activeModule, setActiveModule] = useState<RecModuleId>("dashboard");
  const [aptSubTab, setAptSubTab] = useState<string>("ONLINE");
  const [preselectedPatient, setPreselectedPatient] = useState<any>(null);
  const [dashData, setDashData] = useState<any>(null);
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const refreshDashboard = useCallback(async () => {
    setSyncing(true);
    try {
      const res = await api.getReceptionistDashboard();
      setDashData(res);
    } catch (err: any) {
      setNotice(err.message || "Unable to load front-desk dashboard.");
    } finally {
      setSyncing(false);
    }
  }, []);

  useEffect(() => {
    const current = getStoredUser();
    if (!getStoredToken() || !current || (current.role !== "receptionist" && current.role !== "admin")) {
      router.replace("/hospital/login?role=receptionist");
      return;
    }
    setUser(current);
    refreshDashboard();
    const timer = setInterval(refreshDashboard, 25000);
    return () => clearInterval(timer);
  }, [refreshDashboard, router]);

  const handleQuickCheckIn = async (appointmentId: number) => {
    try {
      await api.updateReceptionistQueueStatus(appointmentId, { action: "CHECK_IN" });
      setNotice("Patient checked into live queue & doctor notified.");
      await refreshDashboard();
    } catch (err: any) {
      setNotice(err.message || "Check-in failed.");
    }
  };

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-600 text-xs font-bold">
        Verifying Receptionist Portal Session...
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <Navbar user={user} showEmergencyShortcut={true} />

      <div className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Sidebar Navigation */}
        <aside className="lg:col-span-3 xl:col-span-2">
          <div className="sticky top-20 rounded-3xl border border-slate-200 bg-white p-3.5 shadow-sm space-y-2">
            <div className="px-2.5 py-2 border-b border-slate-100">
              <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-cyan-800">
                <ClipboardList className="w-4 h-4" />
                <span>Front Desk</span>
              </div>
              <p className="text-[11px] font-bold text-slate-900 truncate mt-0.5">
                {dashData?.receptionist?.hospital_name || user?.hospital_name || "MedNexora Hospital"}
              </p>
              <p className="text-[10px] text-slate-500">
                {dashData?.receptionist?.receptionist_id || user?.receptionist_id || "REC"} · {dashData?.receptionist?.counter_number || "Counter 1"}
              </p>
            </div>

            <nav className="space-y-1">
              {REC_MODULES.map((m) => {
                const Icon = m.icon;
                const active = activeModule === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setActiveModule(m.id)}
                    className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-2xl text-xs font-bold transition-all text-left ${
                      active
                        ? "bg-cyan-700 text-white shadow-sm"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{m.label}</span>
                  </button>
                );
              })}
            </nav>

            <button
              type="button"
              onClick={refreshDashboard}
              className="w-full mt-2 py-2 rounded-2xl border border-slate-200 text-xs font-bold text-slate-700 hover:bg-slate-50 flex items-center justify-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin text-cyan-700" : ""}`} /> Sync Desk
            </button>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="lg:col-span-9 xl:col-span-10 space-y-4">
          {notice && (
            <div className="rounded-2xl border border-cyan-200 bg-cyan-50 px-4 py-2.5 text-xs font-bold text-cyan-950 flex justify-between items-center">
              <span>{notice}</span>
              <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
            </div>
          )}

          {activeModule === "dashboard" && (
            <ReceptionistDashboardModule
              data={dashData}
              onNavigate={(mod, sub) => {
                if (sub) setAptSubTab(sub);
                setActiveModule(mod as RecModuleId);
              }}
              onQuickCheckIn={handleQuickCheckIn}
            />
          )}

          {activeModule === "patients" && (
            <ReceptionistPatientsModule
              onNotify={(msg) => setNotice(msg)}
              onSelectForBooking={(patient) => {
                setPreselectedPatient(patient);
                setAptSubTab("OFFLINE");
                setActiveModule("appointments");
              }}
            />
          )}

          {activeModule === "appointments" && (
            <ReceptionistAppointmentsModule
              initialSubTab={aptSubTab}
              preselectedPatient={preselectedPatient}
              onNotify={(msg) => setNotice(msg)}
              onGlobalRefresh={refreshDashboard}
            />
          )}

          {activeModule === "availability" && (
            <ReceptionistAvailabilityModule
              onSelectBook={() => {
                setAptSubTab("OFFLINE");
                setActiveModule("appointments");
              }}
            />
          )}

          {activeModule === "queue" && (
            <ReceptionistQueueModule
              onNotify={(msg) => setNotice(msg)}
              onGlobalRefresh={refreshDashboard}
            />
          )}

          {activeModule === "emergencies" && (
            <ReceptionistEmergencyModule onNotify={(msg) => setNotice(msg)} />
          )}

          {activeModule === "payments" && (
            <ReceptionistPaymentsModule
              onNotify={(msg) => setNotice(msg)}
              onGlobalRefresh={refreshDashboard}
            />
          )}

          {activeModule === "notifications_billing" && (
            <ReceptionistNotificationsBillingModule onNotify={(msg) => setNotice(msg)} />
          )}

          {activeModule === "reports" && <ReceptionistReportsModule />}

          {activeModule === "profile" && (
            <ReceptionistProfileSettingsModule onNotify={(msg) => setNotice(msg)} />
          )}
        </main>
      </div>
    </div>
  );
}
