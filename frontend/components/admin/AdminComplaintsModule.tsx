"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, MessageSquareWarning, Plus, RefreshCw } from "lucide-react";
import { api } from "@/services/api";

export default function AdminComplaintsModule({ hospitals, onNotify }: { hospitals: any[]; onNotify: (msg: string) => void }) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [sourceRole, setSourceRole] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [showNew, setShowNew] = useState(false);
  const [form, setForm] = useState({ source_role: "PATIENT", hospital_id: "", category: "SERVICE", subject: "", description: "", priority: "MEDIUM" });
  const [resolving, setResolving] = useState<any>(null);
  const [resNote, setResNote] = useState("");
  const [resStatus, setResStatus] = useState("RESOLVED");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminComplaints(sourceRole, statusFilter);
      setData(res);
    } catch (err: any) {
      onNotify(err.message || "Unable to load complaints.");
    } finally {
      setLoading(false);
    }
  }, [sourceRole, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createAdminComplaint({ ...form, hospital_id: form.hospital_id ? Number(form.hospital_id) : undefined });
    onNotify("Complaint logged.");
    setShowNew(false);
    setForm({ source_role: "PATIENT", hospital_id: "", category: "SERVICE", subject: "", description: "", priority: "MEDIUM" });
    await load();
  };

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resolving) return;
    await api.resolveAdminComplaint(resolving.id, resolving.kind, { status: resStatus, resolution_note: resNote, assigned_staff: "Support Admin" });
    onNotify(`${resolving.kind} #${resolving.id} updated to ${resStatus}.`);
    setResolving(null);
    setResNote("");
    await load();
  };

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <MessageSquareWarning className="w-5 h-5 text-violet-600" />
          <div>
            <h2 className="text-base font-black text-slate-900">Complaints &amp; Support Desk ({data?.total ?? 0})</h2>
            <p className="text-xs text-slate-500">Pending: {data?.pending_count ?? 0} · Resolved: {data?.resolved_count ?? 0}</p>
          </div>
        </div>
        <div className="flex gap-2 text-xs">
          <button type="button" onClick={() => setShowNew(!showNew)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-violet-700 text-white font-bold">
            <Plus className="w-3.5 h-3.5" /> Log Complaint
          </button>
          <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /></button>
        </div>
      </div>

      <div className="flex gap-2 text-xs">
        <select value={sourceRole} onChange={(e) => setSourceRole(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
          <option value="ALL">All Sources</option><option value="PATIENT">Patient</option><option value="DOCTOR">Doctor</option><option value="HOSPITAL">Hospital</option>
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-1.5 rounded-xl border border-slate-200 font-semibold">
          <option value="ALL">All Statuses</option><option value="OPEN">Open</option><option value="IN_PROGRESS">In Progress</option><option value="RESOLVED">Resolved</option>
        </select>
      </div>

      {showNew && (
        <form onSubmit={handleCreate} className="rounded-2xl border border-violet-200 bg-violet-50/40 p-4 space-y-2.5 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <select value={form.source_role} onChange={(e) => setForm({ ...form, source_role: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2">
              <option value="PATIENT">Patient</option><option value="DOCTOR">Doctor</option><option value="HOSPITAL">Hospital</option>
            </select>
            <select value={form.hospital_id} onChange={(e) => setForm({ ...form, hospital_id: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2">
              <option value="">Platform / General</option>
              {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
            </select>
            <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2">
              <option value="LOW">LOW</option><option value="MEDIUM">MEDIUM</option><option value="HIGH">HIGH</option><option value="CRITICAL">CRITICAL</option>
            </select>
          </div>
          <input required placeholder="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2" />
          <textarea required rows={2} placeholder="Complaint details..." value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-xl border border-slate-300 bg-white p-2.5" />
          <button type="submit" className="px-4 py-2 rounded-xl bg-violet-700 text-white font-bold">Submit Complaint</button>
        </form>
      )}

      <div className="space-y-2.5 max-h-[420px] overflow-y-auto text-xs">
        {loading ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : (data?.items || []).map((item: any) => (
          <div key={`${item.kind}-${item.id}`} className="rounded-2xl border border-slate-200 p-4 space-y-1.5">
            <div className="flex justify-between items-start gap-2">
              <div>
                <span className="px-2 py-0.5 rounded bg-slate-900 text-white text-[10px] font-bold mr-2">{item.source_role}</span>
                <b className="text-slate-900">{item.subject}</b>
                <span className="text-slate-500 ml-2">· {item.hospital_name} · {item.created_at}</span>
              </div>
              <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-bold">{item.status}</span>
            </div>
            <p className="text-slate-600">{item.description}</p>
            {item.resolution_note && <p className="text-emerald-800 bg-emerald-50 rounded-xl p-2 font-semibold">Resolution: {item.resolution_note}</p>}
            <div className="flex justify-end">
              <button type="button" onClick={() => { setResolving(item); setResNote(item.resolution_note || ""); setResStatus("RESOLVED"); }} className="px-3 py-1 rounded-xl bg-slate-900 text-white font-bold">
                Respond / Update
              </button>
            </div>
          </div>
        ))}
      </div>

      {resolving && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={handleResolve} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 text-xs shadow-2xl">
            <h3 className="text-base font-black">Resolve {resolving.kind} #{resolving.id}</h3>
            <select value={resStatus} onChange={(e) => setResStatus(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3 py-2 font-bold">
              <option value="ASSIGNED">Assigned</option><option value="IN_PROGRESS">In Progress</option><option value="RESOLVED">Resolved</option><option value="CLOSED">Closed</option>
            </select>
            <textarea required rows={3} placeholder="Staff response / resolution note..." value={resNote} onChange={(e) => setResNote(e.target.value)} className="w-full rounded-xl border border-slate-300 p-2.5" />
            <div className="flex gap-2">
              <button type="button" onClick={() => setResolving(null)} className="flex-1 py-2 rounded-xl border border-slate-200 font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-emerald-600 text-white font-bold">Save Resolution</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
