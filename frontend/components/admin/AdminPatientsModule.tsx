"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, Lock, RefreshCw, Search, ShieldCheck, Users } from "lucide-react";
import { api } from "@/services/api";

export default function AdminPatientsModule({ onNotify }: { onNotify: (msg: string) => void }) {
  const [patients, setPatients] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [duplicatesOnly, setDuplicatesOnly] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminPortalPatients({
        search: search || undefined,
        statusFilter,
        duplicatesOnly,
      });
      setPatients(res.patients || []);
    } catch (err: any) {
      onNotify(err.message || "Permission denied or unable to load patients.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, duplicatesOnly, onNotify]);

  useEffect(() => {
    load();
  }, [statusFilter, duplicatesOnly]);

  const handleToggle = async (p: any) => {
    if (!window.confirm(`${p.is_active ? "Deactivate" : "Activate"} patient account for ${p.full_name}?`)) return;
    try {
      await api.toggleAdminPatientStatus(p.patient_id, !p.is_active, "Administrative account review");
      onNotify(`Patient #${p.patient_id} updated.`);
      await load();
    } catch (err: any) {
      onNotify(err.message || "Failed to update patient status.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-900 flex items-center gap-2">
        <Lock className="w-4 h-4 text-amber-700 shrink-0" />
        <span>Privacy Protection Active: Patient diagnoses, clinical notes, laboratory reports, and prescriptions are excluded from administrative account management and access is logged.</span>
      </div>

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-violet-600" />
            <div>
              <h2 className="text-base font-black text-slate-900">Registered Patient Account Directory ({patients.length})</h2>
              <p className="text-xs text-slate-500">Verification, duplicate mobile detection &amp; authorized account governance</p>
            </div>
          </div>
          <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200 text-slate-600">
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-violet-600" : ""}`} />
          </button>
        </div>

        <div className="flex flex-wrap gap-2 text-xs items-center">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input type="text" placeholder="Search patient ID, name, mobile..." value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200" />
          </div>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Accounts</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option>
          </select>
          <label className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 font-bold">
            <input type="checkbox" checked={duplicatesOnly} onChange={(e) => setDuplicatesOnly(e.target.checked)} /> Duplicate Flags Only
          </label>
          <button type="button" onClick={load} className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold">Search</button>
        </div>

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full min-w-[820px] text-left text-xs">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500 border-b border-slate-100">
              <tr>
                <th className="px-4 py-3">Patient ID &amp; Name</th>
                <th className="px-4 py-3">Contact &amp; Area</th>
                <th className="px-4 py-3">Verification</th>
                <th className="px-4 py-3">Appointment Stats</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Account Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={6} className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-violet-600" /></td></tr>
              ) : (
                patients.map((p) => (
                  <tr key={p.patient_id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <p className="font-extrabold text-slate-900">#{p.patient_id} · {p.full_name}</p>
                      <p className="text-[11px] text-slate-500">@{p.username} · Joined {p.registered_at}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{p.mobile_number || "Not provided"}</p>
                      <p className="text-[11px] text-slate-500">{p.city_area || "Location pending"}</p>
                    </td>
                    <td className="px-4 py-3 space-y-1">
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${p.account_verified ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>
                        <ShieldCheck className="w-3 h-3" /> {p.account_verified ? "Mobile Verified" : "Unverified"}
                      </span>
                      {p.is_duplicate_flag && <span className="block text-[10px] font-black text-rose-700">Duplicate Mobile Flag</span>}
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      <b>{p.appointments_total}</b> total ({p.appointments_completed} done · {p.appointments_cancelled} cancelled)
                    </td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${p.is_active ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>
                        {p.is_active ? "ACTIVE" : "INACTIVE"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button type="button" onClick={() => handleToggle(p)} className="px-3 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-bold">
                        {p.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
