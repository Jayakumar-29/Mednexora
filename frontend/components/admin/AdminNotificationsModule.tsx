"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, Loader2, RefreshCw, Send } from "lucide-react";
import { api } from "@/services/api";

export default function AdminNotificationsModule({ hospitals, onNotify }: { hospitals: any[]; onNotify: (msg: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({ title: "", message: "", target_scope: "ALL", target_hospital_id: "", channel: "IN_APP", template_key: "" });
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminNotificationsConsole();
      setData(res);
    } catch (err: any) {
      onNotify(err.message || "Unable to load notifications.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    try {
      const res = await api.dispatchAdminAnnouncement({
        title: form.title,
        message: form.message,
        target_scope: form.target_scope,
        target_hospital_id: form.target_hospital_id ? Number(form.target_hospital_id) : undefined,
        channel: form.channel,
        template_key: form.template_key || undefined,
      });
      onNotify(`Announcement dispatched to ${res.recipient_count} recipient(s).`);
      setForm({ ...form, title: "", message: "", template_key: "" });
      await load();
    } catch (err: any) {
      onNotify(err.message || "Dispatch failed.");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <form onSubmit={handleDispatch} className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <Send className="w-4 h-4 text-violet-700" />
          <h2 className="text-sm font-black text-slate-900">Broadcast Announcement / Notification</h2>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(data?.templates || []).map((t: any) => (
            <button key={t.key} type="button" onClick={() => setForm({ ...form, title: t.title, message: t.message, template_key: t.key })} className="px-2.5 py-1 rounded-lg bg-violet-50 text-violet-800 border border-violet-200 font-bold">
              {t.key.replace("_", " ")}
            </button>
          ))}
        </div>
        <select value={form.target_scope} onChange={(e) => setForm({ ...form, target_scope: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2 font-semibold">
          <option value="ALL">All Platform Users</option>
          <option value="PATIENTS">Patients Only</option>
          <option value="DOCTORS">Doctors Only</option>
          <option value="HOSPITALS">Selected Hospital Staff</option>
        </select>
        {(form.target_scope === "HOSPITALS" || form.target_scope === "DOCTORS") && (
          <select value={form.target_hospital_id} onChange={(e) => setForm({ ...form, target_hospital_id: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2">
            <option value="">All Partner Hospitals</option>
            {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
          </select>
        )}
        <input required placeholder="Announcement title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full rounded-xl border border-slate-300 px-3 py-2" />
        <textarea required rows={3} placeholder="Announcement message..." value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} className="w-full rounded-xl border border-slate-300 p-3" />
        <button type="submit" disabled={sending} className="w-full py-2.5 rounded-xl bg-violet-700 hover:bg-violet-800 text-white font-black disabled:opacity-50">
          {sending ? "Dispatching..." : "Dispatch Platform Notification"}
        </button>
      </form>

      <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <div className="flex justify-between items-center border-b border-slate-100 pb-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-1.5"><Bell className="w-4 h-4 text-violet-600" /> Announcement Delivery History</h3>
          <button type="button" onClick={load} className="p-1.5 rounded-xl border border-slate-200"><RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /></button>
        </div>
        {loading ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : (
          <div className="space-y-2 max-h-[380px] overflow-y-auto text-xs">
            {(data?.announcements || []).length === 0 ? (
              <p className="text-slate-500 py-8 text-center">No administrative announcements dispatched yet.</p>
            ) : (
              data.announcements.map((a: any) => (
                <div key={a.id} className="rounded-2xl border border-slate-200 bg-slate-50 p-3 space-y-1">
                  <div className="flex justify-between font-bold text-slate-900">
                    <span>{a.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">{a.delivered_count}/{a.recipient_count} Delivered</span>
                  </div>
                  <p className="text-slate-600">{a.message}</p>
                  <p className="text-[10px] text-slate-400">{a.target_scope} · {a.created_at}</p>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
