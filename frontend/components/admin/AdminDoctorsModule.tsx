"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Edit3, Eye, Loader2, Plus, RefreshCw, Search, Star, Stethoscope, XCircle } from "lucide-react";
import { api } from "@/services/api";

interface AdminDoctorsModuleProps {
  hospitals: any[];
  canManageDoctors: boolean;
  onNotify: (msg: string) => void;
  onGlobalRefresh: () => void;
}

export default function AdminDoctorsModule({ hospitals, canManageDoctors, onNotify, onGlobalRefresh }: AdminDoctorsModuleProps) {
  const [doctors, setDoctors] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [hospitalId, setHospitalId] = useState<string>("");
  const [verFilter, setVerFilter] = useState("ALL");
  const [activeFilter, setActiveFilter] = useState("ALL");

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    username: "", password: "", doctor_id: "", full_name: "", specialization: "", hospital_id: "", mobile_number: "",
  });

  const [editingDoc, setEditingDoc] = useState<any>(null);
  const [editForm, setEditForm] = useState<any>({});
  const [inspectDoc, setInspectDoc] = useState<any>(null);
  const [workloadData, setWorkloadData] = useState<any>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAdminPortalDoctors({
        search: search || undefined,
        hospitalId: hospitalId ? Number(hospitalId) : undefined,
        verificationStatus: verFilter,
        activeFilter,
      });
      setDoctors(res.doctors || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load doctors.");
    } finally {
      setLoading(false);
    }
  }, [search, hospitalId, verFilter, activeFilter]);

  useEffect(() => {
    load();
  }, [verFilter, activeFilter, hospitalId]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createAdminDoctor({
        ...createForm,
        hospital_id: Number(createForm.hospital_id),
        mobile_number: createForm.mobile_number || undefined,
      });
      onNotify("Doctor account created & synchronized.");
      setShowCreate(false);
      setCreateForm({ username: "", password: "", doctor_id: "", full_name: "", specialization: "", hospital_id: "", mobile_number: "" });
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to create doctor.");
    }
  };

  const handleVerify = async (doc: any, nextStatus: "VERIFIED" | "REJECTED") => {
    if (!window.confirm(`${nextStatus === "VERIFIED" ? "Approve" : "Reject"} verification for ${doc.full_name}?`)) return;
    try {
      await api.verifyAdminDoctor(doc.id, { verification_status: nextStatus });
      onNotify(`${doc.full_name} verification set to ${nextStatus}.`);
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Verification update failed.");
    }
  };

  const handleToggleActive = async (doc: any) => {
    if (!window.confirm(`${doc.is_active ? "Deactivate" : "Activate"} ${doc.full_name}?`)) return;
    try {
      await api.editAdminDoctorProfile(doc.id, { is_active: !doc.is_active });
      onNotify(`${doc.full_name} is now ${doc.is_active ? "inactive" : "active"}.`);
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Status update failed.");
    }
  };

  const openEdit = (doc: any) => {
    setEditingDoc(doc);
    setEditForm({
      full_name: doc.full_name,
      specialization: doc.specialization,
      department: doc.department,
      qualification: doc.qualification,
      experience_years: doc.experience_years,
      registration_number: doc.registration_number,
      hospital_id: doc.hospital_id || "",
      mobile_number: doc.mobile_number || "",
      email: doc.email || "",
    });
  };

  const handleEditSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDoc) return;
    try {
      await api.editAdminDoctorProfile(editingDoc.id, {
        ...editForm,
        hospital_id: editForm.hospital_id ? Number(editForm.hospital_id) : undefined,
        experience_years: Number(editForm.experience_years || 0),
      });
      onNotify(`Updated profile for ${editingDoc.full_name}.`);
      setEditingDoc(null);
      await load();
      onGlobalRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to update doctor.");
    }
  };

  const openWorkload = async (doc: any) => {
    setInspectDoc(doc);
    setWorkloadData(null);
    const res = await api.getAdminDoctorWorkload(doc.id).catch(() => null);
    setWorkloadData(res);
  };

  return (
    <div className="space-y-5">
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-black text-slate-900">Doctor Directory, Credentials &amp; Workload ({doctors.length})</h2>
            <p className="text-xs text-slate-500">Approve registrations, edit qualifications, assign hospitals/departments &amp; synchronize Patient discovery</p>
          </div>
          <div className="flex items-center gap-2">
            {canManageDoctors && (
              <button type="button" onClick={() => setShowCreate(!showCreate)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-violet-700 hover:bg-violet-800 text-white text-xs font-bold">
                <Plus className="w-3.5 h-3.5" /> Add Doctor
              </button>
            )}
            <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200 text-slate-600">
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-violet-600" : ""}`} />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input type="text" placeholder="Search doctor name, ID, specialty..." value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200" />
          </div>
          <select value={hospitalId} onChange={(e) => setHospitalId(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 font-semibold max-w-[220px]">
            <option value="">All Hospitals</option>
            {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
          </select>
          <select value={verFilter} onChange={(e) => setVerFilter(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Verification</option><option value="VERIFIED">Verified</option><option value="PENDING">Pending</option><option value="REJECTED">Rejected</option>
          </select>
          <select value={activeFilter} onChange={(e) => setActiveFilter(e.target.value)} className="px-3 py-2 rounded-xl border border-slate-200 font-semibold">
            <option value="ALL">All Status</option><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option>
          </select>
          <button type="button" onClick={load} className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold">Filter</button>
        </div>

        {showCreate && canManageDoctors && (
          <form onSubmit={handleCreate} className="rounded-2xl border border-violet-200 bg-violet-50/40 p-4 grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <input required placeholder="Full Name" value={createForm.full_name} onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
            <input required placeholder="Doctor ID (e.g. DOC2001)" value={createForm.doctor_id} onChange={(e) => setCreateForm({ ...createForm, doctor_id: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
            <input required placeholder="Specialization" value={createForm.specialization} onChange={(e) => setCreateForm({ ...createForm, specialization: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
            <input required placeholder="Username" value={createForm.username} onChange={(e) => setCreateForm({ ...createForm, username: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
            <input required minLength={10} type="password" placeholder="Temp Password (min 10 chars)" value={createForm.password} onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2" />
            <select required value={createForm.hospital_id} onChange={(e) => setCreateForm({ ...createForm, hospital_id: e.target.value })} className="rounded-xl border border-slate-300 bg-white px-3 py-2">
              <option value="">Assign Hospital...</option>
              {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
            </select>
            <div className="sm:col-span-3 flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="px-4 py-1.5 rounded-xl border border-slate-200 bg-white font-bold">Cancel</button>
              <button type="submit" className="px-4 py-1.5 rounded-xl bg-violet-700 text-white font-bold">Create Doctor</button>
            </div>
          </form>
        )}

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full min-w-[900px] text-left text-xs">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500 border-b border-slate-100">
              <tr>
                <th className="px-4 py-3">Doctor &amp; Credentials</th>
                <th className="px-4 py-3">Hospital &amp; Dept</th>
                <th className="px-4 py-3">Schedule &amp; Workload</th>
                <th className="px-4 py-3">Rating</th>
                <th className="px-4 py-3">Verification &amp; Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={6} className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-violet-600" /></td></tr>
              ) : (
                doctors.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <p className="font-extrabold text-slate-900">{d.full_name} <span className="text-[10px] font-mono text-slate-400">({d.doctor_id})</span></p>
                      <p className="text-[11px] text-slate-500">{d.qualification} · {d.experience_years} yrs · Reg: {d.registration_number}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{d.hospital_name || "Unassigned"}</p>
                      <p className="text-[11px] text-sky-700 font-semibold">{d.specialization}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{d.working_hours} ({d.today_status})</p>
                      <p className="text-[11px] text-slate-500">{d.total_appointments} total · {d.active_workload} queued</p>
                    </td>
                    <td className="px-4 py-3 font-black text-amber-700">
                      <Star className="w-3.5 h-3.5 inline fill-amber-400 text-amber-400 mr-0.5" />
                      {Number(d.rating ?? 0).toFixed(1)} ({d.review_count})
                    </td>
                    <td className="px-4 py-3 space-y-1">
                      <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-black ${d.verification_status === "VERIFIED" ? "bg-emerald-50 text-emerald-800" : d.verification_status === "REJECTED" ? "bg-rose-50 text-rose-800" : "bg-amber-50 text-amber-800"}`}>
                        {d.verification_status}
                      </span>
                      <span className={`block text-[10px] font-bold ${d.is_active ? "text-emerald-700" : "text-rose-700"}`}>
                        {d.is_active ? "● ACTIVE" : "● INACTIVE"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex justify-end gap-1.5 flex-wrap">
                        <button type="button" onClick={() => openWorkload(d)} className="px-2 py-1 rounded-lg border border-slate-200 hover:bg-slate-100 font-bold" title="View Schedule & History">
                          <Eye className="w-3 h-3 inline" /> Details
                        </button>
                        {canManageDoctors && (
                          <>
                            <button type="button" onClick={() => openEdit(d)} className="px-2 py-1 rounded-lg bg-sky-50 text-sky-800 border border-sky-200 font-bold">
                              <Edit3 className="w-3 h-3 inline" /> Edit
                            </button>
                            {d.verification_status !== "VERIFIED" && (
                              <button type="button" onClick={() => handleVerify(d, "VERIFIED")} className="px-2 py-1 rounded-lg bg-emerald-600 text-white font-bold">Approve</button>
                            )}
                            <button type="button" onClick={() => handleToggleActive(d)} className="px-2 py-1 rounded-lg bg-violet-50 text-violet-800 border border-violet-200 font-bold">
                              {d.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Doctor Modal */}
      {editingDoc && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={handleEditSave} className="bg-white rounded-3xl max-w-lg w-full p-6 space-y-3 text-xs shadow-2xl">
            <h3 className="text-base font-black text-slate-900">Edit Doctor · {editingDoc.doctor_id}</h3>
            <div className="grid grid-cols-2 gap-2.5">
              <input placeholder="Full Name" value={editForm.full_name} onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <input placeholder="Specialization" value={editForm.specialization} onChange={(e) => setEditForm({ ...editForm, specialization: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <input placeholder="Qualification" value={editForm.qualification} onChange={(e) => setEditForm({ ...editForm, qualification: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <input placeholder="Reg Number" value={editForm.registration_number} onChange={(e) => setEditForm({ ...editForm, registration_number: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <input type="number" placeholder="Experience Years" value={editForm.experience_years} onChange={(e) => setEditForm({ ...editForm, experience_years: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
              <select value={editForm.hospital_id} onChange={(e) => setEditForm({ ...editForm, hospital_id: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2">
                {hospitals.map((h) => <option key={String(h.id)} value={h.id}>{h.name}</option>)}
              </select>
            </div>
            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setEditingDoc(null)} className="flex-1 py-2 rounded-xl border border-slate-200 font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-violet-700 text-white font-bold">Save Changes</button>
            </div>
          </form>
        </div>
      )}

      {/* Workload Inspector Modal */}
      {inspectDoc && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-lg w-full p-6 space-y-3 text-xs shadow-2xl max-h-[85vh] overflow-y-auto">
            <div className="flex justify-between items-center border-b pb-2">
              <h3 className="text-base font-black">{inspectDoc.full_name} · Schedule &amp; History</h3>
              <button type="button" onClick={() => setInspectDoc(null)} className="font-bold text-slate-500">Close</button>
            </div>
            {!workloadData ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : (
              <>
                <p className="font-bold text-slate-700">Upcoming Schedules ({workloadData.schedules?.length || 0})</p>
                <div className="space-y-1">
                  {(workloadData.schedules || []).map((s: any, i: number) => (
                    <div key={i} className="flex justify-between bg-slate-50 px-3 py-1.5 rounded-lg">
                      <span>{s.date} ({s.hours})</span><span className="font-bold">{s.status}</span>
                    </div>
                  ))}
                </div>
                <p className="font-bold text-slate-700 pt-2">Recent Appointments ({workloadData.recent_appointments?.length || 0})</p>
                <div className="space-y-1">
                  {(workloadData.recent_appointments || []).map((a: any, i: number) => (
                    <div key={i} className="flex justify-between bg-slate-50 px-3 py-1.5 rounded-lg">
                      <span>{a.appointment_code} · {a.department}</span><span className="font-bold">{a.status}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
