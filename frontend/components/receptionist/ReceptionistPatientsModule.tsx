"use client";

import React, { useCallback, useEffect, useState } from "react";
import { History, Loader2, RefreshCw, Search, UserPlus, Users } from "lucide-react";
import { api } from "@/services/api";

export default function ReceptionistPatientsModule({
  onNotify,
  onSelectForBooking,
}: {
  onNotify: (msg: string) => void;
  onSelectForBooking?: (patient: any) => void;
}) {
  const [patients, setPatients] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [historyData, setHistoryData] = useState<any>(null);
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState({
    full_name: "",
    mobile_number: "",
    age: "",
    date_of_birth: "",
    gender: "Male",
    email: "",
    address: "",
    blood_group: "",
    emergency_contact: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.searchReceptionistPatients(q || undefined);
      setPatients(res.patients || []);
    } catch (err: any) {
      onNotify(err.message || "Unable to load patients.");
    } finally {
      setLoading(false);
    }
  }, [q]);

  useEffect(() => {
    load();
  }, []);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.registerReceptionistPatient({
        full_name: form.full_name,
        mobile_number: form.mobile_number,
        age: form.age ? Number(form.age) : undefined,
        date_of_birth: form.date_of_birth || undefined,
        gender: form.gender || undefined,
        email: form.email || undefined,
        address: form.address || undefined,
        blood_group: form.blood_group || undefined,
        emergency_contact: form.emergency_contact || undefined,
      });
      onNotify(res.message);
      setForm({ full_name: "", mobile_number: "", age: "", date_of_birth: "", gender: "Male", email: "", address: "", blood_group: "", emergency_contact: "" });
      await load();
      if (onSelectForBooking && res.patient) {
        onSelectForBooking(res.patient);
      }
    } catch (err: any) {
      onNotify(err.message || "Registration failed.");
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await api.updateReceptionistPatient(editing.id, {
        full_name: editing.full_name,
        mobile_number: editing.mobile_number,
        age: editing.age ? Number(editing.age) : undefined,
        gender: editing.gender,
        address: editing.address,
        blood_group: editing.blood_group,
        emergency_contact: editing.emergency_contact,
      });
      onNotify(`Updated details for ${editing.patient_code}.`);
      setEditing(null);
      await load();
    } catch (err: any) {
      onNotify(err.message || "Failed to update patient details.");
    }
  };

  const viewHistory = async (p: any) => {
    const res = await api.getReceptionistPatientHistory(p.id);
    setHistoryData(res);
  };

  return (
    <div className="space-y-5 text-xs">
      {/* Register / Link Existing Patient Form */}
      <form onSubmit={handleRegister} className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <UserPlus className="w-5 h-5 text-cyan-700" />
            <div>
              <h2 className="text-base font-black text-slate-900">Patient Registration &amp; Duplicate Check</h2>
              <p className="text-slate-500">Automatically matches existing mobile numbers to prevent duplicate Patient IDs</p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
          <input required placeholder="Full Name *" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <input required placeholder="Mobile Number *" value={form.mobile_number} onChange={(e) => setForm({ ...form, mobile_number: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <input type="number" placeholder="Age" value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <input type="date" title="Date of Birth" value={form.date_of_birth} onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <select value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2">
            <option>Male</option><option>Female</option><option>Other</option>
          </select>
          <input placeholder="Email (optional)" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <input placeholder="Address" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 sm:col-span-2" />
          <input placeholder="Emergency Contact" value={form.emergency_contact} onChange={(e) => setForm({ ...form, emergency_contact: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2" />
          <button type="submit" className="rounded-xl bg-cyan-700 hover:bg-cyan-800 text-white font-black py-2">
            Register / Link Patient
          </button>
        </div>
      </form>

      {/* Search Directory */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-cyan-700" />
            <h3 className="text-base font-black text-slate-900">Patient Search &amp; Visit History ({patients.length})</h3>
          </div>
          <div className="flex gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} placeholder="Mobile, Name, or PAT-ID..." className="pl-8 pr-3 py-1.5 rounded-xl border border-slate-200" />
            </div>
            <button type="button" onClick={load} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold">Search</button>
          </div>
        </div>

        <div className="overflow-x-auto border border-slate-100 rounded-2xl">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Patient ID</th><th className="px-4 py-2.5">Name / Mobile</th><th className="px-4 py-2.5">Demographics</th><th className="px-4 py-2.5">Visits / Check-ins</th><th className="px-4 py-2.5">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr><td colSpan={5} className="py-8 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto" /></td></tr>
              ) : patients.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-2.5 font-mono font-bold text-cyan-800">{p.patient_code}</td>
                  <td className="px-4 py-2.5"><b>{p.full_name}</b><p className="text-[11px] text-slate-500">{p.mobile_number}</p></td>
                  <td className="px-4 py-2.5">{p.age || "-"} yrs · {p.gender || "-"} · {p.address || "-"}</td>
                  <td className="px-4 py-2.5 font-bold">{p.hospital_visits_count} visits ({p.checkins_count} check-ins)</td>
                  <td className="px-4 py-2.5 flex flex-wrap gap-1.5">
                    <button type="button" onClick={() => setEditing({ ...p })} className="px-2.5 py-1 rounded-lg border border-slate-200 font-bold">Edit</button>
                    <button type="button" onClick={() => viewHistory(p)} className="px-2.5 py-1 rounded-lg bg-slate-100 font-bold inline-flex items-center gap-1"><History className="w-3 h-3" /> History</button>
                    {onSelectForBooking && (
                      <button type="button" onClick={() => onSelectForBooking(p)} className="px-2.5 py-1 rounded-lg bg-cyan-700 text-white font-bold">Book</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Modal */}
      {editing && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <form onSubmit={handleSaveEdit} className="bg-white rounded-3xl max-w-md w-full p-6 space-y-3 shadow-2xl">
            <h3 className="text-base font-black">Update Patient · {editing.patient_code}</h3>
            <input required value={editing.full_name || ""} onChange={(e) => setEditing({ ...editing, full_name: e.target.value })} placeholder="Full Name" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input required value={editing.mobile_number || ""} onChange={(e) => setEditing({ ...editing, mobile_number: e.target.value })} placeholder="Mobile" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <div className="grid grid-cols-2 gap-2">
              <input type="number" value={editing.age || ""} onChange={(e) => setEditing({ ...editing, age: e.target.value })} placeholder="Age" className="rounded-xl border border-slate-300 px-3 py-2" />
              <input value={editing.blood_group || ""} onChange={(e) => setEditing({ ...editing, blood_group: e.target.value })} placeholder="Blood Group" className="rounded-xl border border-slate-300 px-3 py-2" />
            </div>
            <input value={editing.address || ""} onChange={(e) => setEditing({ ...editing, address: e.target.value })} placeholder="Address" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input value={editing.emergency_contact || ""} onChange={(e) => setEditing({ ...editing, emergency_contact: e.target.value })} placeholder="Emergency Contact" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <div className="flex gap-2">
              <button type="button" onClick={() => setEditing(null)} className="flex-1 py-2 rounded-xl border font-bold">Cancel</button>
              <button type="submit" className="flex-1 py-2 rounded-xl bg-cyan-700 text-white font-black">Save Changes</button>
            </div>
          </form>
        </div>
      )}

      {/* History Modal */}
      {historyData && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-xl w-full p-6 space-y-3 shadow-2xl max-h-[85vh] overflow-y-auto">
            <div className="flex justify-between items-center border-b pb-2">
              <h3 className="text-base font-black">{historyData.full_name} ({historyData.patient_code})</h3>
              <button type="button" onClick={() => setHistoryData(null)} className="font-bold text-slate-500">Close</button>
            </div>
            <p className="font-bold text-slate-700">Appointment History ({historyData.appointments?.length || 0})</p>
            <div className="space-y-2">
              {(historyData.appointments || []).map((a: any) => (
                <div key={a.id} className="rounded-xl bg-slate-50 border p-2.5 flex justify-between">
                  <div><b>{a.appointment_code}</b> · {a.booking_source} · Dr. {a.doctor_name}<p className="text-slate-500">{a.scheduled_label}</p></div>
                  <span className="font-black">{a.status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
