"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, Plus, RefreshCw, Search, Stethoscope } from "lucide-react";
import { api } from "@/services/api";

export default function AdminDepartmentsModule({ hospitals, onNotify }: { hospitals: any[]; onNotify: (msg: string) => void }) {
  const [depts, setDepts] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [hospitalId, setHospitalId] = useState("");
  const [search, setSearch] = useState("");
  const [form, setForm] = useState({ hospital_id: "", name: "", specialty_category: "Medical Specialty", description: "", emergency_available: true });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminDepartments(hospitalId ? Number(hospitalId) : undefined, search || undefined);
      setDepts(res.departments || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load departments.");
    } finally {
      setLoading(false);
    }
  }, [hospitalId, search]);

  useEffect(() => {
    load();
  }, [hospitalId]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.hospital_id || !form.name.trim()) return;
    try {
      await api.createAdminDepartment({ ...form, hospital_id: Number(form.hospital_id) });
      onNotify(`Department '${form.name}' added.`);
      setForm({ ...form, name: "", description: "" });
      await load();
    } catch (err: any) {
      onNotify(err.message || "Failed to create department.");
    }
  };

  const toggleAvailable = async (dept: any) => {
    await api.updateAdminDepartment(dept.id, { available: !dept.available });
    onNotify(`${dept.name} set to ${!dept.available ? "active" : "inactive"}.`);
    await load();
  };

  return (
    <div className="space-y-5">
      <form onSubmit={handleAdd} className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
        <div className="flex items-center gap-2 font-black text-slate-900 text-sm">
          <Plus className="w-4 h-4 text-violet-700" /> Add Medical Department &amp; Specialization
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
          <select required value={form.hospital_id} onChange={(e) => setForm({ ...form, hospital_id: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2">
            <option value="">Select Hospital...</option>
            {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
          </select>
          <input required placeholder="Specialty (e.g. Cardiology)" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <input placeholder="Category (e.g. Super Specialty)" value={form.specialty_category} onChange={(e) => setForm({ ...form, specialty_category: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <button type="submit" className="rounded-xl bg-violet-700 hover:bg-violet-800 text-white font-bold px-4 py-2">Add Department</button>
        </div>
      </form>

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-1.5">
            <Stethoscope className="w-4 h-4 text-violet-600" /> Hospital Departments &amp; Specialties ({depts.length})
          </h3>
          <div className="flex gap-2 text-xs">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input placeholder="Search specialty..." value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200" />
            </div>
            <select value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="px-2.5 py-1.5 rounded-xl border border-slate-200 max-w-[200px]">
              <option value="">All Hospitals</option>
              {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
            </select>
            <button type="button" onClick={load} className="p-1.5 rounded-xl border border-slate-200"><RefreshCw className="w-4 h-4" /></button>
          </div>
        </div>

        <div className="overflow-x-auto max-h-[420px] border border-slate-100 rounded-2xl">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Department</th><th className="px-4 py-2.5">Hospital</th><th className="px-4 py-2.5">Doctors</th><th className="px-4 py-2.5">Treatments</th><th className="px-4 py-2.5">Status</th><th className="px-4 py-2.5 text-right">Action</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? <tr><td colSpan={6} className="py-8 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></td></tr> : depts.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-2.5 font-bold text-slate-900">{d.name}<span className="block text-[10px] font-normal text-slate-500">{d.specialty_category}</span></td>
                  <td className="px-4 py-2.5 text-slate-700">{d.hospital_name}</td>
                  <td className="px-4 py-2.5 font-bold">{d.doctors_count}</td>
                  <td className="px-4 py-2.5">{d.treatments_count}</td>
                  <td className="px-4 py-2.5"><span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${d.available ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>{d.available ? "ACTIVE" : "INACTIVE"}</span></td>
                  <td className="px-4 py-2.5 text-right">
                    <button type="button" onClick={() => toggleAvailable(d)} className="text-violet-700 font-bold hover:underline">{d.available ? "Deactivate" : "Activate"}</button>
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
