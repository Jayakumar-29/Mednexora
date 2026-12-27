"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bell,
  Building2,
  CalendarPlus,
  Check,
  CheckCircle2,
  ClipboardList,
  Download,
  FileText,
  KeyRound,
  Loader2,
  MapPin,
  Search,
  Share2,
  Shield,
  SlidersHorizontal,
  Star,
  Stethoscope,
  UserCheck,
  X,
} from "lucide-react";
import { api } from "@/services/api";
import { DirectoryDoctor, Hospital, PatientProfile } from "@/types";
import HospitalCard from "@/components/HospitalCard";
import LocationMap from "@/components/LocationMap";

/* ============================================================================
 * 1. FIND HOSPITALS MODULE (Search, Sort Distance/Rating/Availability, Compare, Map)
 * ========================================================================== */
export function FindHospitalsModule({
  coords,
  locationName,
  onOpenLocationModal,
  onSelectForBooking,
}: {
  coords: { lat: number; lon: number } | null;
  locationName: string;
  onOpenLocationModal: () => void;
  onSelectForBooking: (h: Hospital) => void;
}) {
  const [query, setQuery] = useState("");
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [loading, setLoading] = useState(true);
  const [sortBy, setSortBy] = useState<"distance" | "rating" | "availability">("distance");
  const [compareIds, setCompareIds] = useState<Array<string | number>>([]);
  const [selectedMapHosp, setSelectedMapHosp] = useState<Hospital | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = useCallback(async (searchText?: string) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      if (searchText && searchText.trim()) {
        const res = await api.searchHospitalsByProblem({
          query: searchText.trim(),
          latitude: coords?.lat,
          longitude: coords?.lon,
          city: locationName,
        });
        setHospitals(res.hospitals || []);
      } else {
        const res = await api.discoverHospitals(
          coords?.lat ?? 11.028,
          coords?.lon ?? 77.004,
          25000
        );
        setHospitals(res.hospitals || []);
      }
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to fetch nearby hospitals.");
    } finally {
      setLoading(false);
    }
  }, [coords?.lat, coords?.lon, locationName]);

  useEffect(() => {
    load();
  }, [load]);

  const sortedHospitals = useMemo(() => {
    const arr = [...hospitals];
    if (sortBy === "rating") {
      arr.sort((a, b) => Number(b.rating || 0) - Number(a.rating || 0));
    } else if (sortBy === "availability") {
      arr.sort((a, b) => Number(b.available_slot_count || b.available_doctor_count || 0) - Number(a.available_slot_count || a.available_doctor_count || 0));
    } else {
      arr.sort((a, b) => Number(a.distance_km ?? 9999) - Number(b.distance_km ?? 9999));
    }
    return arr;
  }, [hospitals, sortBy]);

  const comparedList = sortedHospitals.filter((h) => compareIds.includes(h.id));

  const toggleCompare = (id: string | number) => {
    setCompareIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : prev.length >= 3 ? [...prev.slice(1), id] : [...prev, id]
    );
  };

  return (
    <div className="space-y-5 text-xs">
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-black text-slate-900">Find Hospitals Near {locationName}</h3>
            <p className="text-slate-500">Dynamic GPS &amp; manual location hospital search with comparison and distance sorting</p>
          </div>
          <button type="button" onClick={onOpenLocationModal} className="px-3.5 py-2 rounded-xl border border-sky-300 bg-sky-50 text-sky-800 font-bold inline-flex items-center gap-1.5">
            <MapPin className="w-3.5 h-3.5" /> Change GPS / Manual Location
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            load(query);
          }}
          className="flex flex-wrap gap-2"
        >
          <div className="flex-1 min-w-[220px] relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search hospital name, specialty, treatment, or medical issue..."
              className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2"
            />
          </div>
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value as any)} className="rounded-xl border border-slate-300 px-3 py-2 bg-white font-bold">
            <option value="distance">Sort: Distance</option>
            <option value="rating">Sort: Rating</option>
            <option value="availability">Sort: Open Slots</option>
          </select>
          <button type="submit" className="px-5 py-2 rounded-xl bg-sky-600 text-white font-black">Search</button>
        </form>
      </div>

      {errorMsg && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-800 font-bold">{errorMsg}</div>}

      {/* Side-by-Side Comparison Drawer */}
      {comparedList.length > 0 && (
        <div className="rounded-3xl border border-teal-200 bg-teal-50/60 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <b className="text-sm text-teal-950">Hospital Comparison ({comparedList.length}/3)</b>
            <button type="button" onClick={() => setCompareIds([])} className="text-slate-600 font-bold">Clear Compare</button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {comparedList.map((h) => (
              <div key={String(h.id)} className="rounded-2xl bg-white border border-teal-200 p-3 space-y-1">
                <b className="text-slate-900">{h.name}</b>
                <p className="text-slate-500">{h.distance_km != null ? `${h.distance_km} km away` : h.city}</p>
                <p>Rating: <b>{h.rating ?? "N/A"}</b> · Beds: <b>{h.total_beds ?? "N/A"}</b></p>
                <p>Doctors: <b>{h.available_doctor_count ?? h.doctor_count ?? 0}</b> · Slots: <b>{h.available_slot_count ?? 0}</b></p>
                <button type="button" onClick={() => onSelectForBooking(h)} className="mt-2 w-full py-1.5 rounded-lg bg-teal-600 text-white font-bold">Book Here</button>
              </div>
            ))}
          </div>
        </div>
      )}

      {coords && sortedHospitals.length > 0 && (
        <LocationMap
          latitude={coords.lat}
          longitude={coords.lon}
          locationName={locationName}
          hospitals={sortedHospitals}
          selectedHospital={selectedMapHosp}
          onSelectHospital={setSelectedMapHosp}
        />
      )}

      {loading ? (
        <div className="py-16 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-sky-600" /></div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {sortedHospitals.slice(0, 18).map((h) => (
            <div key={String(h.id)} className="space-y-2">
              <HospitalCard
                hospital={h}
                onShowOnMap={(hosp) => setSelectedMapHosp(hosp)}
                onBookHospital={onSelectForBooking}
              />
              <button
                type="button"
                onClick={() => toggleCompare(h.id)}
                className={`w-full py-1.5 rounded-xl border text-[11px] font-bold ${
                  compareIds.includes(h.id) ? "bg-teal-600 text-white border-teal-600" : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {compareIds.includes(h.id) ? "Selected for Comparison" : "+ Compare Hospital"}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
 * 2. FIND DOCTORS MODULE (Specialty, Hospital, Availability, Ratings, Live Slots)
 * ========================================================================== */
export function FindDoctorsModule({
  onSelectDoctorForBooking,
}: {
  onSelectDoctorForBooking: (hospitalId: number, doctorId: number, slotId?: number) => void;
}) {
  const [doctors, setDoctors] = useState<DirectoryDoctor[]>([]);
  const [specialties, setSpecialties] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [specialization, setSpecialization] = useState("ALL");
  const [availableOnly, setAvailableOnly] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorsDirectory({
        q: q || undefined,
        specialization: specialization !== "ALL" ? specialization : undefined,
        available_only: availableOnly,
      });
      setDoctors(res.doctors || []);
      if ((res.specializations || []).length > 0 && specialties.length === 0) {
        setSpecialties(res.specializations);
      }
    } catch {
      setDoctors([]);
    } finally {
      setLoading(false);
    }
  }, [q, specialization, availableOnly, specialties.length]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5 text-xs">
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-black text-slate-900 flex items-center gap-2"><Stethoscope className="w-4 h-4 text-teal-600" /> Find Verified Doctors Across Hospitals</h3>
            <p className="text-slate-500">Live slots from backend schedules, consultation fees, and post-consultation verified ratings</p>
          </div>
          <label className="inline-flex items-center gap-2 font-bold text-slate-700 cursor-pointer">
            <input type="checkbox" checked={availableOnly} onChange={(e) => setAvailableOnly(e.target.checked)} />
            <span>Available Only</span>
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search doctor name, specialty, qualification, or hospital..." className="flex-1 min-w-[220px] rounded-xl border border-slate-300 px-3 py-2" />
          <select value={specialization} onChange={(e) => setSpecialization(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 bg-white">
            <option value="ALL">All Specializations</option>
            {specialties.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button type="button" onClick={load} className="px-4 py-2 rounded-xl bg-slate-900 text-white font-black">Filter</button>
        </div>
      </div>

      {loading ? (
        <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-teal-600" /></div>
      ) : doctors.length === 0 ? (
        <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center text-slate-400">No matching doctors found for selected criteria.</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {doctors.map((d) => (
            <div key={d.id} className="rounded-3xl border border-slate-200 bg-white p-4 shadow-xs space-y-3 flex flex-col justify-between">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-black text-slate-900">{d.full_name}</h4>
                    <p className="text-sky-700 font-bold">{d.specialization}</p>
                    <p className="text-[11px] text-slate-500">{d.qualification} · {d.experience_years} yrs exp</p>
                  </div>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 font-black text-amber-800">
                    <Star className="w-3 h-3 fill-amber-400 text-amber-500" /> {Number(d.rating).toFixed(1)} ({d.review_count})
                  </span>
                </div>
                <p className="text-[11px] text-slate-600 flex items-center gap-1"><Building2 className="w-3.5 h-3.5 text-slate-400" /> {d.hospital_name}</p>
                <div className="flex items-center justify-between bg-slate-50 px-3 py-2 rounded-xl">
                  <span>Fee: <b className="text-slate-900">₹{d.consultation_fee}</b></span>
                  <span className={`font-bold ${d.is_available ? "text-emerald-700" : "text-slate-500"}`}>
                    {d.is_available ? `${d.open_slots_today} slots today` : `${d.upcoming_slots_7d} slots (7d)`}
                  </span>
                </div>
              </div>
              <button
                type="button"
                disabled={!d.hospital_id}
                onClick={() => d.hospital_id && onSelectDoctorForBooking(d.hospital_id, d.id, d.next_slots[0]?.id)}
                className="w-full py-2 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-40 text-white font-black inline-flex items-center justify-center gap-1.5"
              >
                <CalendarPlus className="w-3.5 h-3.5" /> Book Appointment
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
 * 3. PATIENT MEDICAL RECORDS MODULE (Chronological + Add + Share with Doctor)
 * ========================================================================== */
export function PatientMedicalRecordsModule() {
  const [records, setRecords] = useState<any[]>([]);
  const [summary, setSummary] = useState<any>({});
  const [doctors, setDoctors] = useState<DirectoryDoctor[]>([]);
  const [filterType, setFilterType] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({ record_type: "ALLERGY", title: "", summary: "", is_critical: false });
  const [shareDoctorId, setShareDoctorId] = useState<string>("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [recRes, docRes] = await Promise.all([
        api.getPatientMedicalRecords(filterType),
        api.getDoctorsDirectory().catch(() => ({ doctors: [] })),
      ]);
      setRecords(recRes.records || []);
      setSummary(recRes.patient_profile_medical_summary || {});
      setDoctors(docRes.doctors || []);
    } finally {
      setLoading(false);
    }
  }, [filterType]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.addPatientMedicalRecord(form);
      setForm({ record_type: "ALLERGY", title: "", summary: "", is_critical: false });
      setMsg("Medical record added chronologically.");
      await load();
    } catch (err: any) {
      setMsg(err.message || "Unable to add record.");
    }
  };

  const handleShare = async (rawId: number) => {
    if (!shareDoctorId) return;
    try {
      const res = await api.sharePatientMedicalRecord(rawId, Number(shareDoctorId));
      setMsg(`Shared record with ${res.shared_with_doctor}.`);
    } catch (err: any) {
      setMsg(err.message || "Sharing failed.");
    }
  };

  return (
    <div className="space-y-5 text-xs">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><span className="text-[10px] text-slate-400 uppercase font-black">Blood Group</span><p className="font-black text-base text-rose-700">{summary.blood_group || "Not set"}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><span className="text-[10px] text-slate-400 uppercase font-black">Allergies</span><p className="font-bold text-slate-800">{summary.allergies || "None recorded"}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><span className="text-[10px] text-slate-400 uppercase font-black">Conditions</span><p className="font-bold text-slate-800">{summary.chronic_conditions || "None recorded"}</p></div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5"><span className="text-[10px] text-slate-400 uppercase font-black">Past Surgeries</span><p className="font-bold text-slate-800">{summary.past_surgeries || "None recorded"}</p></div>
      </div>

      {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-emerald-800 font-bold">{msg}</div>}

      <form onSubmit={handleAdd} className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
        <h4 className="text-sm font-black text-slate-900">Add Medical Condition / Allergy / Surgery / Scan Record</h4>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
          <select value={form.record_type} onChange={(e) => setForm({ ...form, record_type: e.target.value })} className="rounded-xl border border-slate-300 px-3 py-2 bg-white">
            <option value="ALLERGY">Allergy</option>
            <option value="MEDICAL_HISTORY">Medical Condition</option>
            <option value="SURGERY">Past Surgery</option>
            <option value="IMAGING_SCAN">X-Ray / Scan</option>
            <option value="DISCHARGE_SUMMARY">Discharge Summary</option>
            <option value="TREATMENT">Treatment History</option>
          </select>
          <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Title (e.g. Penicillin Allergy, Appendectomy)" className="rounded-xl border border-slate-300 px-3 py-2" />
          <input value={form.summary} onChange={(e) => setForm({ ...form, summary: e.target.value })} placeholder="Details / date / hospital notes..." className="rounded-xl border border-slate-300 px-3 py-2" />
          <button type="submit" className="rounded-xl bg-slate-900 text-white font-black px-4 py-2">Save Record</button>
        </div>
      </form>

      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <h4 className="text-sm font-black text-slate-900">Chronological Health Timeline ({records.length})</h4>
          <div className="flex flex-wrap items-center gap-2">
            <select value={filterType} onChange={(e) => setFilterType(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white">
              <option value="ALL">All Records</option>
              <option value="CONSULTATION">Consultations</option>
              <option value="ALLERGY">Allergies</option>
              <option value="LAB_REPORT">Lab Reports</option>
              <option value="IMAGING_SCAN">X-Ray / Scans</option>
              <option value="SURGERY">Surgeries</option>
              <option value="DISCHARGE_SUMMARY">Discharge Summaries</option>
            </select>
            <select value={shareDoctorId} onChange={(e) => setShareDoctorId(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white">
              <option value="">Share target doctor...</option>
              {doctors.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
            </select>
          </div>
        </div>
        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-sky-600" /></div>
        ) : (
          <div className="space-y-2.5 max-h-[450px] overflow-y-auto">
            {records.map((r) => (
              <div key={r.id} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5 flex flex-wrap items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-black uppercase text-sky-700">{r.record_type} · {r.created_at?.slice(0, 10)}</span>
                  <h5 className="font-black text-slate-900">{r.title}</h5>
                  <p className="text-slate-600 mt-0.5">{r.summary}</p>
                </div>
                {r.source === "CLINICAL_RECORD" && shareDoctorId && (
                  <button type="button" onClick={() => handleShare(r.raw_id)} className="px-2.5 py-1 rounded-lg bg-teal-600 text-white font-bold inline-flex items-center gap-1">
                    <Share2 className="w-3 h-3" /> Share
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ============================================================================
 * 4. PATIENT NOTIFICATIONS & REMINDERS CENTRE
 * ========================================================================== */
export function PatientNotificationsModule({ onUnreadChange }: { onUnreadChange?: (count: number) => void }) {
  const [items, setItems] = useState<any[]>([]);
  const [category, setCategory] = useState("ALL");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getPatientNotifications(category);
      setItems(res.notifications || []);
      if (onUnreadChange) onUnreadChange(res.unread_count || 0);
    } finally {
      setLoading(false);
    }
  }, [category, onUnreadChange]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><Bell className="w-4 h-4 text-sky-600" /> Notifications &amp; Reminder Centre</h3>
        <div className="flex items-center gap-2">
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-1.5 bg-white">
            <option value="ALL">All Categories</option>
            <option value="APPOINTMENT">Appointments</option>
            <option value="QUEUE">Queue &amp; Check-In</option>
            <option value="PAYMENT">Payments &amp; Refunds</option>
            <option value="PRESCRIPTION">Prescriptions</option>
            <option value="REPORT">Lab Reports</option>
            <option value="EMERGENCY">Emergency Alerts</option>
          </select>
          <button
            type="button"
            onClick={async () => {
              await api.markAllPatientNotificationsRead();
              load();
            }}
            className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold"
          >
            Mark All Read
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-sky-600" /></div>
      ) : items.length === 0 ? (
        <p className="text-center py-8 text-slate-400">No notifications in this category.</p>
      ) : (
        <div className="space-y-2 max-h-[480px] overflow-y-auto">
          {items.map((n) => (
            <div key={n.id} className={`rounded-2xl border p-3.5 flex items-start justify-between gap-3 ${n.is_read ? "bg-slate-50 border-slate-200" : "bg-sky-50/70 border-sky-200"}`}>
              <div>
                <span className="text-[10px] font-black uppercase text-sky-700">{n.category} · {n.created_at?.slice(0, 16).replace("T", " ")}</span>
                <h4 className="font-black text-slate-900">{n.title}</h4>
                <p className="text-slate-600 mt-0.5">{n.message}</p>
              </div>
              {!n.is_read && (
                <button
                  type="button"
                  onClick={async () => {
                    await api.markPatientNotificationRead(n.id);
                    load();
                  }}
                  className="px-2.5 py-1 rounded-lg bg-white border border-sky-300 text-sky-800 font-bold shrink-0"
                >
                  Mark Read
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* ============================================================================
 * 5. PATIENT PROFILE & PRIVACY / PASSWORD SETTINGS MODULE
 * ========================================================================== */
export function PatientProfileSettingsModule({
  profile,
  onProfileUpdated,
  mode = "PROFILE",
}: {
  profile: PatientProfile | null;
  onProfileUpdated: (p: PatientProfile) => void;
  mode?: "PROFILE" | "SETTINGS";
}) {
  const [form, setForm] = useState({
    full_name: profile?.full_name || "",
    mobile_number: profile?.mobile_number || "",
    age: profile?.age ? String(profile.age) : "",
    blood_group: profile?.blood_group || "",
    emergency_contact_name: profile?.emergency_contact_name || "",
    emergency_contact_phone: profile?.emergency_contact_phone || "",
    allergies: profile?.allergies || "",
    chronic_conditions: profile?.chronic_conditions || "",
    past_surgeries: profile?.past_surgeries || "",
    preferred_language: profile?.preferred_language || "en",
    photo_url: profile?.photo_url || "",
    consent_ai_history: Boolean(profile?.consent_ai_history),
    consent_share_reports: profile?.consent_share_reports ?? true,
  });
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "" });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (profile) {
      setForm({
        full_name: profile.full_name || "",
        mobile_number: profile.mobile_number || "",
        age: profile.age ? String(profile.age) : "",
        blood_group: profile.blood_group || "",
        emergency_contact_name: profile.emergency_contact_name || "",
        emergency_contact_phone: profile.emergency_contact_phone || "",
        allergies: profile.allergies || "",
        chronic_conditions: profile.chronic_conditions || "",
        past_surgeries: profile.past_surgeries || "",
        preferred_language: profile.preferred_language || "en",
        photo_url: profile.photo_url || "",
        consent_ai_history: Boolean(profile.consent_ai_history),
        consent_share_reports: profile.consent_share_reports ?? true,
      });
    }
  }, [profile]);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const updated = await api.updatePatientProfile({
        full_name: form.full_name || undefined,
        mobile_number: form.mobile_number || undefined,
        age: form.age ? Number(form.age) : undefined,
        blood_group: form.blood_group || undefined,
        emergency_contact_name: form.emergency_contact_name || undefined,
        emergency_contact_phone: form.emergency_contact_phone || undefined,
        allergies: form.allergies || undefined,
        chronic_conditions: form.chronic_conditions || undefined,
        past_surgeries: form.past_surgeries || undefined,
        preferred_language: form.preferred_language,
        photo_url: form.photo_url || undefined,
        consent_ai_history: form.consent_ai_history,
        consent_share_reports: form.consent_share_reports,
      });
      onProfileUpdated(updated);
      setMsg("Profile & consent preferences updated.");
    } catch (err: any) {
      setMsg(err.message || "Update failed.");
    } finally {
      setSaving(false);
    }
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await api.changePassword(pwForm);
      setPwForm({ current_password: "", new_password: "" });
      setMsg("Password updated securely.");
    } catch (err: any) {
      setMsg(err.message || "Password update failed.");
    }
  };

  return (
    <div className="space-y-5 text-xs">
      {msg && <div className="rounded-xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-teal-900 font-bold">{msg}</div>}

      {mode === "PROFILE" ? (
        <form onSubmit={saveProfile} className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <h3 className="text-base font-black text-slate-900">Patient Personal, Emergency Contact &amp; Medical Profile</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <label>Full Name<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Mobile Number<input value={form.mobile_number} onChange={(e) => setForm({ ...form, mobile_number: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Age<input type="number" value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Blood Group<input value={form.blood_group} onChange={(e) => setForm({ ...form, blood_group: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Emergency Contact Name<input value={form.emergency_contact_name} onChange={(e) => setForm({ ...form, emergency_contact_name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Emergency Contact Phone<input value={form.emergency_contact_phone} onChange={(e) => setForm({ ...form, emergency_contact_phone: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label className="md:col-span-3">Profile Photo URL<input value={form.photo_url} onChange={(e) => setForm({ ...form, photo_url: e.target.value })} placeholder="https://..." className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Known Allergies<input value={form.allergies} onChange={(e) => setForm({ ...form, allergies: e.target.value })} placeholder="e.g. Penicillin, Peanuts" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Chronic Conditions<input value={form.chronic_conditions} onChange={(e) => setForm({ ...form, chronic_conditions: e.target.value })} placeholder="e.g. Hypertension, Type 2 Diabetes" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
            <label>Past Surgeries<input value={form.past_surgeries} onChange={(e) => setForm({ ...form, past_surgeries: e.target.value })} placeholder="e.g. Appendectomy (2018)" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" /></label>
          </div>
          <button type="submit" disabled={saving} className="px-6 py-2.5 rounded-xl bg-teal-600 text-white font-black">
            {saving ? "Saving..." : "Save Profile Changes"}
          </button>
        </form>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <form onSubmit={changePassword} className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><KeyRound className="w-4 h-4 text-sky-600" /> Password Security</h3>
            <input required type="password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} placeholder="Current password" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <input required minLength={8} type="password" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} placeholder="New password (min 8 characters)" className="w-full rounded-xl border border-slate-300 px-3 py-2" />
            <button type="submit" className="px-5 py-2 rounded-xl bg-slate-900 text-white font-black">Change Password</button>
          </form>

          <form onSubmit={saveProfile} className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
            <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><Shield className="w-4 h-4 text-teal-600" /> Privacy &amp; AI Consent Controls</h3>
            <label className="flex items-start gap-2.5 bg-slate-50 p-3 rounded-xl cursor-pointer">
              <input type="checkbox" checked={form.consent_ai_history} onChange={(e) => setForm({ ...form, consent_ai_history: e.target.checked })} className="mt-0.5" />
              <span><b>Allow AI Health Assistant Context:</b> Let the assistant personalize replies using my saved allergies, Rx, and lab summaries.</span>
            </label>
            <label className="flex items-start gap-2.5 bg-slate-50 p-3 rounded-xl cursor-pointer">
              <input type="checkbox" checked={form.consent_share_reports} onChange={(e) => setForm({ ...form, consent_share_reports: e.target.checked })} className="mt-0.5" />
              <span><b>Allow Report &amp; Record Sharing:</b> Permit explicitly sharing uploaded medical reports with selected MedNexora doctors.</span>
            </label>
            <label className="block">
              Preferred Language
              <select value={form.preferred_language} onChange={(e) => setForm({ ...form, preferred_language: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 bg-white">
                <option value="en">English</option>
                <option value="ta">Tamil (தமிழ்)</option>
                <option value="te">Telugu (తెలుగు)</option>
                <option value="hi">Hindi (हिन्दी)</option>
                <option value="kn">Kannada (ಕನ್ನಡ)</option>
                <option value="ml">Malayalam (മലയാളം)</option>
              </select>
            </label>
            <button type="submit" disabled={saving} className="px-5 py-2 rounded-xl bg-teal-600 text-white font-black">Save Settings &amp; Consent</button>
          </form>
        </div>
      )}
    </div>
  );
}
