"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Ambulance,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Clock,
  Compass,
  FileUp,
  Loader2,
  MapPin,
  Navigation,
  PhoneCall,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Siren,
  XCircle,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import { api } from "@/services/api";
import { getStoredLocation, getStoredToken, getStoredUser, setStoredLocation } from "@/lib/auth";
import { EmergencyCategoryMeta, EmergencyRequestRecord } from "@/types";
import { applyHospitalImageFallback, getHospitalPhotoUrl } from "@/lib/hospitalVisuals";

const MANUAL_CITY_HUBS = [
  { name: "Coimbatore, Tamil Nadu", lat: 11.0168, lon: 76.9558 },
  { name: "Chennai, Tamil Nadu", lat: 13.0827, lon: 80.2707 },
  { name: "Bengaluru, Karnataka", lat: 12.9716, lon: 77.5946 },
  { name: "Kochi, Kerala", lat: 9.9312, lon: 76.2673 },
  { name: "Madurai, Tamil Nadu", lat: 9.9252, lon: 78.1198 },
  { name: "Nellore, Andhra Pradesh", lat: 14.4426, lon: 79.9865 },
  { name: "Tirupati, Andhra Pradesh", lat: 13.6288, lon: 79.4192 },
];

const STATUS_BADGE_MAP: Record<string, string> = {
  REQUESTED: "bg-amber-100 text-amber-900 border-amber-300",
  ACKNOWLEDGED: "bg-sky-100 text-sky-900 border-sky-300",
  UNDER_ASSESSMENT: "bg-indigo-100 text-indigo-900 border-indigo-300",
  ACCEPTED: "bg-emerald-100 text-emerald-900 border-emerald-300",
  IN_TREATMENT: "bg-teal-100 text-teal-900 border-teal-300",
  TRANSFERRED: "bg-purple-100 text-purple-900 border-purple-300",
  COMPLETED: "bg-slate-200 text-slate-800 border-slate-300",
  CANCELLED: "bg-rose-100 text-rose-800 border-rose-300",
};

export default function EmergencyAssistancePage() {
  const [user, setUser] = useState<any>(null);
  const [sosArmed, setSosArmed] = useState(false);

  // Categories
  const [categories, setCategories] = useState<EmergencyCategoryMeta[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<EmergencyCategoryMeta | null>(null);
  const [disclaimer, setDisclaimer] = useState<string>(
    "MedNexora Emergency Assistance coordinates notifications with participating hospitals, but does NOT replace government emergency services (112 / 108) and does NOT guarantee ambulance dispatch."
  );

  // GPS & Manual Location
  const [locationName, setLocationName] = useState("Detecting GPS location...");
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [manualQuery, setManualQuery] = useState("");
  const [geocoding, setGeocoding] = useState(false);
  const [showLocationPicker, setShowLocationPicker] = useState(false);

  // Hospitals Discovery
  const [hospitals, setHospitals] = useState<any[]>([]);
  const [selectedMapHospital, setSelectedMapHospital] = useState<any | null>(null);
  const [loadingHospitals, setLoadingHospitals] = useState(false);

  // Emergency Request Form & Tracking
  const [requestTargetHospital, setRequestTargetHospital] = useState<any | null>(null);
  const [formState, setFormState] = useState({
    patient_name: "",
    patient_phone: "",
    patient_symptoms: "",
    medical_history: "",
    allergies: "",
    doc_name: "",
    doc_note: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [activeCase, setActiveCase] = useState<EmergencyRequestRecord | null>(null);
  const [myCases, setMyCases] = useState<EmergencyRequestRecord[]>([]);
  const [lookupId, setLookupId] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const loadCategories = useCallback(async () => {
    try {
      const res = await api.getEmergencyCategories();
      setCategories(res.categories || []);
      if (res.disclaimer) setDisclaimer(res.disclaimer);
      if ((res.categories || []).length > 0) {
        setSelectedCategory(res.categories[0]);
      }
    } catch {
      // Fallback gracefully if network retry needed
    }
  }, []);

  const fetchNearby = useCallback(
    async (lat?: number, lon?: number, catName?: string) => {
      setLoadingHospitals(true);
      try {
        const res = await api.discoverEmergencyHospitals(lat, lon, catName);
        setHospitals(res.hospitals || []);
        if ((res.hospitals || []).length > 0) {
          setSelectedMapHospital(res.hospitals[0]);
        }
      } catch (err: any) {
        setNotice(err.message || "Unable to discover nearby hospitals right now. Call 112 immediately if critical.");
      } finally {
        setLoadingHospitals(false);
      }
    },
    []
  );

  const detectGps = useCallback(() => {
    if (typeof navigator !== "undefined" && navigator.geolocation) {
      setLocationName("Requesting GPS coordinates...");
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = pos.coords.latitude;
          const lon = pos.coords.longitude;
          const label = `GPS (${lat.toFixed(4)}, ${lon.toFixed(4)})`;
          setCoords({ lat, lon });
          setLocationName(label);
          setStoredLocation({ latitude: lat, longitude: lon, name: label });
          void fetchNearby(lat, lon, selectedCategory?.name);
        },
        () => {
          const fallback = getStoredLocation() || { latitude: 11.0168, longitude: 76.9558, name: "Coimbatore, Tamil Nadu" };
          setCoords({ lat: fallback.latitude, lon: fallback.longitude });
          setLocationName(fallback.name);
          void fetchNearby(fallback.latitude, fallback.longitude, selectedCategory?.name);
        },
        { timeout: 8000 }
      );
    } else {
      const fallback = getStoredLocation() || { latitude: 11.0168, longitude: 76.9558, name: "Coimbatore, Tamil Nadu" };
      setCoords({ lat: fallback.latitude, lon: fallback.longitude });
      setLocationName(fallback.name);
      void fetchNearby(fallback.latitude, fallback.longitude, selectedCategory?.name);
    }
  }, [fetchNearby, selectedCategory?.name]);

  useEffect(() => {
    const u = getStoredUser();
    setUser(u);
    void loadCategories();

    if (getStoredToken() && u?.role === "patient") {
      api.getPatientProfile()
        .then((p) => {
          setFormState((prev) => ({
            ...prev,
            patient_name: prev.patient_name || p.full_name || u.full_name || "",
            patient_phone: prev.patient_phone || p.mobile_number || "",
          }));
        })
        .catch(() => null);
      api.getMyEmergencyRequests()
        .then((list) => {
          setMyCases(list || []);
          if (list && list.length > 0 && !["COMPLETED", "CANCELLED"].includes(list[0].status)) {
            setActiveCase(list[0]);
            setSosArmed(true);
          }
        })
        .catch(() => null);
    }

    const saved = getStoredLocation();
    if (saved) {
      setCoords({ lat: saved.latitude, lon: saved.longitude });
      setLocationName(saved.name);
      void fetchNearby(saved.latitude, saved.longitude);
    } else {
      detectGps();
    }
  }, [detectGps, fetchNearby, loadCategories]);

  // Poll active emergency status every 12 seconds
  useEffect(() => {
    if (!activeCase || ["COMPLETED", "CANCELLED"].includes(activeCase.status)) return;
    const timer = setInterval(async () => {
      try {
        const updated = await api.trackEmergencyRequest(activeCase.case_id);
        setActiveCase(updated);
      } catch {
        // silent poll retry
      }
    }, 12000);
    return () => clearInterval(timer);
  }, [activeCase]);

  const handleManualGeocode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualQuery.trim()) return;
    setGeocoding(true);
    try {
      const geo = await api.geocodeLocation(manualQuery.trim());
      setCoords({ lat: geo.latitude, lon: geo.longitude });
      setLocationName(geo.address || manualQuery.trim());
      setStoredLocation({ latitude: geo.latitude, longitude: geo.longitude, name: geo.address || manualQuery.trim() });
      setShowLocationPicker(false);
      await fetchNearby(geo.latitude, geo.longitude, selectedCategory?.name);
    } catch (err: any) {
      setNotice(err.message || "Could not resolve that address. Choose a regional city below.");
    } finally {
      setGeocoding(false);
    }
  };

  const handleSelectCityHub = async (hub: { name: string; lat: number; lon: number }) => {
    setCoords({ lat: hub.lat, lon: hub.lon });
    setLocationName(hub.name);
    setStoredLocation({ latitude: hub.lat, longitude: hub.lon, name: hub.name });
    setShowLocationPicker(false);
    await fetchNearby(hub.lat, hub.lon, selectedCategory?.name);
  };

  const handleSelectCategory = async (cat: EmergencyCategoryMeta) => {
    setSelectedCategory(cat);
    if (coords) {
      await fetchNearby(coords.lat, coords.lon, cat.name);
    }
  };

  const handleSubmitEmergency = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!requestTargetHospital) return;
    setSubmitting(true);
    setNotice(null);
    try {
      const uploadedDocs = formState.doc_name.trim()
        ? [{ name: formState.doc_name.trim(), content_type: "application/pdf", size_bytes: 1024, summary_note: formState.doc_note.trim() }]
        : [];
      const created = await api.submitEmergencyRequest({
        hospital_id: Number(requestTargetHospital.id),
        patient_name: formState.patient_name.trim(),
        patient_phone: formState.patient_phone.trim(),
        emergency_category: selectedCategory?.name || "Other Medical Emergency",
        patient_symptoms: formState.patient_symptoms.trim() || `${selectedCategory?.name || "Emergency"} assistance requested`,
        latitude: coords?.lat,
        longitude: coords?.lon,
        location_address: locationName,
        medical_history: formState.medical_history.trim() || undefined,
        allergies: formState.allergies.trim() || undefined,
        uploaded_documents: uploadedDocs,
      });
      setActiveCase(created);
      setRequestTargetHospital(null);
      setSosArmed(true);
      setNotice(`Emergency Request ${created.case_id} saved and sent to ${created.hospital_name}. Status is REQUESTED pending hospital acknowledgement.`);
      if (getStoredToken()) {
        api.getMyEmergencyRequests().then((l) => setMyCases(l || [])).catch(() => null);
      }
    } catch (err: any) {
      setNotice(err.message || "Unable to submit request. Call 112 or the hospital emergency number directly.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLookupById = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lookupId.trim()) return;
    try {
      const found = await api.trackEmergencyRequest(lookupId.trim().toUpperCase());
      setActiveCase(found);
      setSosArmed(true);
    } catch (err: any) {
      setNotice(err.message || "Emergency ID not found.");
    }
  };

  const handleEscalate = async () => {
    if (!activeCase) return;
    try {
      const res = await api.escalateEmergencyRequest(activeCase.case_id);
      setActiveCase(res.case);
      setNotice(res.escalated ? `Escalation Level ${res.escalation_level} sent to on-duty doctors.` : "Hospital has already acknowledged this case.");
    } catch (err: any) {
      setNotice(err.message || "Escalation failed.");
    }
  };

  const handleCancelCase = async () => {
    if (!activeCase || !window.confirm(`Cancel emergency request ${activeCase.case_id}?`)) return;
    try {
      const updated = await api.cancelEmergencyRequest(activeCase.case_id, "Cancelled by patient/caller");
      setActiveCase(updated);
      setNotice(`Emergency ${updated.case_id} marked CANCELLED.`);
    } catch (err: any) {
      setNotice(err.message || "Failed to cancel emergency request.");
    }
  };

  // Interactive OSM Map coordinates
  const mapLat = selectedMapHospital?.latitude ?? coords?.lat ?? 11.0168;
  const mapLon = selectedMapHospital?.longitude ?? coords?.lon ?? 76.9558;
  const span = selectedMapHospital ? 0.014 : 0.032;
  const bbox = `${(mapLon - span).toFixed(6)},${(mapLat - span).toFixed(6)},${(mapLon + span).toFixed(6)},${(mapLat + span).toFixed(6)}`;
  const osmUrl = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${encodeURIComponent(`${mapLat},${mapLon}`)}`;

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar user={user} showEmergencyShortcut={false} />

      {/* Prominent National 112 Helpline & Emergency Header */}
      <div className="bg-gradient-to-r from-rose-700 via-red-700 to-rose-800 text-white py-4 px-4 shadow-lg">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-white/15 border border-white/25 flex items-center justify-center">
              <Ambulance className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <p className="text-[10px] font-black uppercase tracking-[0.2em] text-rose-200">
                MedNexora Emergency Assistance
              </p>
              <h1 className="text-lg sm:text-xl font-black tracking-tight">
                National Emergency Helpline: <span className="underline">112</span> · Ambulance: 108
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href="tel:112"
              className="px-4 py-2.5 rounded-xl bg-white text-rose-700 hover:bg-rose-50 font-black text-sm flex items-center gap-2 shadow-md"
            >
              <PhoneCall className="w-4 h-4 text-rose-600" />
              Call 112 Now
            </a>
            <a
              href="tel:108"
              className="px-4 py-2.5 rounded-xl bg-rose-900/90 hover:bg-rose-950 border border-rose-400/40 text-white font-bold text-xs flex items-center gap-1.5"
            >
              <PhoneCall className="w-3.5 h-3.5" /> 108 Ambulance
            </a>
            <Link
              href={user?.role === "patient" ? "/patient" : "/login"}
              className="px-3.5 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-bold inline-flex items-center gap-1"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back
            </Link>
          </div>
        </div>
      </div>

      {/* Explicit Legal & Clinical Safety Notice */}
      <div className="bg-amber-50 border-b border-amber-200 px-4 py-2.5">
        <div className="max-w-7xl mx-auto flex items-start gap-2.5 text-xs text-amber-950">
          <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
          <p className="font-semibold leading-relaxed">
            {disclaimer}
          </p>
        </div>
      </div>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {notice && (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-bold text-emerald-950 flex items-center justify-between gap-3">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
          </div>
        )}

        {/* Prominent SOS Emergency Gate + Quick Track Bar */}
        {!sosArmed ? (
          <section className="rounded-3xl border-2 border-rose-200 bg-white p-6 sm:p-8 shadow-xl">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
              <div className="lg:col-span-7 space-y-3">
                <span className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-rose-100 text-rose-800 text-[11px] font-black uppercase tracking-wider">
                  <Siren className="w-3.5 h-3.5" /> SOS Emergency Activation
                </span>
                <h2 className="text-2xl sm:text-3xl font-black text-slate-950">
                  Are you or someone nearby experiencing a medical emergency?
                </h2>
                <p className="text-sm text-slate-600 leading-relaxed">
                  For immediate life-threatening symptoms, dial <strong>112</strong> directly. Tap SOS below to detect your GPS location, select an emergency category, locate nearby hospitals on an interactive map, and notify the chosen hospital&apos;s emergency team.
                </p>
                <div className="pt-2 flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={() => {
                      setSosArmed(true);
                      detectGps();
                    }}
                    className="px-6 py-4 rounded-2xl bg-rose-600 hover:bg-rose-700 text-white font-black text-sm tracking-wide shadow-lg shadow-rose-600/30 inline-flex items-center gap-2 transition-transform active:scale-95"
                  >
                    <Siren className="w-5 h-5 animate-pulse" />
                    ACTIVATE SOS &amp; FIND NEARBY HOSPITALS
                  </button>
                  <button
                    type="button"
                    onClick={() => setSosArmed(true)}
                    className="px-5 py-4 rounded-2xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 font-bold text-sm"
                  >
                    Open Emergency Dashboard
                  </button>
                </div>
              </div>

              {/* Lookup Existing Emergency ID */}
              <form onSubmit={handleLookupById} className="lg:col-span-5 rounded-2xl bg-slate-50 border border-slate-200 p-5 space-y-3">
                <h3 className="text-sm font-black text-slate-900">Track Existing Emergency Request</h3>
                <p className="text-xs text-slate-500">Enter your Emergency ID (e.g., EMG-20261223-A1B2) to check real-time acknowledgement and hospital response status.</p>
                <div className="flex gap-2">
                  <input
                    value={lookupId}
                    onChange={(e) => setLookupId(e.target.value)}
                    placeholder="EMG-YYYYMMDD-XXXX"
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono uppercase bg-white"
                  />
                  <button type="submit" className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold">Track</button>
                </div>
              </form>
            </div>
          </section>
        ) : (
          <>
            {/* Live Emergency Request Tracker (when active or selected) */}
            {activeCase && (
              <section className="rounded-3xl border-2 border-rose-300 bg-white p-5 sm:p-6 shadow-md space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="px-2.5 py-1 rounded-lg bg-rose-600 text-white text-xs font-black font-mono">{activeCase.case_id}</span>
                      <span className={`px-3 py-1 rounded-full text-xs font-black border ${STATUS_BADGE_MAP[activeCase.status] || "bg-slate-100 text-slate-800"}`}>
                        {activeCase.status}
                      </span>
                      <span className="text-xs font-bold text-slate-600">
                        {activeCase.acknowledged ? "Acknowledged by Hospital Team" : "Awaiting Hospital Acknowledgement (Not yet accepted)"}
                      </span>
                    </div>
                    <h2 className="text-lg font-black text-slate-950 mt-2">
                      {activeCase.hospital_name} · {activeCase.emergency_category}
                    </h2>
                    <p className="text-xs text-slate-500">
                      Submitted: {activeCase.created_at ? new Date(activeCase.created_at).toLocaleString() : "Now"}
                      {activeCase.hospital_emergency_phone ? ` · Hospital Emergency Contact: ${activeCase.hospital_emergency_phone}` : ""}
                      {activeCase.assigned_doctor_name ? ` · Assigned Clinician: Dr. ${activeCase.assigned_doctor_name}` : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => api.trackEmergencyRequest(activeCase.case_id).then(setActiveCase)}
                      className="px-3 py-2 rounded-xl border border-slate-200 font-bold inline-flex items-center gap-1 hover:bg-slate-50"
                    >
                      <RefreshCw className="w-3.5 h-3.5" /> Refresh Status
                    </button>
                    {activeCase.status === "REQUESTED" && (
                      <button
                        type="button"
                        onClick={handleEscalate}
                        className="px-3 py-2 rounded-xl bg-amber-100 text-amber-950 border border-amber-300 font-bold"
                      >
                        Escalate Alert (L{activeCase.escalation_level})
                      </button>
                    )}
                    {!["COMPLETED", "CANCELLED"].includes(activeCase.status) && (
                      <button
                        type="button"
                        onClick={handleCancelCase}
                        className="px-3 py-2 rounded-xl bg-rose-50 text-rose-700 border border-rose-200 font-bold inline-flex items-center gap-1"
                      >
                        <XCircle className="w-3.5 h-3.5" /> Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* Chronological Status Timeline */}
                <div className="space-y-2">
                  <p className="text-xs font-black uppercase tracking-wider text-slate-500">Emergency Response Timeline</p>
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {(activeCase.status_history || []).map((step) => (
                      <div key={step.id} className="rounded-2xl border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
                        <div className="flex justify-between items-center">
                          <span className="font-black text-slate-900">{step.status}</span>
                          <span className="text-[10px] uppercase font-bold text-slate-500">{step.changed_by_role}</span>
                        </div>
                        <p className="text-slate-600">{step.note}</p>
                        <p className="text-[10px] text-slate-400">{step.created_at ? new Date(step.created_at).toLocaleString() : ""}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            )}

            {/* Step 1: GPS Location + Category Selection */}
            <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* GPS & Location Bar */}
              <div className="lg:col-span-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-black text-slate-900 flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-rose-600" /> Step 1 · Your Location
                  </h2>
                  <button
                    type="button"
                    onClick={detectGps}
                    className="text-xs font-bold text-sky-700 hover:underline inline-flex items-center gap-1"
                  >
                    <Compass className="w-3.5 h-3.5" /> Re-detect GPS
                  </button>
                </div>

                <div className="rounded-2xl bg-slate-50 border border-slate-200 p-3 text-xs space-y-1">
                  <p className="font-bold text-slate-900">{locationName}</p>
                  {coords && (
                    <p className="font-mono text-[11px] text-slate-500">
                      Lat: {coords.lat.toFixed(5)} · Lon: {coords.lon.toFixed(5)}
                    </p>
                  )}
                </div>

                <form onSubmit={handleManualGeocode} className="flex gap-2">
                  <input
                    value={manualQuery}
                    onChange={(e) => setManualQuery(e.target.value)}
                    placeholder="Enter street, area, PIN or city..."
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                  <button type="submit" disabled={geocoding} className="px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold">
                    {geocoding ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : "Set"}
                  </button>
                </form>

                <div>
                  <button
                    type="button"
                    onClick={() => setShowLocationPicker(!showLocationPicker)}
                    className="text-xs font-bold text-rose-700 underline"
                  >
                    {showLocationPicker ? "Hide quick city hubs" : "Select regional city manually"}
                  </button>
                  {showLocationPicker && (
                    <div className="mt-2 grid grid-cols-1 gap-1.5 max-h-40 overflow-y-auto">
                      {MANUAL_CITY_HUBS.map((hub) => (
                        <button
                          key={hub.name}
                          type="button"
                          onClick={() => handleSelectCityHub(hub)}
                          className="text-left px-3 py-1.5 rounded-xl border border-slate-200 hover:border-rose-400 hover:bg-rose-50 text-xs font-semibold"
                        >
                          {hub.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {/* Lookup another ID */}
                <form onSubmit={handleLookupById} className="pt-3 border-t border-slate-100 space-y-2">
                  <label className="text-[11px] font-bold text-slate-600 block">Track Another Emergency ID</label>
                  <div className="flex gap-2">
                    <input value={lookupId} onChange={(e) => setLookupId(e.target.value)} placeholder="EMG-..." className="flex-1 rounded-xl border border-slate-300 px-3 py-1.5 text-xs uppercase font-mono" />
                    <button type="submit" className="px-3 py-1.5 rounded-xl bg-slate-100 border border-slate-300 text-xs font-bold">Load</button>
                  </div>
                </form>

                {myCases.length > 0 && (
                  <div className="pt-3 border-t border-slate-100 space-y-1.5">
                    <p className="text-[11px] font-bold text-slate-500 uppercase">Your Recent Requests</p>
                    {myCases.slice(0, 3).map((c) => (
                      <button
                        key={c.case_id}
                        type="button"
                        onClick={() => setActiveCase(c)}
                        className="w-full text-left px-3 py-2 rounded-xl border border-slate-200 hover:border-rose-400 text-xs flex justify-between items-center"
                      >
                        <span className="font-mono font-bold">{c.case_id}</span>
                        <span className="text-[10px] font-black">{c.status}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* 16 Selectable Emergency Categories */}
              <div className="lg:col-span-8 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-black text-slate-900">Step 2 · Select Emergency Category (16 Clinical Scenarios)</h2>
                    <p className="text-[11px] text-slate-500">Alerts emergency team and relevant specialists. Category selection does not solely determine clinical triage severity.</p>
                  </div>
                  {selectedCategory && (
                    <span className="px-3 py-1 rounded-full bg-rose-100 text-rose-800 text-xs font-bold">
                      {selectedCategory.name}
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 max-h-64 overflow-y-auto pr-1">
                  {categories.map((cat) => {
                    const active = selectedCategory?.id === cat.id;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => handleSelectCategory(cat)}
                        className={`p-2.5 rounded-2xl border text-left transition-all ${
                          active
                            ? "border-rose-600 bg-rose-50 ring-2 ring-rose-500/20"
                            : "border-slate-200 hover:border-rose-300 bg-white"
                        }`}
                      >
                        <p className="text-xs font-extrabold text-slate-900 leading-tight">{cat.name}</p>
                        <p className="text-[10px] text-slate-500 mt-1 line-clamp-2">{cat.departments.join(", ")}</p>
                      </button>
                    );
                  })}
                </div>

                {selectedCategory && (
                  <div className="rounded-2xl bg-sky-50 border border-sky-200 p-3 text-xs text-sky-950 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <p className="font-bold">{selectedCategory.name}: {selectedCategory.description}</p>
                      <p className="text-[11px] text-sky-800 mt-0.5"><strong>First-Aid Note:</strong> {selectedCategory.guidance}</p>
                    </div>
                    <span className="text-[10px] font-black uppercase bg-white px-2.5 py-1 rounded-lg border border-sky-200 shrink-0">
                      Departments: {selectedCategory.departments.join(" · ")}
                    </span>
                  </div>
                )}
              </div>
            </section>

            {/* Step 3: Interactive Emergency Map + Nearby Hospitals Discovery */}
            <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Interactive Map */}
              <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white overflow-hidden shadow-xs flex flex-col">
                <div className="p-4 border-b border-slate-100 flex items-center justify-between bg-slate-50">
                  <div>
                    <p className="text-[10px] font-black uppercase text-rose-700">Live Emergency Map</p>
                    <h3 className="text-sm font-black text-slate-900 truncate max-w-[260px]">
                      {selectedMapHospital ? selectedMapHospital.name : locationName}
                    </h3>
                  </div>
                  {selectedMapHospital?.directions_url && (
                    <a
                      href={selectedMapHospital.directions_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-bold inline-flex items-center gap-1"
                    >
                      <Navigation className="w-3.5 h-3.5 text-teal-300" /> Directions
                    </a>
                  )}
                </div>
                <div className="h-80 lg:flex-1 min-h-[340px] bg-slate-100">
                  <iframe
                    key={`${mapLat}-${mapLon}`}
                    title="Emergency Hospital Map"
                    src={osmUrl}
                    className="w-full h-full border-0"
                    loading="lazy"
                  />
                </div>
              </div>

              {/* Nearby Hospital List */}
              <div className="lg:col-span-7 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-black text-slate-900">
                    Step 3 · Select Nearby Hospital ({hospitals.length} Found)
                  </h2>
                  <button
                    type="button"
                    onClick={() => coords && fetchNearby(coords.lat, coords.lon, selectedCategory?.name)}
                    className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold inline-flex items-center gap-1"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${loadingHospitals ? "animate-spin text-rose-600" : ""}`} /> Refresh
                  </button>
                </div>

                {loadingHospitals ? (
                  <div className="rounded-3xl border border-slate-200 bg-white py-16 text-center">
                    <Loader2 className="w-7 h-7 animate-spin text-rose-600 mx-auto" />
                    <p className="text-xs text-slate-500 mt-2">Locating nearest hospitals by geographic distance...</p>
                  </div>
                ) : hospitals.length === 0 ? (
                  <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center">
                    <Building2 className="w-10 h-10 text-slate-300 mx-auto" />
                    <p className="text-sm font-bold text-slate-800 mt-2">No hospitals found in current radius</p>
                    <p className="text-xs text-slate-500 mt-1">Change city manually above or dial 112 immediately.</p>
                  </div>
                ) : (
                  <div className="space-y-3 max-h-[540px] overflow-y-auto pr-1">
                    {hospitals.map((h) => (
                      <div
                        key={String(h.id)}
                        className={`rounded-2xl border bg-white p-4 shadow-xs transition-all flex flex-col sm:flex-row gap-4 ${
                          selectedMapHospital?.id === h.id ? "border-rose-400 ring-2 ring-rose-500/15" : "border-slate-200"
                        }`}
                      >
                        <img
                          src={getHospitalPhotoUrl(h)}
                          alt={h.name}
                          onError={(e) => applyHospitalImageFallback(e, h)}
                          className="w-full sm:w-28 h-28 rounded-xl object-cover bg-slate-100 shrink-0"
                        />
                        <div className="flex-1 space-y-1.5 min-w-0">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <h3 className="text-sm font-black text-slate-950">{h.name}</h3>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-black border ${
                                h.verified_by_mednexora
                                  ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                                  : "bg-amber-50 text-amber-800 border-amber-200"
                              }`}
                            >
                              {h.verified_by_mednexora ? "VERIFIED PARTNER" : "UNVERIFIED / EXTERNAL"}
                            </span>
                          </div>
                          <p className="text-xs text-slate-500">{h.address}</p>
                          <div className="flex flex-wrap gap-2 text-[11px] font-bold">
                            {h.distance_km != null && (
                              <span className="text-teal-800 bg-teal-50 px-2 py-0.5 rounded-md">
                                {Number(h.distance_km).toFixed(2)} km
                                {h.travel_time_minutes ? ` (~${h.travel_time_minutes} mins)` : ""}
                              </span>
                            )}
                            <span
                              className={`px-2 py-0.5 rounded-md ${
                                h.emergency_availability_status === "VERIFIED_AVAILABLE"
                                  ? "bg-rose-100 text-rose-800"
                                  : "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {h.emergency_availability_text}
                            </span>
                          </div>
                          <div className="flex flex-wrap gap-1 pt-0.5">
                            {(h.verified_emergency_facilities || []).slice(0, 4).map((fac: string) => (
                              <span key={fac} className="text-[10px] px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">
                                {fac}
                              </span>
                            ))}
                          </div>
                          <div className="pt-2 flex flex-wrap gap-2 text-xs">
                            <button
                              type="button"
                              onClick={() => setSelectedMapHospital(h)}
                              className="px-3 py-1.5 rounded-xl border border-slate-200 font-bold hover:bg-slate-50"
                            >
                              Show on Map
                            </button>
                            {h.emergency_phone || h.phone ? (
                              <a
                                href={`tel:${h.emergency_phone || h.phone}`}
                                className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold inline-flex items-center gap-1"
                              >
                                <PhoneCall className="w-3 h-3" /> {h.emergency_phone || h.phone}
                              </a>
                            ) : null}
                            <a
                              href={h.directions_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-3 py-1.5 rounded-xl border border-slate-200 font-bold inline-flex items-center gap-1"
                            >
                              <Navigation className="w-3 h-3 text-sky-600" /> Directions
                            </a>
                            {h.can_dispatch_in_app ? (
                              <button
                                type="button"
                                onClick={() => setRequestTargetHospital(h)}
                                className="px-4 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-black ml-auto"
                              >
                                Select Hospital &amp; Send Request
                              </button>
                            ) : (
                              <span className="text-[10px] text-amber-800 font-semibold self-center ml-auto">
                                In-app dispatch unavailable — call directly or 112
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </>
        )}
      </main>

      {/* Emergency Request Submission Modal */}
      {requestTargetHospital && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-xs">
          <form onSubmit={handleSubmitEmergency} className="bg-white rounded-3xl max-w-lg w-full p-6 shadow-2xl space-y-3 text-xs max-h-[92vh] overflow-y-auto">
            <div className="flex justify-between items-start border-b border-slate-100 pb-3">
              <div>
                <p className="text-[10px] font-black uppercase text-rose-700">Emergency Request Submission</p>
                <h3 className="text-base font-black text-slate-950">{requestTargetHospital.name}</h3>
                <p className="text-[11px] text-slate-500">Category: {selectedCategory?.name || "Medical Emergency"} · Location: {locationName}</p>
              </div>
              <button type="button" onClick={() => setRequestTargetHospital(null)} className="font-bold text-slate-500">Close</button>
            </div>

            <div className="rounded-xl bg-amber-50 border border-amber-200 p-2.5 text-[11px] font-semibold text-amber-950">
              Submitting notifies the hospital&apos;s emergency doctors &amp; front desk immediately, but does NOT confirm acceptance or dispatch an ambulance. Call 112 for critical life-threatening emergencies.
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="font-bold text-slate-700">
                Patient Name *
                <input
                  required
                  value={formState.patient_name}
                  onChange={(e) => setFormState({ ...formState, patient_name: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                />
              </label>
              <label className="font-bold text-slate-700">
                Callback Phone *
                <input
                  required
                  type="tel"
                  value={formState.patient_phone}
                  onChange={(e) => setFormState({ ...formState, patient_phone: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                />
              </label>
            </div>

            <label className="block font-bold text-slate-700">
              Emergency Description / Symptoms *
              <textarea
                required
                rows={3}
                value={formState.patient_symptoms}
                onChange={(e) => setFormState({ ...formState, patient_symptoms: e.target.value })}
                placeholder="Describe consciousness, breathing, pain, bleeding, or accident context..."
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
              />
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="font-bold text-slate-700">
                Medical History (Optional)
                <input
                  value={formState.medical_history}
                  onChange={(e) => setFormState({ ...formState, medical_history: e.target.value })}
                  placeholder="Diabetes, cardiac history..."
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                />
              </label>
              <label className="font-bold text-slate-700">
                Known Allergies (Optional)
                <input
                  value={formState.allergies}
                  onChange={(e) => setFormState({ ...formState, allergies: e.target.value })}
                  placeholder="Penicillin, contrast dye..."
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                />
              </label>
            </div>

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-2">
              <p className="font-bold text-slate-700 flex items-center gap-1"><FileUp className="w-3.5 h-3.5" /> Optional Medical Document Reference</p>
              <input
                type="file"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) {
                    setFormState((prev) => ({ ...prev, doc_name: file.name }));
                  }
                }}
                className="text-[11px]"
              />
              {formState.doc_name && (
                <input
                  value={formState.doc_note}
                  onChange={(e) => setFormState({ ...formState, doc_note: e.target.value })}
                  placeholder="Brief note about uploaded document..."
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-[11px]"
                />
              )}
            </div>

            <div className="flex gap-2 pt-2">
              <button type="button" onClick={() => setRequestTargetHospital(null)} className="flex-1 py-2.5 rounded-xl border border-slate-300 font-bold">
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="flex-1 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-black">
                {submitting ? "Sending Alert..." : "Confirm & Submit Emergency"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
