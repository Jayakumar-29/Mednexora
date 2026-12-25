"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Database, FileCheck2, History, Loader2, Lock, RefreshCw, Settings, Shield } from "lucide-react";
import { api } from "@/services/api";
import AdminPermissionsPanel from "@/components/AdminPermissionsPanel";

export function AdminSecurityModule({ profile, adminAccounts, onRefresh, onNotify }: any) {
  const [secData, setSecData] = useState<any>(null);
  const [receptionists, setReceptionists] = useState<any[]>([]);
  const [hospitals, setHospitals] = useState<any[]>([]);
  const [newRec, setNewRec] = useState({ username: "", password: "", receptionist_id: "", full_name: "", hospital_id: "", shift: "Day Shift (08:00 - 16:00)", counter_number: "Counter 1", mobile_number: "" });

  const loadRecs = useCallback(() => {
    api.getAdminReceptionists().then(setReceptionists).catch(() => []);
    api.getAdminHospitals().then((h) => setHospitals(h || [])).catch(() => []);
  }, []);

  useEffect(() => {
    api.getAdminSecurityOverview().then(setSecData).catch(() => null);
    loadRecs();
  }, [loadRecs]);

  const handleCreateRec = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createAdminReceptionist({
        ...newRec,
        hospital_id: Number(newRec.hospital_id),
      });
      onNotify(`Receptionist ${newRec.receptionist_id.toUpperCase()} created and assigned.`);
      setNewRec({ username: "", password: "", receptionist_id: "", full_name: "", hospital_id: "", shift: "Day Shift (08:00 - 16:00)", counter_number: "Counter 1", mobile_number: "" });
      loadRecs();
    } catch (err: any) {
      onNotify(err.message || "Failed to create receptionist.");
    }
  };

  const handleToggleRec = async (rec: any) => {
    await api.toggleAdminReceptionistStatus(rec.id, !rec.active);
    onNotify(`Receptionist ${rec.receptionist_id} marked ${!rec.active ? "Active" : "Deactivated"}.`);
    loadRecs();
  };

  return (
    <div className="space-y-5">
      {secData && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-[10px] font-bold uppercase text-slate-500">Admin Accounts</p><p className="text-2xl font-black mt-1">{secData.total_admins}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-[10px] font-bold uppercase text-slate-500">Active Admins</p><p className="text-2xl font-black text-emerald-700 mt-1">{secData.active_admins}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-[10px] font-bold uppercase text-slate-500">Denied Attempts</p><p className="text-2xl font-black text-rose-700 mt-1">{secData.denied_attempts_count}</p></div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-[10px] font-bold uppercase text-slate-500">JWT Policy</p><p className="text-sm font-black text-violet-800 mt-2">Min 10-char PW · {secData.password_policy?.jwt_expiry_minutes}m</p></div>
        </div>
      )}
      <AdminPermissionsPanel profile={profile} adminAccounts={adminAccounts} onRefresh={onRefresh} onNotify={onNotify} />

      {/* Receptionist Front-Desk Staff Accounts */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4 text-xs">
        <div>
          <h3 className="text-base font-black text-slate-900">Receptionist Staff Accounts &amp; Multi-Counter Assignment ({receptionists.length})</h3>
          <p className="text-slate-500">Assign individual receptionist accounts per hospital counter and activate or deactivate access</p>
        </div>

        <form onSubmit={handleCreateRec} className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 bg-slate-50 p-3.5 rounded-2xl border border-slate-200">
          <input required placeholder="Receptionist ID (e.g. REC1005)" value={newRec.receptionist_id} onChange={(e) => setNewRec({ ...newRec, receptionist_id: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white" />
          <input required placeholder="Username" value={newRec.username} onChange={(e) => setNewRec({ ...newRec, username: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white" />
          <input required type="password" placeholder="Password (min 8 chars)" value={newRec.password} onChange={(e) => setNewRec({ ...newRec, password: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white" />
          <input required placeholder="Full Name" value={newRec.full_name} onChange={(e) => setNewRec({ ...newRec, full_name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white" />
          <select required value={newRec.hospital_id} onChange={(e) => setNewRec({ ...newRec, hospital_id: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white sm:col-span-2">
            <option value="">Select Hospital...</option>
            {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name} ({h.city})</option>)}
          </select>
          <input placeholder="Counter (e.g. Counter 2)" value={newRec.counter_number} onChange={(e) => setNewRec({ ...newRec, counter_number: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white" />
          <button type="submit" className="rounded-xl bg-violet-700 hover:bg-violet-800 text-white font-black py-2">Add Receptionist</button>
        </form>

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Rec ID / User</th><th className="px-4 py-2.5">Name &amp; Counter</th><th className="px-4 py-2.5">Assigned Hospital</th><th className="px-4 py-2.5">Status</th><th className="px-4 py-2.5">Action</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {receptionists.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 font-mono font-bold">{r.receptionist_id} · {r.username}</td>
                  <td className="px-4 py-2.5">{r.full_name} <span className="text-slate-400">({r.counter_number})</span></td>
                  <td className="px-4 py-2.5 font-semibold">{r.hospital_name}</td>
                  <td className="px-4 py-2.5"><span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${r.active ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"}`}>{r.active ? "ACTIVE" : "DEACTIVATED"}</span></td>
                  <td className="px-4 py-2.5"><button type="button" onClick={() => handleToggleRec(r)} className="px-2.5 py-1 rounded-lg border border-slate-200 font-bold hover:bg-slate-50">{r.active ? "Deactivate" : "Activate"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AdminSettingsModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [settings, setSettings] = useState<any>({});
  const [health, setHealth] = useState<any>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminSystemSettings();
      setSettings(res.settings || {});
      setHealth(res.health || {});
    } catch (err: any) {
      onNotify(err.message || "Unable to load system settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.updateAdminSystemSettings(settings);
      onNotify("Platform system settings saved & audited.");
      await load();
    } catch (err: any) {
      onNotify(err.message || "Failed to update settings.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div>;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 text-xs">
      <form onSubmit={handleSave} className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <Settings className="w-5 h-5 text-violet-700" />
          <h2 className="text-base font-black text-slate-900">Platform Configuration &amp; Appointment Policies</h2>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="font-bold text-slate-700">Platform Name<input value={settings.platform_name || ""} onChange={(e) => setSettings({ ...settings, platform_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          <label className="font-bold text-slate-700">Slot Hold Lock (Minutes)<input type="number" value={settings.slot_hold_minutes ?? 8} onChange={(e) => setSettings({ ...settings, slot_hold_minutes: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          <label className="font-bold text-slate-700">Cancellation Window (Hours)<input type="number" value={settings.cancellation_window_hours ?? 2} onChange={(e) => setSettings({ ...settings, cancellation_window_hours: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          <label className="font-bold text-slate-700">Max Daily Appointments / Patient<input type="number" value={settings.max_daily_appointments_per_patient ?? 3} onChange={(e) => setSettings({ ...settings, max_daily_appointments_per_patient: Number(e.target.value) })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          <label className="font-bold text-slate-700 sm:col-span-2">Platform Tagline<input value={settings.tagline || ""} onChange={(e) => setSettings({ ...settings, tagline: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          <label className="font-bold text-slate-700 sm:col-span-2">Supported Cities (Comma separated)<input value={(settings.supported_cities || []).join(", ")} onChange={(e) => setSettings({ ...settings, supported_cities: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
        </div>
        <label className="flex items-center gap-2 font-bold text-rose-700">
          <input type="checkbox" checked={Boolean(settings.maintenance_mode)} onChange={(e) => setSettings({ ...settings, maintenance_mode: e.target.checked })} />
          Enable Maintenance Mode Notice
        </label>
        <button type="submit" disabled={saving} className="px-5 py-2.5 rounded-xl bg-violet-700 text-white font-black">{saving ? "Saving..." : "Save System Settings"}</button>
      </form>

      <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <Database className="w-5 h-5 text-emerald-600" />
          <h3 className="text-sm font-black text-slate-900">Backend &amp; Database Health</h3>
        </div>
        <div className="space-y-2">
          <div className="flex justify-between bg-emerald-50 border border-emerald-200 p-3 rounded-xl"><span>API Status</span><b className="text-emerald-800">{health.api_status}</b></div>
          <div className="flex justify-between bg-slate-50 p-3 rounded-xl"><span>Database Connectivity</span><b className={health.database_connected ? "text-emerald-700" : "text-rose-700"}>{health.database_connected ? "CONNECTED" : "ERROR"}</b></div>
          <div className="flex justify-between bg-slate-50 p-3 rounded-xl"><span>Hospitals Indexed</span><b>{health.hospitals_indexed}</b></div>
          <div className="flex justify-between bg-slate-50 p-3 rounded-xl"><span>Doctors / Patients</span><b>{health.doctors_registered} / {health.patients_registered}</b></div>
        </div>
        <p className="text-[11px] text-slate-500 flex items-center gap-1.5 pt-2"><Lock className="w-3.5 h-3.5" /> API keys, signing secrets, and tokens are protected server-side and never exposed.</p>
      </div>
    </div>
  );
}

export function AdminVerificationModule({ onNotify, onGlobalRefresh }: { onNotify: (msg: string) => void; onGlobalRefresh: () => void }) {
  const [hospitals, setHospitals] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [docModalHosp, setDocModalHosp] = useState<any>(null);
  const [docForm, setDocForm] = useState({ document_type: "NABH / Clinical Establishment License", license_number: "", issuer: "State Health Dept", expiry_date: "" });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminVerificationQueue(statusFilter);
      setHospitals(res.hospitals || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load verification queue.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleVerifyHospital = async (h: any, nextStatus: string) => {
    if (!window.confirm(`Set ${h.name} verification status to ${nextStatus}?`)) return;
    await api.verifyAdminHospital(h.hospital_id, nextStatus);
    onNotify(`${h.name} marked ${nextStatus}.`);
    await load();
    onGlobalRefresh();
  };

  const handleAddDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docModalHosp) return;
    await api.addAdminVerificationDocument(docModalHosp.hospital_id, { ...docForm, expiry_date: docForm.expiry_date || undefined });
    onNotify(`Verification document recorded for ${docModalHosp.name}.`);
    setDocModalHosp(null);
    await load();
  };

  const handleReviewDoc = async (docId: number, status: string) => {
    await api.reviewAdminVerificationDocument(docId, { status });
    onNotify(`Document marked ${status}.`);
    await load();
  };

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <FileCheck2 className="w-5 h-5 text-violet-600" />
          <div>
            <h2 className="text-base font-black text-slate-900">Hospital Verification &amp; Quality Control ({hospitals.length})</h2>
            <p className="text-xs text-slate-500">Review licenses, document expiry, patient feedback quality flags &amp; verification approvals</p>
          </div>
        </div>
        <div className="flex gap-2 text-xs">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Statuses</option><option value="PRELIMINARY">Preliminary</option><option value="PENDING">Pending</option><option value="VERIFIED">Verified</option><option value="REJECTED">Rejected</option>
          </select>
          <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /></button>
        </div>
      </div>

      <div className="space-y-3 max-h-[540px] overflow-y-auto text-xs">
        {loading ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : hospitals.slice(0, 40).map((h) => (
          <div key={h.hospital_id} className="rounded-2xl border border-slate-200 p-4 space-y-2">
            <div className="flex flex-wrap justify-between items-start gap-2">
              <div>
                <b className="text-sm text-slate-900">{h.name}</b> <span className="text-slate-500">({h.city}, {h.state})</span>
                <p className="text-[11px] text-slate-500">Feedback: {h.feedback_count} ({h.avg_rating} ★) · Quality Flags: {h.quality_flags}</p>
              </div>
              <div className="flex items-center gap-1.5">
                <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-black ${h.verification_status === "VERIFIED" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{h.verification_status}</span>
                <button type="button" onClick={() => setDocModalHosp(h)} className="px-2.5 py-1 rounded-lg bg-slate-100 font-bold">+ Document</button>
                <button type="button" onClick={() => handleVerifyHospital(h, "VERIFIED")} className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-bold">Verify</button>
                <button type="button" onClick={() => handleVerifyHospital(h, "REJECTED")} className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 font-bold">Reject</button>
              </div>
            </div>
            {h.documents?.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {h.documents.map((doc: any) => (
                  <div key={doc.id} className="rounded-xl bg-slate-50 border border-slate-200 px-3 py-1.5 flex items-center gap-2">
                    <span><b>{doc.document_type}</b> ({doc.license_number || "No #"}) · Exp: {doc.expiry_date || "N/A"} · <b>{doc.status}</b></span>
                    {doc.status === "PENDING" && (
                      <button type="button" onClick={() => handleReviewDoc(doc.id, "VERIFIED")} className="text-emerald-700 font-bold underline">Approve</button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {docModalHosp && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={handleAddDoc} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 text-xs shadow-2xl">
            <h3 className="text-base font-black">Add License / Document · {docModalHosp.name}</h3>
            <input required placeholder="Document Type" value={docForm.document_type} onChange={(e) => setDocForm({ ...docForm, document_type: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input placeholder="License / Registration #" value={docForm.license_number} onChange={(e) => setDocForm({ ...docForm, license_number: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input placeholder="Issuing Authority" value={docForm.issuer} onChange={(e) => setDocForm({ ...docForm, issuer: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <label className="block font-bold text-slate-600">Expiry Date<input type="date" value={docForm.expiry_date} onChange={(e) => setDocForm({ ...docForm, expiry_date: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <div className="flex gap-2">
              <button type="button" onClick={() => setDocModalHosp(null)} className="flex-1 py-2 rounded-xl border font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-violet-700 text-white font-bold">Save Document</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function AdminAuditModule() {
  const [logs, setLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [adminUsername, setAdminUsername] = useState("");
  const [moduleFilter, setModuleFilter] = useState("ALL");
  const [startDate, setStartDate] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminPortalAuditLogs({
        adminUsername: adminUsername || undefined,
        module: moduleFilter,
        startDate: startDate || undefined,
      });
      setLogs(res.logs || []);
    } catch {
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [adminUsername, moduleFilter, startDate]);

  useEffect(() => {
    load();
  }, [moduleFilter, startDate]);

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <History className="w-5 h-5 text-violet-600" />
          <div>
            <h2 className="text-base font-black text-slate-900">Tamper-Evident Administrative Audit Trail ({logs.length})</h2>
            <p className="text-xs text-slate-500">Immutable compliance logs filtered by administrator, module &amp; date</p>
          </div>
        </div>
        <div className="flex gap-2 text-xs flex-wrap">
          <input placeholder="Admin username..." value={adminUsername} onChange={(e) => setAdminUsername(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200" />
          <select value={moduleFilter} onChange={(e) => setModuleFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Modules</option><option value="HOSPITALS">Hospitals</option><option value="DOCTORS">Doctors</option>
            <option value="PATIENTS">Patients</option><option value="APPOINTMENTS">Appointments</option><option value="DEPARTMENTS">Departments</option>
            <option value="EMERGENCIES">Emergencies</option><option value="REPORTS">Reports</option><option value="NOTIFICATIONS">Notifications</option>
            <option value="COMPLAINTS">Complaints</option><option value="SETTINGS">Settings</option><option value="VERIFICATION">Verification</option>
          </select>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200" />
          <button type="button" onClick={load} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold">Filter</button>
        </div>
      </div>

      <div className="overflow-x-auto max-h-[480px] border border-slate-100 rounded-2xl">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
            <tr><th className="px-4 py-2.5">Timestamp</th><th className="px-4 py-2.5">Admin</th><th className="px-4 py-2.5">Module / Action</th><th className="px-4 py-2.5">Record</th><th className="px-4 py-2.5">Detail</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? <tr><td colSpan={5} className="py-8 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></td></tr> : logs.map((l) => (
              <tr key={l.id}>
                <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                <td className="px-4 py-2.5 font-bold text-slate-900">{l.admin_username}</td>
                <td className="px-4 py-2.5"><span className="px-2 py-0.5 rounded bg-violet-50 text-violet-800 font-bold mr-1">{l.module}</span>{l.action}</td>
                <td className="px-4 py-2.5 font-mono text-[11px]">{l.entity_type} {l.entity_id ? `#${l.entity_id}` : ""}</td>
                <td className="px-4 py-2.5 text-slate-600">{l.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
