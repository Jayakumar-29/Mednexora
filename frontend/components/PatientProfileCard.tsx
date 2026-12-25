"use client";

import React, { useState } from "react";
import {
  User,
  Phone,
  Droplet,
  MapPin,
  Calendar,
  Edit3,
  CheckCircle2,
  Save,
  X,
  Loader2,
  ShieldCheck,
  HeartPulse,
} from "lucide-react";
import { PatientProfile, AuthResponse } from "@/types";
import { api } from "@/services/api";

interface PatientProfileCardProps {
  profile: PatientProfile | null;
  user: AuthResponse | null;
  currentLocation: string;
  onProfileUpdated: (updated: PatientProfile) => void;
}

const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

export default function PatientProfileCard({
  profile,
  user,
  currentLocation,
  onProfileUpdated,
}: PatientProfileCardProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Form fields
  const [fullName, setFullName] = useState(profile?.full_name || user?.full_name || user?.username || "");
  const [age, setAge] = useState<string>(profile?.age ? String(profile.age) : "28");
  const [area, setArea] = useState(profile?.area || currentLocation || "City Medical Zone");
  const [mobileNumber, setMobileNumber] = useState(profile?.mobile_number || user?.mobile_number || "+91 98765 43210");
  const [bloodGroup, setBloodGroup] = useState(profile?.blood_group || "O+");
  const [gender, setGender] = useState(profile?.gender || "Male");

  const openEdit = () => {
    setFullName(profile?.full_name || user?.full_name || user?.username || "");
    setAge(profile?.age ? String(profile.age) : "28");
    setArea(profile?.area || currentLocation || "");
    setMobileNumber(profile?.mobile_number || user?.mobile_number || "");
    setBloodGroup(profile?.blood_group || "O+");
    setGender(profile?.gender || "Male");
    setErrorMsg(null);
    setIsEditing(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErrorMsg(null);
    try {
      const parsedAge = age ? parseInt(age, 10) : undefined;
      const updated = await api.updatePatientProfile({
        full_name: fullName.trim() || undefined,
        age: parsedAge,
        area: area.trim() || undefined,
        blood_group: bloodGroup,
        mobile_number: mobileNumber.trim() || undefined,
        gender,
      });
      onProfileUpdated(updated);
      setIsEditing(false);
    } catch (err: any) {
      console.error("Failed to update patient profile:", err);
      setErrorMsg(err.message || "Failed to update profile details.");
    } finally {
      setSaving(false);
    }
  };

  const displayName = profile?.full_name || user?.full_name || user?.username || "Patient";
  const displayAge = profile?.age ? `${profile.age} Yrs` : "28 Yrs";
  const displayArea = profile?.area || currentLocation || "Central Area";
  const displayMobile = profile?.mobile_number || user?.mobile_number || "+91 98765 43210";
  const displayBlood = profile?.blood_group || "O+";

  return (
    <>
      <section className="bg-white rounded-3xl border border-sky-100 shadow-xl shadow-sky-950/5 p-6 overflow-hidden relative">
        <div className="absolute top-0 right-0 w-64 h-64 bg-gradient-to-br from-teal-50/60 to-sky-50/20 rounded-full blur-3xl pointer-events-none" />

        <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-6 relative z-10">
          {/* Left Avatar & Identity */}
          <div className="flex items-center gap-4">
            <div className="relative">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-sky-600 to-teal-500 text-white flex items-center justify-center font-extrabold text-2xl shadow-lg shadow-teal-500/25">
                {displayName.charAt(0).toUpperCase()}
              </div>
              <div className="absolute -bottom-1 -right-1 w-6 h-6 rounded-lg bg-emerald-500 text-white flex items-center justify-center border-2 border-white shadow-sm" title="Active Patient Verified">
                <ShieldCheck className="w-3.5 h-3.5" />
              </div>
            </div>

            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl sm:text-2xl font-black text-slate-900 tracking-tight">
                  {displayName}
                </h1>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-extrabold bg-teal-100 text-teal-800 border border-teal-200">
                  PATIENT PORTAL
                </span>
              </div>
              <p className="text-xs text-slate-500 font-medium mt-0.5 flex items-center gap-1.5">
                <span>Patient ID: <b>MED-{profile?.id ? String(profile.id).padStart(4, "0") : "0042"}</b></span>
                <span>·</span>
                <span>Account: {user?.username}</span>
              </p>
            </div>
          </div>

          {/* Right: Key Details Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 w-full lg:w-auto">
            {/* Age */}
            <div className="bg-slate-50 border border-slate-200/80 rounded-2xl p-3 min-w-[110px]">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block flex items-center gap-1">
                <Calendar className="w-3 h-3 text-sky-600" /> Age
              </span>
              <p className="text-sm font-extrabold text-slate-800 mt-0.5">
                {displayAge}
              </p>
            </div>

            {/* Blood Group */}
            <div className="bg-rose-50/70 border border-rose-200/80 rounded-2xl p-3 min-w-[110px]">
              <span className="text-[10px] font-bold text-rose-500 uppercase tracking-wider block flex items-center gap-1">
                <Droplet className="w-3 h-3 fill-rose-600 text-rose-600" /> Blood Group
              </span>
              <p className="text-sm font-black text-rose-700 mt-0.5">
                {displayBlood}
              </p>
            </div>

            {/* Area */}
            <div className="bg-slate-50 border border-slate-200/80 rounded-2xl p-3 min-w-[140px] col-span-2 sm:col-span-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block flex items-center gap-1">
                <MapPin className="w-3 h-3 text-teal-600" /> Area
              </span>
              <p className="text-sm font-extrabold text-slate-800 mt-0.5 truncate max-w-[150px]" title={displayArea}>
                {displayArea}
              </p>
            </div>

            {/* Mobile Number */}
            <div className="bg-slate-50 border border-slate-200/80 rounded-2xl p-3 min-w-[140px] col-span-2 sm:col-span-1">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block flex items-center gap-1">
                <Phone className="w-3 h-3 text-indigo-600" /> Mobile
              </span>
              <p className="text-sm font-extrabold text-slate-800 mt-0.5 truncate max-w-[150px]">
                {displayMobile}
              </p>
            </div>
          </div>

          {/* Edit Button */}
          <button
            type="button"
            onClick={openEdit}
            className="shrink-0 inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 hover:border-teal-400 text-slate-700 font-bold text-xs transition-all shadow-xs"
          >
            <Edit3 className="w-3.5 h-3.5 text-teal-600" />
            <span>Edit Profile</span>
          </button>
        </div>
      </section>

      {/* Edit Profile Modal */}
      {isEditing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-xs p-4">
          <div className="relative w-full max-w-md rounded-3xl bg-white shadow-2xl border border-slate-200 overflow-hidden animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between bg-slate-900 px-6 py-4 text-white">
              <div className="flex items-center gap-2">
                <User className="w-5 h-5 text-teal-300" />
                <h3 className="font-extrabold text-sm uppercase tracking-wider">
                  Update Patient Details
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSave} className="p-6 space-y-4">
              {errorMsg && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold">
                  {errorMsg}
                </div>
              )}

              {/* Full Name */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Patient Full Name
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter full name"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
                  required
                />
              </div>

              {/* Age & Blood Group */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">
                    Age (Years)
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="125"
                    value={age}
                    onChange={(e) => setAge(e.target.value)}
                    placeholder="e.g. 28"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
                  />
                </div>

                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">
                    Blood Group
                  </label>
                  <select
                    value={bloodGroup}
                    onChange={(e) => setBloodGroup(e.target.value)}
                    className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100 bg-white"
                  >
                    {BLOOD_GROUPS.map((bg) => (
                      <option key={bg} value={bg}>
                        {bg}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Area & Location */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Area / Neighborhood
                </label>
                <input
                  type="text"
                  value={area}
                  onChange={(e) => setArea(e.target.value)}
                  placeholder="e.g. Muthukur Road, Nellore or Peelamedu, Coimbatore"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
                />
              </div>

              {/* Mobile Number */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Mobile Number
                </label>
                <input
                  type="tel"
                  value={mobileNumber}
                  onChange={(e) => setMobileNumber(e.target.value)}
                  placeholder="e.g. +91 98765 43210"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100"
                />
              </div>

              {/* Gender */}
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">
                  Gender
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-xs text-slate-900 focus:outline-hidden focus:border-teal-500 focus:ring-2 focus:ring-teal-100 bg-white"
                >
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                  <option value="Other">Other</option>
                </select>
              </div>

              <div className="pt-3 flex items-center justify-end gap-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className="px-4 py-2.5 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-5 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-bold transition flex items-center gap-1.5 shadow-md shadow-teal-500/20 disabled:opacity-50"
                >
                  {saving ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Save className="w-3.5 h-3.5" />
                  )}
                  <span>Save Details</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
