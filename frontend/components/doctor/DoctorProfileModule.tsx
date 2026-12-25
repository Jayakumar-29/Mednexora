"use client";

import React, { useEffect, useState } from "react";
import { Building2, Loader2, Save, Star, Stethoscope, UserCheck } from "lucide-react";
import { api } from "@/services/api";

export default function DoctorProfileModule({ onProfileUpdated }: { onProfileUpdated?: () => void }) {
  const [profile, setProfile] = useState<any>(null);
  const [form, setForm] = useState<any>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    api.getDoctorFullProfile()
      .then((res) => {
        setProfile(res);
        setForm({
          full_name: res.full_name || "",
          qualification: res.qualification || "",
          experience_years: res.experience_years ?? 0,
          registration_number: res.registration_number || "",
          department: res.department || "",
          consultation_fee: res.consultation_fee ?? 600,
          mobile_number: res.mobile_number || "",
          email: res.email || "",
          available_hours_summary: res.available_hours_summary || "",
          languages: res.languages || "",
          bio: res.bio || "",
          photo_url: res.photo_url || "",
        });
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const updated = await api.updateDoctorFullProfile({
        ...form,
        experience_years: Number(form.experience_years || 0),
        consultation_fee: Number(form.consultation_fee || 0),
      });
      setProfile(updated);
      setNotice("Doctor profile updated successfully.");
      if (onProfileUpdated) onProfileUpdated();
    } catch (err: any) {
      setNotice(err.message || "Profile update failed.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-teal-600" /></div>;
  }

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      {notice && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-bold text-emerald-900">{notice}</div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-5">
        <div className="flex items-center gap-4">
          {form.photo_url ? (
            <img src={form.photo_url} alt={profile?.full_name} className="w-16 h-16 rounded-2xl object-cover border border-slate-200" />
          ) : (
            <div className="w-16 h-16 rounded-2xl bg-slate-900 text-teal-300 flex items-center justify-center">
              <Stethoscope className="w-8 h-8" />
            </div>
          )}
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-xl font-black text-slate-900">{profile?.full_name}</h2>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-black bg-teal-50 text-teal-800 border border-teal-200">
                {profile?.doctor_id}
              </span>
            </div>
            <p className="text-xs text-slate-600 mt-0.5 inline-flex items-center gap-1.5">
              <Building2 className="w-3.5 h-3.5 text-sky-600" />
              {profile?.hospital_name || "MedNexora Hospital"} · {profile?.specialization}
            </p>
          </div>
        </div>

        <div className="text-right">
          <span className="inline-flex items-center gap-1 px-3 py-1 rounded-xl bg-amber-50 border border-amber-200 text-xs font-black text-amber-900">
            <Star className={`w-4 h-4 ${(profile?.review_count ?? 0) > 0 ? "fill-amber-400 text-amber-500" : "text-slate-400"}`} />
            {Number(profile?.rating ?? 0).toFixed(1)} ({profile?.review_count ?? 0} reviews)
          </span>
        </div>
      </div>

      <form onSubmit={handleSave} className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
        {[
          ["full_name", "Full Name"],
          ["qualification", "Qualification (e.g. MBBS, MD, DM)"],
          ["experience_years", "Experience (Years)", "number"],
          ["registration_number", "Medical Registration Number"],
          ["department", "Department"],
          ["consultation_fee", "Consultation Fee (₹)", "number"],
          ["mobile_number", "Contact Mobile"],
          ["email", "Professional Email", "email"],
          ["available_hours_summary", "Consultation Hours"],
          ["languages", "Languages Spoken"],
          ["photo_url", "Profile Photograph URL"],
        ].map(([key, label, type]) => (
          <label key={key} className="font-bold text-slate-700">
            {label}
            <input
              type={type || "text"}
              value={form[key] ?? ""}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-medium"
            />
          </label>
        ))}

        <label className="font-bold text-slate-700 sm:col-span-2">
          Professional Biography
          <textarea
            rows={3}
            value={form.bio ?? ""}
            onChange={(e) => setForm({ ...form, bio: e.target.value })}
            className="mt-1 w-full rounded-xl border border-slate-300 p-3 font-medium"
          />
        </label>

        <div className="sm:col-span-2 flex justify-end pt-2">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-xs font-black disabled:opacity-50"
          >
            <Save className="w-4 h-4" /> {saving ? "Saving..." : "Save Doctor Profile"}
          </button>
        </div>
      </form>
    </div>
  );
}
