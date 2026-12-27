"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  Bell,
  Building2,
  CalendarCheck2,
  Cpu,
  CreditCard,
  FileCheck2,
  History,
  KeyRound,
  LayoutDashboard,
  MessageSquareWarning,
  RefreshCw,
  Settings,
  Shield,
  ShieldAlert,
  Stethoscope,
  Users,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import AdminHospitalManager from "@/components/AdminHospitalManager";
import AdminDashboardModule from "@/components/admin/AdminDashboardModule";
import AdminDoctorsModule from "@/components/admin/AdminDoctorsModule";
import AdminPatientsModule from "@/components/admin/AdminPatientsModule";
import AdminAppointmentsModule from "@/components/admin/AdminAppointmentsModule";
import AdminDepartmentsModule from "@/components/admin/AdminDepartmentsModule";
import AdminAIMonitoringModule from "@/components/admin/AdminAIMonitoringModule";
import AdminEmergenciesModule from "@/components/admin/AdminEmergenciesModule";
import AdminReportsModule from "@/components/admin/AdminReportsModule";
import AdminFinancialsModule from "@/components/admin/AdminFinancialsModule";
import AdminNotificationsModule from "@/components/admin/AdminNotificationsModule";
import AdminComplaintsModule from "@/components/admin/AdminComplaintsModule";
import {
  AdminAuditModule,
  AdminSecurityModule,
  AdminSettingsModule,
  AdminVerificationModule,
} from "@/components/admin/AdminGovernanceModules";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser } from "@/lib/auth";
import {
  AdminAccountRecord,
  AdminDoctor,
  AdminHospitalRecord,
  AdminPermissionProfile,
  AuthResponse,
} from "@/types";

type AdminModuleId =
  | "dashboard"
  | "hospitals"
  | "doctors"
  | "patients"
  | "appointments"
  | "departments"
  | "ai_monitoring"
  | "emergencies"
  | "reports"
  | "payments"
  | "notifications"
  | "complaints"
  | "security"
  | "settings"
  | "verification"
  | "audit";

const ADMIN_MODULES: Array<{ id: AdminModuleId; label: string; icon: any; perm?: string }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "hospitals", label: "Hospital Management", icon: Building2 },
  { id: "doctors", label: "Doctor Management", icon: Stethoscope },
  { id: "patients", label: "Patient Management", icon: Users, perm: "manage_patients" },
  { id: "appointments", label: "Appointment Management", icon: CalendarCheck2, perm: "manage_appointments" },
  { id: "departments", label: "Departments & Specialties", icon: Stethoscope },
  { id: "ai_monitoring", label: "AI & ML Monitoring", icon: Cpu, perm: "manage_ai_models" },
  { id: "emergencies", label: "Emergency Management", icon: ShieldAlert, perm: "manage_emergencies" },
  { id: "reports", label: "Reports & Analytics", icon: BarChart3, perm: "manage_reports" },
  { id: "payments", label: "Payments & Financials", icon: CreditCard, perm: "view_financials" },
  { id: "notifications", label: "Notifications", icon: Bell, perm: "manage_notifications" },
  { id: "complaints", label: "Complaints & Support", icon: MessageSquareWarning, perm: "manage_help_desk" },
  { id: "security", label: "Access Control & Security", icon: KeyRound, perm: "manage_admin_permissions" },
  { id: "settings", label: "System Settings", icon: Settings, perm: "manage_settings" },
  { id: "verification", label: "Hospital Verification", icon: FileCheck2, perm: "verify_hospitals" },
  { id: "audit", label: "Activity Logs & Audit", icon: History, perm: "view_audit_logs" },
];

export default function AdminPortalPage() {
  const router = useRouter();
  const [user, setUser] = useState<AuthResponse | null>(null);
  const [activeModule, setActiveModule] = useState<AdminModuleId>("dashboard");
  const [permProfile, setPermProfile] = useState<AdminPermissionProfile | null>(null);
  const [adminAccounts, setAdminAccounts] = useState<AdminAccountRecord[]>([]);
  const [hospitals, setHospitals] = useState<AdminHospitalRecord[]>([]);
  const [doctors, setDoctors] = useState<AdminDoctor[]>([]);
  const [feedbackTelemetry, setFeedbackTelemetry] = useState<any>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  const permissions: string[] = permProfile?.permissions || [];
  const allowedCities: string[] = permProfile?.allowed_cities || ["ALL"];
  const isSuper = (permProfile?.access_level || "").toUpperCase() === "SUPER_ADMIN";

  const hasPerm = (perm?: string) => {
    if (!perm || isSuper) return true;
    return permissions.includes(perm);
  };

  const refreshAll = useCallback(async () => {
    setSyncing(true);
    try {
      const [myPerms, centers, docs, fbTelemetry] = await Promise.all([
        api.getMyAdminPermissions().catch(() => null),
        api.getAdminHospitals().catch(() => []),
        api.getAdminDoctors().catch(() => []),
        api.getAdminFeedbackTelemetry().catch(() => null),
      ]);
      setPermProfile(myPerms);
      setHospitals(centers);
      setDoctors(docs);
      setFeedbackTelemetry(fbTelemetry);

      if (myPerms?.permissions?.includes("manage_admin_permissions")) {
        const usersList = await api.getAdminPermissionUsers().catch(() => []);
        setAdminAccounts(usersList);
      } else {
        setAdminAccounts([]);
      }
    } catch (err: any) {
      setMessage(err.message || "Unable to synchronize administrative data.");
    } finally {
      setSyncing(false);
    }
  }, []);

  useEffect(() => {
    const current = getStoredUser();
    if (!getStoredToken() || !current || current.role !== "admin") {
      router.replace("/hospital/login?role=admin");
      return;
    }
    setUser(current);
    refreshAll();
  }, [refreshAll, router]);

  const visibleModules = ADMIN_MODULES.filter((m) => hasPerm(m.perm));

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-600 text-xs font-bold">
        Verifying Administrator Session...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar user={user} />

      <div className="mx-auto max-w-[1460px] px-4 sm:px-6 lg:px-8 py-6 space-y-5">
        {/* Independent Admin Header */}
        <header className="rounded-3xl bg-gradient-to-r from-violet-950 via-indigo-950 to-slate-900 p-5 sm:p-6 text-white shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-white/10 border border-white/15 flex items-center justify-center shrink-0">
              <Shield className="w-7 h-7 text-violet-300" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[11px] font-black uppercase tracking-wider text-violet-300">
                  MEDNEXORA CENTRAL ADMIN PORTAL
                </span>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black bg-violet-500/30 border border-violet-400/40 text-violet-100">
                  {permProfile?.access_level || "ADMIN"} · {permissions.length} PERMISSIONS
                </span>
              </div>
              <h1 className="text-xl sm:text-2xl font-black mt-0.5">
                Multi-Hospital Platform Governance &amp; Control Center
              </h1>
              <p className="text-xs text-violet-100/80">
                16-Module Hospital Directory, Clinical Access, AI/ML Observability, Verification &amp; Audit Console
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={refreshAll}
            className="self-start sm:self-center inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-xs font-bold"
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
            <span>Sync Platform State</span>
          </button>
        </header>

        {message && (
          <div className="rounded-2xl border border-violet-200 bg-violet-50 px-4 py-3 text-xs font-bold text-violet-950 flex justify-between items-center">
            <span>{message}</span>
            <button type="button" onClick={() => setMessage(null)} className="underline text-violet-700">
              Dismiss
            </button>
          </div>
        )}

        {/* Mobile Horizontal Sidebar */}
        <div className="flex lg:hidden gap-1.5 overflow-x-auto pb-1">
          {visibleModules.map((m) => {
            const Icon = m.icon;
            const active = activeModule === m.id;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setActiveModule(m.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold whitespace-nowrap border ${
                  active ? "bg-slate-900 text-white border-slate-900" : "bg-white text-slate-700 border-slate-200"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{m.label}</span>
              </button>
            );
          })}
        </div>

        {/* Dedicated 16-Module Admin Sidebar + Workspace */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <aside className="hidden lg:block lg:col-span-3 xl:col-span-2 rounded-3xl border border-slate-200 bg-white p-3 shadow-xs sticky top-20 space-y-1">
            <p className="px-3 py-1.5 text-[10px] font-black uppercase tracking-wider text-slate-400">
              Admin Modules ({visibleModules.length})
            </p>
            {visibleModules.map((m) => {
              const Icon = m.icon;
              const active = activeModule === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setActiveModule(m.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-2xl text-xs font-bold transition text-left ${
                    active
                      ? "bg-slate-900 text-white shadow-sm"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <Icon className={`w-4 h-4 shrink-0 ${active ? "text-violet-300" : "text-slate-500"}`} />
                  <span className="truncate">{m.label}</span>
                </button>
              );
            })}
          </aside>

          <main className="lg:col-span-9 xl:col-span-10 min-w-0">
            {activeModule === "dashboard" && (
              <AdminDashboardModule
                hospitals={hospitals}
                onNavigateModule={(id) => setActiveModule(id as AdminModuleId)}
              />
            )}

            {activeModule === "hospitals" && (
              <AdminHospitalManager
                hospitals={hospitals}
                permissions={permissions}
                allowedCities={allowedCities}
                onRefresh={refreshAll}
                onNotify={setMessage}
              />
            )}

            {activeModule === "doctors" && (
              <AdminDoctorsModule
                hospitals={hospitals}
                canManageDoctors={hasPerm("manage_doctors")}
                onNotify={setMessage}
                onGlobalRefresh={refreshAll}
              />
            )}

            {activeModule === "patients" && <AdminPatientsModule onNotify={setMessage} />}

            {activeModule === "appointments" && (
              <AdminAppointmentsModule
                hospitals={hospitals}
                doctors={doctors}
                canManageAppointments={hasPerm("manage_appointments")}
                onNotify={setMessage}
                onGlobalRefresh={refreshAll}
              />
            )}

            {activeModule === "departments" && (
              <AdminDepartmentsModule hospitals={hospitals} onNotify={setMessage} />
            )}

            {activeModule === "ai_monitoring" && (
              <AdminAIMonitoringModule
                feedbackTelemetry={feedbackTelemetry}
                onRefreshFeedback={refreshAll}
              />
            )}

            {activeModule === "emergencies" && <AdminEmergenciesModule onNotify={setMessage} />}

            {activeModule === "reports" && <AdminReportsModule hospitals={hospitals} />}

            {activeModule === "payments" && <AdminFinancialsModule />}

            {activeModule === "notifications" && (
              <AdminNotificationsModule hospitals={hospitals} onNotify={setMessage} />
            )}

            {activeModule === "complaints" && (
              <AdminComplaintsModule hospitals={hospitals} onNotify={setMessage} />
            )}

            {activeModule === "security" && (
              <AdminSecurityModule
                profile={permProfile}
                adminAccounts={adminAccounts}
                onRefresh={refreshAll}
                onNotify={setMessage}
              />
            )}

            {activeModule === "settings" && <AdminSettingsModule onNotify={setMessage} />}

            {activeModule === "verification" && (
              <AdminVerificationModule onNotify={setMessage} onGlobalRefresh={refreshAll} />
            )}

            {activeModule === "audit" && <AdminAuditModule />}
          </main>
        </div>
      </div>
    </div>
  );
}
