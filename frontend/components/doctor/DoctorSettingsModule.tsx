"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, Cpu, KeyRound, Loader2, Monitor, Shield, ShieldCheck } from "lucide-react";
import { api } from "@/services/api";

interface DoctorSettingsModuleProps {
  theme: "light" | "dark";
  onThemeChange: (t: "light" | "dark") => void;
}

export default function DoctorSettingsModule({ theme, onThemeChange }: DoctorSettingsModuleProps) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [subTab, setSubTab] = useState<"ACCOUNT" | "NOTIFICATIONS" | "PRIVACY" | "DISPLAY" | "AI">("ACCOUNT");
  const [notice, setNotice] = useState<string | null>(null);

  const [account, setAccount] = useState({ email: "", mobile_number: "", two_factor_enabled: false });
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "" });
  const [notifPrefs, setNotifPrefs] = useState<any>({});
  const [privacyPrefs, setPrivacyPrefs] = useState<any>({});
  const [displayPrefs, setDisplayPrefs] = useState<any>({});
  const [aiPrefs, setAiPrefs] = useState<any>({});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorSettings();
      setData(res);
      setAccount(res.account || {});
      setNotifPrefs(res.notification_prefs || {});
      setPrivacyPrefs(res.privacy_prefs || {});
      setDisplayPrefs(res.display_prefs || {});
      setAiPrefs(res.ai_prefs || {});
      if (res.display_prefs?.theme === "dark" || res.display_prefs?.theme === "light") {
        onThemeChange(res.display_prefs.theme);
      }
    } finally {
      setLoading(false);
    }
  }, [onThemeChange]);

  useEffect(() => {
    load();
  }, [load]);

  const saveSettings = async (patch: Record<string, any>) => {
    try {
      const res = await api.updateDoctorSettings(patch);
      setNotice(res.message);
      await load();
    } catch (err: any) {
      setNotice(err.message || "Failed to save settings.");
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.changeDoctorPassword(pwForm);
      setNotice(res.message);
      setPwForm({ current_password: "", new_password: "" });
      await load();
    } catch (err: any) {
      setNotice(err.message || "Password change failed.");
    }
  };

  if (loading) return <div className="py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-teal-600" /></div>;

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      {notice && (
        <div className="rounded-2xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-bold text-teal-900 flex justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-100 pb-4">
        {[
          { id: "ACCOUNT", label: "Account & 2FA", icon: KeyRound },
          { id: "NOTIFICATIONS", label: "Notifications", icon: Bell },
          { id: "PRIVACY", label: "Privacy & Audit", icon: Shield },
          { id: "DISPLAY", label: "Display & Theme", icon: Monitor },
          { id: "AI", label: "Protected AI Models", icon: Cpu },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id as any)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold border ${
                subTab === t.id ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-700 border-slate-200"
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {subTab === "ACCOUNT" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 text-xs">
          <div className="space-y-3 rounded-2xl border border-slate-200 p-4">
            <h3 className="font-black text-slate-900">Contact &amp; Two-Factor Authentication</h3>
            <label className="block font-bold text-slate-600">
              Email
              <input type="email" value={account.email || ""} onChange={(e) => setAccount({ ...account, email: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
            </label>
            <label className="block font-bold text-slate-600">
              Mobile Number
              <input type="text" value={account.mobile_number || ""} onChange={(e) => setAccount({ ...account, mobile_number: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
            </label>
            <label className="flex items-center gap-2 font-bold text-slate-800">
              <input type="checkbox" checked={Boolean(account.two_factor_enabled)} onChange={(e) => setAccount({ ...account, two_factor_enabled: e.target.checked })} />
              Enable Two-Factor Authentication (2FA)
            </label>
            <button type="button" onClick={() => saveSettings(account)} className="px-4 py-2 rounded-xl bg-teal-600 text-white font-bold">Save Account Settings</button>
          </div>

          <form onSubmit={handlePasswordChange} className="space-y-3 rounded-2xl border border-slate-200 p-4">
            <h3 className="font-black text-slate-900">Change Account Password</h3>
            <input required type="password" placeholder="Current password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input required minLength={8} type="password" placeholder="New password (min 8 chars)" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <button type="submit" className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold">Update Password</button>
          </form>
        </div>
      )}

      {subTab === "NOTIFICATIONS" && (
        <div className="space-y-3 text-xs max-w-xl">
          {[
            ["in_app", "In-App Clinical Notifications"],
            ["email", "Email Notification Digests"],
            ["sms", "SMS Urgent Reminders"],
            ["emergency_alerts", "Emergency Triage Alerts"],
            ["appointment_updates", "Appointment Bookings / Cancellations"],
            ["ai_prediction_alerts", "AI Queue & Waiting-Time Shift Alerts"],
            ["lab_and_rx", "Lab Reports & Prescription Alerts"],
          ].map(([k, lbl]) => (
            <label key={k} className="flex items-center justify-between rounded-xl border border-slate-200 p-3 font-bold text-slate-800">
              <span>{lbl}</span>
              <input type="checkbox" checked={Boolean(notifPrefs[k])} onChange={(e) => setNotifPrefs({ ...notifPrefs, [k]: e.target.checked })} />
            </label>
          ))}
          <button type="button" onClick={() => saveSettings({ notification_prefs: notifPrefs })} className="px-4 py-2 rounded-xl bg-teal-600 text-white font-bold">Save Notification Preferences</button>
        </div>
      )}

      {subTab === "PRIVACY" && (
        <div className="space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3"><b>Role Access:</b> {privacyPrefs.role_access}</div>
            <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3"><b>Patient Record Scope:</b> {privacyPrefs.patient_record_scope}</div>
            <label className="rounded-2xl bg-slate-50 border border-slate-200 p-3 flex items-center justify-between font-bold">
              <span>Session Timeout (min)</span>
              <input type="number" value={privacyPrefs.session_timeout_minutes ?? 60} onChange={(e) => setPrivacyPrefs({ ...privacyPrefs, session_timeout_minutes: Number(e.target.value) })} className="w-16 rounded border px-2 py-0.5 text-center" />
            </label>
          </div>
          <button type="button" onClick={() => saveSettings({ privacy_prefs: privacyPrefs })} className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold">Save Privacy Controls</button>

          <div className="border-t border-slate-100 pt-3 space-y-2">
            <h4 className="font-black text-slate-900">Session, Login &amp; EHR Access Audit History</h4>
            {(data?.audit_and_login_history || []).length === 0 ? (
              <p className="text-slate-500">Audit events will appear as records and settings are accessed.</p>
            ) : (
              data.audit_and_login_history.map((log: any) => (
                <div key={log.id} className="flex justify-between rounded-xl border border-slate-100 bg-slate-50 px-3 py-2">
                  <span><b>{log.event}</b> — {log.detail}</span>
                  <span className="text-slate-400">{log.created_at}</span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {subTab === "DISPLAY" && (
        <div className="space-y-4 text-xs max-w-xl">
          <div className="flex items-center justify-between rounded-2xl border border-slate-200 p-4">
            <div>
              <p className="font-black text-slate-900">Doctors Portal Theme</p>
              <p className="text-slate-500">Switch between Light and Dark clinical workspace mode</p>
            </div>
            <div className="flex gap-2">
              {(["light", "dark"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => {
                    onThemeChange(t);
                    setDisplayPrefs({ ...displayPrefs, theme: t });
                  }}
                  className={`px-3.5 py-1.5 rounded-xl font-bold capitalize border ${
                    theme === t ? "bg-slate-900 text-white border-slate-900" : "bg-white text-slate-700 border-slate-200"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="font-bold text-slate-700">
              Preferred Language
              <select value={displayPrefs.language || "English"} onChange={(e) => setDisplayPrefs({ ...displayPrefs, language: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
                <option>English</option><option>Tamil</option><option>Hindi</option><option>Telugu</option><option>Kannada</option><option>Malayalam</option>
              </select>
            </label>
            <label className="font-bold text-slate-700">
              Time Format
              <select value={displayPrefs.time_format || "12h"} onChange={(e) => setDisplayPrefs({ ...displayPrefs, time_format: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
                <option value="12h">12-hour (AM/PM)</option><option value="24h">24-hour</option>
              </select>
            </label>
          </div>
          <button type="button" onClick={() => saveSettings({ display_prefs: displayPrefs })} className="px-4 py-2 rounded-xl bg-teal-600 text-white font-bold">Save Display Preferences</button>
        </div>
      )}

      {subTab === "AI" && (
        <div className="space-y-4 text-xs">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 flex items-center gap-2 font-bold text-emerald-900">
            <ShieldCheck className="w-5 h-5 text-emerald-600 shrink-0" />
            <span>Trained waiting-time model weights (Random Forest, Gradient Boosting, LSTM, GRU) are protected and read-only inside the Doctors Portal.</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {(data?.protected_ai_models || []).map((m: any) => (
              <div key={m.model_name} className="rounded-2xl border border-slate-200 p-3.5 space-y-1">
                <div className="flex justify-between">
                  <b className="text-slate-900">{m.model_name}</b>
                  <span className={`text-[10px] font-black px-2 py-0.5 rounded-full ${m.is_active ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>
                    {m.is_active ? "ACTIVE" : "STANDBY"}
                  </span>
                </div>
                <p className="text-slate-500">Version: {m.version} · Protected</p>
                <p className="font-bold text-sky-800">MAE: {m.mae}m · RMSE: {m.rmse} · R²: {m.r2}</p>
              </div>
            ))}
          </div>

          <div className="space-y-2 max-w-xl">
            <label className="flex items-center justify-between rounded-xl border border-slate-200 p-3 font-bold">
              <span>Auto-Recalculate Queue on Emergency Triage</span>
              <input type="checkbox" checked={Boolean(aiPrefs.auto_recalc_on_emergency)} onChange={(e) => setAiPrefs({ ...aiPrefs, auto_recalc_on_emergency: e.target.checked })} />
            </label>
            <label className="flex items-center justify-between rounded-xl border border-slate-200 p-3 font-bold">
              <span>Notify Doctor on Significant Wait-Time Delay Shift</span>
              <input type="checkbox" checked={Boolean(aiPrefs.notify_on_delay_shift)} onChange={(e) => setAiPrefs({ ...aiPrefs, notify_on_delay_shift: e.target.checked })} />
            </label>
            <button type="button" onClick={() => saveSettings({ ai_prefs: aiPrefs })} className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold">Save AI Notification Preferences</button>
          </div>
        </div>
      )}
    </div>
  );
}
