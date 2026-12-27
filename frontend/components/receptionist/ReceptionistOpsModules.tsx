"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Bell, CreditCard, Download, Loader2, Lock, Printer, Send, Settings } from "lucide-react";
import { api } from "@/services/api";

export function ReceptionistNotificationsBillingModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [notifs, setNotifs] = useState<any[]>([]);
  const [fees, setFees] = useState<any[]>([]);
  const [msgForm, setMsgForm] = useState({ appointment_id: "", title: "", message: "" });
  const [q, setQ] = useState("");

  const load = useCallback(async () => {
    try {
      const [nRes, bRes] = await Promise.all([
        api.getReceptionistNotifications(),
        api.getReceptionistBillingFees(q || undefined),
      ]);
      setNotifs(nRes.notifications || []);
      setFees(bRes.items || []);
    } catch {
      // handled safely
    }
  }, [q]);

  useEffect(() => {
    load();
  }, [load]);

  const sendNotice = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.sendReceptionistPatientNotification({
        appointment_id: msgForm.appointment_id ? Number(msgForm.appointment_id) : undefined,
        title: msgForm.title,
        message: msgForm.message,
      });
      onNotify("Notification sent to patient portal.");
      setMsgForm({ appointment_id: "", title: "", message: "" });
    } catch (err: any) {
      onNotify(err.message || "Notification dispatch failed.");
    }
  };

  return (
    <div className="space-y-5 text-xs">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={sendNotice} className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><Send className="w-4 h-4 text-cyan-700" /> Send Patient Notification</h3>
          <input required placeholder="Appointment ID (numeric) *" value={msgForm.appointment_id} onChange={(e) => setMsgForm({ ...msgForm, appointment_id: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
          <input required placeholder="Notification Title *" value={msgForm.title} onChange={(e) => setMsgForm({ ...msgForm, title: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
          <textarea required rows={3} placeholder="Reminder, doctor ready, or delay notice..." value={msgForm.message} onChange={(e) => setMsgForm({ ...msgForm, message: e.target.value })} className="w-full rounded-xl border border-slate-300 p-3" />
          <button type="submit" className="w-full py-2.5 rounded-xl bg-cyan-700 text-white font-black">Dispatch Notification</button>
        </form>

        <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><Bell className="w-4 h-4 text-rose-600" /> Desk Notification Feed ({notifs.length})</h3>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {notifs.map((n) => (
              <div key={n.id} className="rounded-xl bg-slate-50 border border-slate-200 p-2.5">
                <div className="flex justify-between"><b>{n.title}</b><span className="text-slate-400">{n.created_at}</span></div>
                <p className="text-slate-600 mt-0.5">{n.message}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Verified Consultation Fee Schedule & Counter Slips */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <div className="flex flex-wrap justify-between items-center gap-2">
          <div>
            <h3 className="text-base font-black text-slate-900 flex items-center gap-2"><CreditCard className="w-4 h-4 text-emerald-600" /> Consultation Fee Slips &amp; Billing Assistance</h3>
            <p className="text-slate-500">Displays verified doctor consultation fees from MedNexora records (counter billing; no fabricated online payment gateway)</p>
          </div>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search code, patient, doctor..." className="px-3 py-1.5 rounded-xl border border-slate-200" />
        </div>
        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Apt Code</th><th className="px-4 py-2.5">Patient</th><th className="px-4 py-2.5">Doctor</th><th className="px-4 py-2.5">Fee</th><th className="px-4 py-2.5">Payment Status</th><th className="px-4 py-2.5">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {fees.slice(0, 20).map((f) => (
                <tr key={f.appointment_id}>
                  <td className="px-4 py-2.5 font-mono font-bold">{f.appointment_code}</td>
                  <td className="px-4 py-2.5">{f.patient_name}</td>
                  <td className="px-4 py-2.5">{f.doctor_name} ({f.department})</td>
                  <td className="px-4 py-2.5 font-black">{f.consultation_fee != null ? `₹${f.consultation_fee}` : "Not Published"}</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${f.payment_status === "SUCCESSFUL" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>
                      {f.payment_mode || "PAY_AT_HOSPITAL"} · {f.payment_status || f.fee_status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 flex items-center gap-1.5">
                    {f.transaction_id && f.payment_mode === "PAY_AT_HOSPITAL" && f.payment_status === "PENDING" && (
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await api.verifyReceptionistOfflinePayment(f.transaction_id);
                            onNotify(`Verified offline counter payment for ${f.appointment_code}.`);
                            load();
                          } catch (err: any) {
                            onNotify(err.message || "Verification failed.");
                          }
                        }}
                        className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-bold"
                      >
                        Mark Offline Paid
                      </button>
                    )}
                    <button type="button" onClick={() => window.print()} className="px-2.5 py-1 rounded-lg bg-slate-100 font-bold inline-flex items-center gap-1"><Printer className="w-3 h-3" /> Print Slip</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ReceptionistReportsModule() {
  const [data, setData] = useState<any>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [department, setDepartment] = useState("ALL");

  const load = useCallback(async () => {
    try {
      const res = await api.getReceptionistReports({
        startDate: startDate || undefined,
        endDate: endDate || undefined,
        department,
      });
      setData(res);
    } catch {
      setData({ doctor_wise: [], by_source: {}, total_appointments: 0 });
    }
  }, [startDate, endDate, department]);

  useEffect(() => {
    load();
  }, [load]);

  const exportCsv = () => {
    const rows = [["Doctor", "Total", "Completed", "Cancelled", "No-Show"]];
    for (const d of data?.doctor_wise || []) {
      rows.push([d.doctor_name, d.total, d.completed, d.cancelled, d.no_show]);
    }
    const csv = rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "mednexora_receptionist_report.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!data) return <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></div>;

  return (
    <div className="space-y-4 text-xs">
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap justify-between items-center gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-cyan-700" />
            <div>
              <h2 className="text-base font-black text-slate-900">Receptionist &amp; Front-Desk Analytics · {data.hospital_name}</h2>
              <p className="text-slate-500">Online, offline, walk-in, urgent, doctor-wise &amp; staff audit metrics</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200" />
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200" />
            <input placeholder="Department filter..." value={department === "ALL" ? "" : department} onChange={(e) => setDepartment(e.target.value || "ALL")} className="px-3 py-1.5 rounded-xl border border-slate-200" />
            <button type="button" onClick={exportCsv} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold inline-flex items-center gap-1"><Download className="w-3.5 h-3.5" /> CSV</button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-6 gap-3">
          <div className="rounded-2xl bg-slate-50 border p-3"><p className="text-[10px] font-bold text-slate-500">Total</p><p className="text-xl font-black">{data.total_appointments}</p></div>
          <div className="rounded-2xl bg-sky-50 border border-sky-200 p-3"><p className="text-[10px] font-bold text-sky-700">Online</p><p className="text-xl font-black">{data.by_source?.ONLINE ?? 0}</p></div>
          <div className="rounded-2xl bg-cyan-50 border border-cyan-200 p-3"><p className="text-[10px] font-bold text-cyan-800">Offline</p><p className="text-xl font-black">{data.by_source?.OFFLINE ?? 0}</p></div>
          <div className="rounded-2xl bg-teal-50 border border-teal-200 p-3"><p className="text-[10px] font-bold text-teal-800">Walk-In</p><p className="text-xl font-black">{data.by_source?.WALK_IN ?? 0}</p></div>
          <div className="rounded-2xl bg-amber-50 border border-amber-200 p-3"><p className="text-[10px] font-bold text-amber-800">Urgent</p><p className="text-xl font-black">{data.by_source?.URGENT ?? 0}</p></div>
          <div className="rounded-2xl bg-emerald-50 border border-emerald-200 p-3"><p className="text-[10px] font-bold text-emerald-800">Avg Wait</p><p className="text-xl font-black">{data.avg_wait_minutes != null ? `${data.avg_wait_minutes}m` : "Live"}</p></div>
        </div>

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Doctor</th><th className="px-4 py-2.5">Total</th><th className="px-4 py-2.5">Completed</th><th className="px-4 py-2.5">Cancelled</th><th className="px-4 py-2.5">No-Show</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.doctor_wise || []).map((d: any) => (
                <tr key={d.doctor_name}><td className="px-4 py-2 font-bold">{d.doctor_name}</td><td className="px-4 py-2">{d.total}</td><td className="px-4 py-2 text-emerald-700 font-bold">{d.completed}</td><td className="px-4 py-2 text-rose-700">{d.cancelled}</td><td className="px-4 py-2">{d.no_show}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function ReceptionistProfileSettingsModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [profile, setProfile] = useState<any>(null);
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "" });

  const load = useCallback(async () => {
    try {
      const res = await api.getReceptionistProfile();
      setProfile(res);
    } catch (err: any) {
      onNotify(err.message || "Unable to load profile.");
    }
  }, [onNotify]);

  useEffect(() => {
    load();
  }, [load]);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateReceptionistProfile({
      full_name: profile.full_name,
      shift: profile.shift,
      counter_number: profile.counter_number,
      notification_prefs: profile.notification_prefs,
    });
    onNotify("Receptionist profile & shift preferences updated.");
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.changeReceptionistPassword(pwForm);
      onNotify(res.message);
      setPwForm({ current_password: "", new_password: "" });
    } catch (err: any) {
      onNotify(err.message || "Password change failed.");
    }
  };

  if (!profile) return <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></div>;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 text-xs">
      <form onSubmit={saveProfile} className="lg:col-span-6 rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
        <h3 className="text-base font-black text-slate-900 flex items-center gap-2"><Settings className="w-4 h-4 text-cyan-700" /> Staff Profile · {profile.receptionist_id}</h3>
        <p className="text-slate-500">Assigned Hospital: <b>{profile.hospital_name}</b> · Department: <b>{profile.department}</b></p>
        <input value={profile.full_name || ""} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} placeholder="Full Name" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
        <input value={profile.shift || ""} onChange={(e) => setProfile({ ...profile, shift: e.target.value })} placeholder="Shift Hours" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
        <input value={profile.counter_number || ""} onChange={(e) => setProfile({ ...profile, counter_number: e.target.value })} placeholder="Counter Number" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
        <div className="flex flex-wrap gap-1 pt-1">
          {(profile.permissions || []).map((p: string) => (
            <span key={p} className="px-2 py-0.5 rounded bg-cyan-50 text-cyan-800 font-bold">{p}</span>
          ))}
        </div>
        <button type="submit" className="px-4 py-2 rounded-xl bg-cyan-700 text-white font-black">Save Profile</button>
      </form>

      <div className="lg:col-span-6 space-y-4">
        <form onSubmit={changePassword} className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><Lock className="w-4 h-4 text-rose-600" /> Security &amp; Password Update</h3>
          <input required type="password" placeholder="Current Password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
          <input required type="password" minLength={8} placeholder="New Password (min 8 chars)" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
          <button type="submit" className="px-4 py-2 rounded-xl bg-slate-900 text-white font-black">Update Password</button>
        </form>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
          <h4 className="text-sm font-black text-slate-900">Your Audit Activity ({profile.activity_history?.length || 0})</h4>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {(profile.activity_history || []).map((a: any, i: number) => (
              <div key={i} className="rounded-xl bg-slate-50 border p-2 flex justify-between">
                <span><b>{a.action}</b>: {a.detail}</span>
                <span className="text-slate-400 ml-2 shrink-0">{a.created_at}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
