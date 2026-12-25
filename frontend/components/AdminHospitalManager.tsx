"use client";

import React, { useMemo, useState } from "react";
import {
  Building2,
  CheckCircle2,
  Edit3,
  Globe,
  MapPin,
  Phone,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  X,
  Compass,
  Lock,
} from "lucide-react";
import { api } from "@/services/api";
import { AdminHospitalRecord } from "@/types";
import { applyHospitalImageFallback, getHospitalPhotoUrl } from "@/lib/hospitalVisuals";

interface AdminHospitalManagerProps {
  hospitals: AdminHospitalRecord[];
  permissions: string[];
  allowedCities: string[];
  onRefresh: () => Promise<void>;
  onNotify: (msg: string) => void;
}

const KNOWN_CITY_STATES: Record<string, string> = {
  Coimbatore: "Tamil Nadu",
  Chennai: "Tamil Nadu",
  Madurai: "Tamil Nadu",
  Nellore: "Andhra Pradesh",
  Tirupati: "Andhra Pradesh",
  Bengaluru: "Karnataka",
  Kochi: "Kerala",
};

const HOSPITAL_TYPES = [
  "Multispecialty",
  "Super-specialty",
  "Teaching / multispecialty",
  "Government teaching hospital",
  "Government hospital",
  "Eye specialty",
  "Cardiac specialty",
  "Cancer specialty",
  "Orthopaedics / trauma",
  "Diabetes specialty",
  "Kidney specialty",
  "Neuroscience / mental health",
  "Women's and children's specialty",
  "Community hospital",
  "Nursing home",
  "Medical centre",
  "Ayurveda",
];

const OWNERSHIP_CATEGORIES = [
  "Private",
  "Trust",
  "Government",
  "Private / teaching",
  "Mission / trust",
  "Cooperative",
  "Trust / charitable",
  "Government / autonomous",
  "Other",
];

const EMPTY_FORM = {
  hospital_code: "",
  name: "",
  city: "Coimbatore",
  state: "Tamil Nadu",
  district: "Coimbatore",
  area: "",
  postal_code: "",
  address: "",
  hospital_type: "Multispecialty",
  ownership_category: "Private",
  specializations_text: "",
  phone: "",
  emergency_phone: "",
  website: "",
  working_hours: "24 Hours Open",
  latitude: "",
  longitude: "",
  total_beds: "150",
  emergency_available: true,
  is_24x7: true,
  approved_for_listing: true,
  verification_status: "PRELIMINARY",
  verification_note: "",
};

export default function AdminHospitalManager({
  hospitals,
  permissions,
  allowedCities,
  onRefresh,
  onNotify,
}: AdminHospitalManagerProps) {
  const canManage = permissions.includes("manage_hospitals");
  const canVerify = permissions.includes("verify_hospitals");

  const [cityFilter, setCityFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const [showAddForm, setShowAddForm] = useState<boolean>(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [geocoding, setGeocoding] = useState(false);

  const [editingHospital, setEditingHospital] = useState<AdminHospitalRecord | null>(null);
  const [editForm, setEditForm] = useState<any>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);

  const cityCounts = useMemo(() => {
    const counts: Record<string, { count: number; state: string }> = {};
    hospitals.forEach((h) => {
      const c = h.city || "Other";
      if (!counts[c]) {
        counts[c] = { count: 0, state: h.state || "" };
      }
      counts[c].count += 1;
    });
    return Object.entries(counts).sort((a, b) => a[0].localeCompare(b[0]));
  }, [hospitals]);

  const filteredHospitals = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return hospitals.filter((h) => {
      if (cityFilter !== "ALL" && (h.city || "").toLowerCase() !== cityFilter.toLowerCase()) {
        return false;
      }
      if (statusFilter !== "ALL" && (h.verification_status || "").toUpperCase() !== statusFilter) {
        return false;
      }
      if (q) {
        return (
          (h.name || "").toLowerCase().includes(q) ||
          (h.hospital_code || "").toLowerCase().includes(q) ||
          (h.city || "").toLowerCase().includes(q) ||
          (h.address || "").toLowerCase().includes(q) ||
          (h.hospital_type || "").toLowerCase().includes(q) ||
          (h.ownership_category || "").toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [hospitals, cityFilter, statusFilter, searchQuery]);

  const handleCitySelection = (nextCity: string, isEdit = false) => {
    const mappedState = KNOWN_CITY_STATES[nextCity];
    if (isEdit) {
      setEditForm((prev: any) => ({
        ...prev,
        city: nextCity,
        district: nextCity,
        ...(mappedState ? { state: mappedState } : {}),
      }));
    } else {
      setForm((prev) => ({
        ...prev,
        city: nextCity,
        district: nextCity,
        ...(mappedState ? { state: mappedState } : {}),
      }));
    }
  };

  const handleAutoGeocode = async (isEdit = false) => {
    const target = isEdit ? editForm : form;
    const query = [target.address !== "To be verified" ? target.address : "", target.city, target.state]
      .filter(Boolean)
      .join(", ");
    if (!query.trim()) return;
    setGeocoding(true);
    try {
      const res = await api.geocodeLocation(query);
      if (isEdit) {
        setEditForm((prev: any) => ({
          ...prev,
          latitude: String(res.latitude),
          longitude: String(res.longitude),
        }));
      } else {
        setForm((prev) => ({
          ...prev,
          latitude: String(res.latitude),
          longitude: String(res.longitude),
        }));
      }
      onNotify(`Resolved coordinates for ${target.city}: ${res.latitude.toFixed(4)}, ${res.longitude.toFixed(4)}`);
    } catch (err: any) {
      onNotify(err.message || "Could not auto-geocode location; backend will match city center automatically.");
    } finally {
      setGeocoding(false);
    }
  };

  const handleCreateHospital = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canManage) return;
    setSubmitting(true);
    try {
      const payload: any = {
        hospital_code: form.hospital_code.trim() || undefined,
        name: form.name.trim(),
        city: form.city.trim(),
        state: form.state.trim(),
        district: form.district.trim() || form.city.trim(),
        area: form.area.trim() || form.city.trim(),
        postal_code: form.postal_code.trim() || undefined,
        address: form.address.trim() || "To be verified",
        hospital_type: form.hospital_type,
        ownership_category: form.ownership_category,
        specializations_text: form.specializations_text.trim() || "To be verified",
        phone: form.phone.trim() || "To be verified",
        emergency_phone: form.emergency_phone.trim() || undefined,
        website: form.website.trim() || "To be verified",
        working_hours: form.working_hours.trim() || "To be verified",
        total_beds: Number(form.total_beds) || 100,
        emergency_available: form.emergency_available,
        is_24x7: form.is_24x7,
        approved_for_listing: form.approved_for_listing,
        verification_status: canVerify ? form.verification_status : "PENDING",
        verification_note: form.verification_note.trim() || undefined,
      };
      if (form.latitude.trim() && form.longitude.trim()) {
        payload.latitude = Number(form.latitude);
        payload.longitude = Number(form.longitude);
      }
      const res = await api.createAdminHospital(payload);
      onNotify(res.message || `Hospital "${form.name}" saved successfully.`);
      setForm(EMPTY_FORM);
      setShowAddForm(false);
      await onRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to create hospital.");
    } finally {
      setSubmitting(false);
    }
  };

  const openEditModal = (h: AdminHospitalRecord) => {
    setEditingHospital(h);
    setEditForm({
      hospital_code: h.hospital_code || "",
      name: h.name || "",
      city: h.city || "",
      state: h.state || "",
      district: h.district || h.city || "",
      area: h.area || "",
      postal_code: h.postal_code || "",
      address: h.address || "To be verified",
      hospital_type: h.hospital_type || "Multispecialty",
      ownership_category: h.ownership_category || "Private",
      specializations_text: h.specializations_text || "To be verified",
      phone: h.phone || "To be verified",
      emergency_phone: h.emergency_phone || "",
      website: h.website || "To be verified",
      working_hours: h.working_hours || "To be verified",
      latitude: String(h.latitude ?? ""),
      longitude: String(h.longitude ?? ""),
      total_beds: String(h.total_beds ?? 100),
      emergency_available: Boolean(h.emergency_available),
      is_24x7: Boolean(h.is_24x7),
      approved_for_listing: Boolean(h.approved_for_listing),
      verification_status: h.verification_status || "PRELIMINARY",
      verification_note: h.verification_note || "",
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingHospital || !editForm) return;
    setSubmitting(true);
    try {
      const payload: any = {
        hospital_code: editForm.hospital_code.trim(),
        name: editForm.name.trim(),
        city: editForm.city.trim(),
        state: editForm.state.trim(),
        district: editForm.district.trim(),
        area: editForm.area.trim(),
        postal_code: editForm.postal_code.trim() || null,
        address: editForm.address.trim() || "To be verified",
        hospital_type: editForm.hospital_type,
        ownership_category: editForm.ownership_category,
        specializations_text: editForm.specializations_text.trim() || "To be verified",
        phone: editForm.phone.trim() || "To be verified",
        emergency_phone: editForm.emergency_phone.trim() || null,
        website: editForm.website.trim() || "To be verified",
        working_hours: editForm.working_hours.trim() || "To be verified",
        total_beds: Number(editForm.total_beds) || 100,
        emergency_available: editForm.emergency_available,
        is_24x7: editForm.is_24x7,
        approved_for_listing: editForm.approved_for_listing,
        verification_note: editForm.verification_note.trim(),
      };
      if (canVerify) {
        payload.verification_status = editForm.verification_status;
      }
      if (editForm.latitude && editForm.longitude) {
        payload.latitude = Number(editForm.latitude);
        payload.longitude = Number(editForm.longitude);
      }
      const res = await api.updateAdminHospital(editingHospital.id, payload);
      onNotify(res.message || `Updated ${editForm.name}.`);
      setEditingHospital(null);
      setEditForm(null);
      await onRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to update hospital details.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleQuickVerify = async (h: AdminHospitalRecord, nextStatus: string) => {
    if (!canVerify) return;
    setUpdatingId(h.id);
    try {
      const res = await api.verifyAdminHospital(h.id, nextStatus);
      onNotify(res.message || `${h.name} set to ${nextStatus}.`);
      await onRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to update verification status.");
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      {/* Header */}
      <div className="p-6 border-b border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-4 bg-gradient-to-r from-slate-900 via-sky-950 to-slate-900 text-white">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <Building2 className="w-5 h-5 text-cyan-400" />
            <h2 className="text-lg font-extrabold tracking-tight">
              Location-Based Hospital Directory & Manual Entry
            </h2>
            <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/20 text-cyan-200 border border-cyan-400/30">
              {hospitals.length} Hospitals Registered
            </span>
            {!allowedCities.includes("ALL") && (
              <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-200 border border-amber-400/30">
                City Scope: {allowedCities.join(", ")}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-300 mt-1">
            Insert and verify hospitals anchored by City & State. Update addresses, phone numbers, specializations, websites, and emergency status manually.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {canManage ? (
            <button
              type="button"
              onClick={() => setShowAddForm(!showAddForm)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-slate-950 text-xs font-black tracking-wide transition-all shadow-lg"
            >
              {showAddForm ? <X className="w-4 h-4" /> : <Plus className="w-4 h-4" />}
              <span>{showAddForm ? "Close Entry Form" : "Add Hospital Manually"}</span>
            </button>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/10 text-slate-300 text-xs font-semibold">
              <Lock className="w-3.5 h-3.5" /> Read-Only Directory Access
            </span>
          )}
        </div>
      </div>

      {/* City Summary Chips */}
      <div className="px-6 py-4 bg-slate-50/80 border-b border-slate-200 flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mr-1 flex items-center gap-1">
          <MapPin className="w-3.5 h-3.5 text-sky-600" /> Location Filter:
        </span>
        <button
          type="button"
          onClick={() => setCityFilter("ALL")}
          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all border ${
            cityFilter === "ALL"
              ? "bg-slate-900 text-white border-slate-900"
              : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
          }`}
        >
          All Cities ({hospitals.length})
        </button>
        {cityCounts.map(([cityName, info]) => (
          <button
            key={cityName}
            type="button"
            onClick={() => setCityFilter(cityName)}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all border ${
              cityFilter.toLowerCase() === cityName.toLowerCase()
                ? "bg-sky-700 text-white border-sky-700 shadow-xs"
                : "bg-white text-slate-700 border-slate-200 hover:bg-sky-50"
            }`}
          >
            {cityName} <span className="opacity-75">({info.count})</span>
          </button>
        ))}
      </div>

      {/* Manual Hospital Entry Form */}
      {showAddForm && canManage && (
        <form onSubmit={handleCreateHospital} className="p-6 bg-sky-50/40 border-b border-sky-200 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
              <Plus className="w-4 h-4 text-sky-700" /> Manually Enter New Hospital Details
            </h3>
            <button
              type="button"
              disabled={geocoding}
              onClick={() => handleAutoGeocode(false)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-sky-300 text-sky-800 hover:bg-sky-50 text-xs font-bold"
            >
              <Compass className="w-3.5 h-3.5" />
              {geocoding ? "Resolving..." : "Auto-Resolve Coordinates"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <label className="text-xs font-semibold text-slate-700">
              Hospital ID (optional)
              <input
                placeholder="e.g. H0144 (auto if blank)"
                value={form.hospital_code}
                onChange={(e) => setForm({ ...form, hospital_code: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
              Hospital Name *
              <input
                required
                placeholder="Full registered hospital name"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              City *
              <input
                required
                list="mednexora-city-options"
                value={form.city}
                onChange={(e) => handleCitySelection(e.target.value, false)}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
              <datalist id="mednexora-city-options">
                {Object.keys(KNOWN_CITY_STATES).map((c) => (
                  <option key={c} value={c} />
                ))}
              </datalist>
            </label>

            <label className="text-xs font-semibold text-slate-700">
              State *
              <input
                required
                value={form.state}
                onChange={(e) => setForm({ ...form, state: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Hospital Type
              <select
                value={form.hospital_type}
                onChange={(e) => setForm({ ...form, hospital_type: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              >
                {HOSPITAL_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Ownership Category
              <select
                value={form.ownership_category}
                onChange={(e) => setForm({ ...form, ownership_category: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              >
                {OWNERSHIP_CATEGORIES.map((o) => (
                  <option key={o} value={o}>{o}</option>
                ))}
              </select>
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Phone
              <input
                placeholder="+91 ... or To be verified"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
              Street Address
              <input
                placeholder="Building, Road, Area (or leave blank for 'To be verified')"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Website
              <input
                placeholder="https://... or To be verified"
                value={form.website}
                onChange={(e) => setForm({ ...form, website: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Total Beds
              <input
                type="number"
                min={1}
                value={form.total_beds}
                onChange={(e) => setForm({ ...form, total_beds: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
              Specializations (comma-separated)
              <input
                placeholder="e.g. Cardiology, Orthopedics, General Medicine"
                value={form.specializations_text}
                onChange={(e) => setForm({ ...form, specializations_text: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Latitude (auto if blank)
              <input
                placeholder="Optional"
                value={form.latitude}
                onChange={(e) => setForm({ ...form, latitude: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Longitude (auto if blank)
              <input
                placeholder="Optional"
                value={form.longitude}
                onChange={(e) => setForm({ ...form, longitude: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Verification Status
              <select
                value={form.verification_status}
                onChange={(e) => setForm({ ...form, verification_status: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              >
                <option value="PRELIMINARY">PRELIMINARY</option>
                <option value="PENDING">PENDING</option>
                {canVerify && <option value="VERIFIED">VERIFIED</option>}
              </select>
            </label>

            <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
              Verification Note
              <input
                placeholder="Preliminary name list – verify before production use"
                value={form.verification_note}
                onChange={(e) => setForm({ ...form, verification_note: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>

            <div className="flex flex-wrap items-center gap-4 pt-4">
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={form.emergency_available}
                  onChange={(e) => setForm({ ...form, emergency_available: e.target.checked })}
                  className="rounded border-slate-300 text-sky-700"
                />
                24/7 Emergency
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={form.approved_for_listing}
                  onChange={(e) => setForm({ ...form, approved_for_listing: e.target.checked })}
                  className="rounded border-slate-300 text-sky-700"
                />
                Show in Location Discovery
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setShowAddForm(false)}
              className="px-4 py-2 rounded-xl border border-slate-300 bg-white text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 rounded-xl bg-sky-700 hover:bg-sky-800 text-white text-xs font-extrabold shadow-sm disabled:opacity-60"
            >
              {submitting ? "Saving Hospital..." : "Save Hospital to Directory"}
            </button>
          </div>
        </form>
      )}

      {/* Search & Verification Filter Bar */}
      <div className="px-6 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            placeholder="Search by Hospital ID (H0001), name, city, type, ownership..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-hidden focus:ring-2 focus:ring-sky-500/30"
          />
        </div>
        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
          >
            <option value="ALL">All Statuses</option>
            <option value="VERIFIED">VERIFIED</option>
            <option value="PRELIMINARY">PRELIMINARY</option>
            <option value="PENDING">PENDING</option>
            <option value="SUSPENDED">SUSPENDED</option>
          </select>
          <span className="text-xs font-bold text-slate-500">
            Showing {filteredHospitals.length} of {hospitals.length}
          </span>
        </div>
      </div>

      {/* Hospitals Table */}
      <div className="max-h-[480px] overflow-auto">
        <table className="w-full min-w-[920px] text-left text-xs">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500 sticky top-0 z-10 border-b border-slate-200">
            <tr>
              <th className="px-4 py-3">ID & Hospital Name</th>
              <th className="px-4 py-3">Location (City / State)</th>
              <th className="px-4 py-3">Type & Ownership</th>
              <th className="px-4 py-3">Contact & Details</th>
              <th className="px-4 py-3">Verification</th>
              <th className="px-4 py-3 text-right">Admin Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filteredHospitals.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  No hospitals match the selected filters.
                </td>
              </tr>
            ) : (
              filteredHospitals.map((h) => {
                const isVerified = h.verification_status === "VERIFIED" && h.verified_by_mednexora;
                const isSuspended = h.verification_status === "SUSPENDED" || !h.active;
                return (
                  <tr key={h.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex items-start gap-2.5">
                        <img
                          src={getHospitalPhotoUrl(h)}
                          alt={h.name}
                          onError={(e) => applyHospitalImageFallback(e, h)}
                          className="w-12 h-10 rounded-lg object-cover border border-slate-200 bg-slate-100 shrink-0"
                        />
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-[10px] font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                              {h.hospital_code}
                            </span>
                            <span className="font-bold text-slate-900">{h.name}</span>
                          </div>
                          <p className="text-[11px] text-slate-500 mt-0.5 truncate max-w-xs">
                            {h.address === "To be verified" ? "Address: To be verified" : h.address}
                          </p>
                          {(h.image_file_name || h.google_maps_photos_url) && (
                            <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px]">
                              {h.image_file_name && (
                                <span className="font-mono text-slate-500">{h.image_file_name}</span>
                              )}
                              {h.google_maps_photos_url && (
                                <a
                                  href={h.google_maps_photos_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="font-semibold text-sky-700 hover:underline"
                                >
                                  Maps Photos
                                </a>
                              )}
                              {h.photo_search_url && (
                                <a
                                  href={h.photo_search_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="font-semibold text-teal-700 hover:underline"
                                >
                                  Search
                                </a>
                              )}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{h.city}</p>
                      <p className="text-[11px] text-slate-500">{h.state}</p>
                      <p className="text-[10px] text-slate-400 font-mono">
                        {h.latitude?.toFixed(3)}, {h.longitude?.toFixed(3)}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{h.hospital_type}</p>
                      <span className="inline-block mt-0.5 text-[10px] px-2 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200/70">
                        {h.ownership_category || "Standard"}
                      </span>
                    </td>
                    <td className="px-4 py-3 space-y-0.5">
                      <p className="text-slate-700 flex items-center gap-1">
                        <Phone className="w-3 h-3 text-slate-400" /> {h.phone}
                      </p>
                      <p className="text-[11px] text-slate-500 flex items-center gap-1">
                        <Globe className="w-3 h-3 text-slate-400" /> {h.website || "To be verified"}
                      </p>
                      <p className="text-[10px] text-slate-500">
                        Emergency: {h.emergency_available ? "24/7 Active" : "To be verified"}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold border ${
                          isVerified
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : isSuspended
                            ? "bg-rose-50 text-rose-700 border-rose-200"
                            : "bg-amber-50 text-amber-800 border-amber-200"
                        }`}
                      >
                        {isVerified ? (
                          <ShieldCheck className="w-3 h-3" />
                        ) : (
                          <ShieldAlert className="w-3 h-3" />
                        )}
                        {h.verification_status}
                      </span>
                      {h.approved_for_listing ? (
                        <p className="text-[10px] text-emerald-700 font-semibold mt-1">Listed by Location</p>
                      ) : (
                        <p className="text-[10px] text-rose-600 font-semibold mt-1">Hidden from Listing</p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {canManage && (
                          <button
                            type="button"
                            onClick={() => openEditModal(h)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 font-bold"
                          >
                            <Edit3 className="w-3 h-3" /> Edit
                          </button>
                        )}
                        {canVerify && !isVerified && (
                          <button
                            type="button"
                            disabled={updatingId === h.id}
                            onClick={() => handleQuickVerify(h, "VERIFIED")}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold disabled:opacity-50"
                          >
                            <CheckCircle2 className="w-3 h-3" /> Verify
                          </button>
                        )}
                        {canVerify && !isSuspended && (
                          <button
                            type="button"
                            disabled={updatingId === h.id}
                            onClick={() => handleQuickVerify(h, "SUSPENDED")}
                            className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold disabled:opacity-50"
                          >
                            Suspend
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Edit Hospital Modal */}
      {editingHospital && editForm && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-3xl w-full max-h-[90vh] overflow-y-auto">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between sticky top-0 bg-white z-10">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-sky-700">
                  MANUAL HOSPITAL VERIFICATION & EDIT
                </span>
                <h3 className="text-base font-extrabold text-slate-900">
                  {editingHospital.hospital_code} · {editingHospital.name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => {
                  setEditingHospital(null);
                  setEditForm(null);
                }}
                className="p-2 rounded-xl hover:bg-slate-100 text-slate-500"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveEdit} className="p-6 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
                  Hospital Name
                  <input
                    required
                    value={editForm.name}
                    onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  City
                  <input
                    required
                    value={editForm.city}
                    onChange={(e) => handleCitySelection(e.target.value, true)}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  State
                  <input
                    required
                    value={editForm.state}
                    onChange={(e) => setEditForm({ ...editForm, state: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
                  Verified Street Address
                  <input
                    value={editForm.address}
                    onChange={(e) => setEditForm({ ...editForm, address: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Phone Number
                  <input
                    value={editForm.phone}
                    onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Official Website
                  <input
                    value={editForm.website}
                    onChange={(e) => setEditForm({ ...editForm, website: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Hospital Type
                  <input
                    value={editForm.hospital_type}
                    onChange={(e) => setEditForm({ ...editForm, hospital_type: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Ownership Category
                  <select
                    value={editForm.ownership_category}
                    onChange={(e) => setEditForm({ ...editForm, ownership_category: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  >
                    {OWNERSHIP_CATEGORIES.map((o) => (
                      <option key={o} value={o}>{o}</option>
                    ))}
                  </select>
                </label>

                <label className="text-xs font-semibold text-slate-700 sm:col-span-2">
                  Specializations (comma-separated — creates searchable departments)
                  <input
                    value={editForm.specializations_text}
                    onChange={(e) => setEditForm({ ...editForm, specializations_text: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Latitude
                  <input
                    value={editForm.latitude}
                    onChange={(e) => setEditForm({ ...editForm, latitude: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Longitude
                  <input
                    value={editForm.longitude}
                    onChange={(e) => setEditForm({ ...editForm, longitude: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Verification Status
                  <select
                    disabled={!canVerify}
                    value={editForm.verification_status}
                    onChange={(e) => setEditForm({ ...editForm, verification_status: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal disabled:bg-slate-100"
                  >
                    <option value="PRELIMINARY">PRELIMINARY</option>
                    <option value="PENDING">PENDING</option>
                    <option value="VERIFIED">VERIFIED</option>
                    <option value="SUSPENDED">SUSPENDED</option>
                  </select>
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  Total Beds
                  <input
                    type="number"
                    value={editForm.total_beds}
                    onChange={(e) => setEditForm({ ...editForm, total_beds: e.target.value })}
                    className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-normal"
                  />
                </label>

                <div className="sm:col-span-2 flex flex-wrap items-center gap-5 pt-2">
                  <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                    <input
                      type="checkbox"
                      checked={editForm.emergency_available}
                      onChange={(e) => setEditForm({ ...editForm, emergency_available: e.target.checked })}
                      className="rounded border-slate-300"
                    />
                    24/7 Emergency Service Active
                  </label>
                  <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                    <input
                      type="checkbox"
                      checked={editForm.approved_for_listing}
                      onChange={(e) => setEditForm({ ...editForm, approved_for_listing: e.target.checked })}
                      className="rounded border-slate-300"
                    />
                    Approved for Location Listing
                  </label>
                </div>
              </div>

              <div className="flex items-center justify-between pt-4 border-t border-slate-100">
                <button
                  type="button"
                  disabled={geocoding}
                  onClick={() => handleAutoGeocode(true)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-sky-300 bg-sky-50 text-sky-800 text-xs font-bold"
                >
                  <Compass className="w-3.5 h-3.5" /> Re-Geocode Address
                </button>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setEditingHospital(null);
                      setEditForm(null);
                    }}
                    className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-700"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="px-5 py-2 rounded-xl bg-sky-700 hover:bg-sky-800 text-white text-xs font-extrabold disabled:opacity-60"
                  >
                    {submitting ? "Updating..." : "Save Changes"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
