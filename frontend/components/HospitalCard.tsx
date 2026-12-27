"use client";

import React from "react";
import {
  Building2,
  Bed,
  Clock,
  MapPin,
  Navigation,
  Phone,
  Star,
  ShieldCheck,
  MapPinned,
  Compass,
} from "lucide-react";
import Link from "next/link";
import { Hospital } from "@/types";
import { applyHospitalImageFallback, getHospitalPhotoUrl } from "@/lib/hospitalVisuals";

interface HospitalCardProps {
  hospital: Hospital;
  highlightDepartment?: string | null;
  onShowOnMap?: (hospital: Hospital) => void;
  onBookHospital?: (hospital: Hospital) => void;
}

export default function HospitalCard({
  hospital,
  highlightDepartment,
  onShowOnMap,
  onBookHospital,
}: HospitalCardProps) {
  const hasRating = typeof hospital.rating === "number";
  const hasBeds = typeof hospital.total_beds === "number";
  const hasEmergencyStatus = hospital.emergency_available === true;
  const hasExactMapLocation = hospital.location_precision !== "directory_approximate";
  const distance =
    hospital.distance_km == null ? null : `${hospital.distance_km.toFixed(2)} km`;
  const travelTime = hospital.travel_time_minutes
    ? `~${hospital.travel_time_minutes} mins`
    : null;
  // Prefer the dataset-resolved hospital image supplied by the API, with a
  // unique per-hospital fallback so cards never share or break images.
  const photoUrl = getHospitalPhotoUrl(hospital);

  const mapsUrl =
    hospital.map_uri ||
    hospital.google_maps_url ||
    `https://www.google.com/maps/dir/?api=1&destination=${hospital.latitude},${hospital.longitude}&travelmode=driving`;

  const handleMapFocus = () => {
    if (onShowOnMap) {
      onShowOnMap(hospital);
      const mapEl = document.getElementById("live-map-explorer");
      if (mapEl) {
        mapEl.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }
  };

  return (
    <article className="bg-white rounded-2xl border border-slate-200/90 shadow-xs hover:-translate-y-1 hover:shadow-xl hover:shadow-sky-950/10 transition-all duration-300 flex flex-col overflow-hidden group">
      {/* Card Header Media */}
      <div className="relative h-48 w-full bg-slate-100 overflow-hidden">
        <img
          src={photoUrl}
          alt={hospital.name}
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
          onError={(e) => applyHospitalImageFallback(e, hospital)}
        />

        {hasRating && (
          <div
            className="absolute top-3 left-3 bg-white/95 backdrop-blur-md px-2.5 py-1 rounded-lg shadow-sm border border-slate-200/60 flex items-center gap-1.5 text-xs font-bold text-slate-800"
          >
            <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-500" />
            <span>{hospital.rating!.toFixed(2)}</span>
            <span className="text-[10px] text-slate-500 font-semibold">/ 5.0</span>
            {hospital.review_count != null && (
              <span className="text-[10px] text-slate-400 font-normal">
                ({hospital.review_count})
              </span>
            )}
          </div>
        )}

        {hasEmergencyStatus && (
          <div
            className="absolute top-3 right-3 bg-rose-600 text-white text-[10px] font-extrabold px-2.5 py-1 rounded-md shadow-sm tracking-wide"
          >
            24/7 EMERGENCY CARE
          </div>
        )}

        {distance && (
          <div className="absolute bottom-3 left-3 bg-slate-950/85 backdrop-blur-xs text-white text-xs font-semibold px-2.5 py-1 rounded-lg flex items-center gap-1.5 shadow-md">
            <Compass className="w-3.5 h-3.5 text-teal-300" />
            <span>{distance}</span>
            {travelTime && (
              <span className="text-teal-200 font-normal">({travelTime})</span>
            )}
          </div>
        )}
      </div>

      {/* Card Body Details */}
      <div className="p-5 flex-1 flex flex-col justify-between">
        <div>
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-bold text-base text-slate-900 leading-snug group-hover:text-sky-700 transition-colors">
              {hospital.name}
            </h3>
            {hospital.verified_by_mednexora && (
              <span
                className="inline-flex items-center gap-1 shrink-0 rounded-md bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-800 border border-emerald-200"
              >
                <ShieldCheck className="h-3 w-3" /> VERIFIED
              </span>
            )}
          </div>

          {(hospital.hospital_type || hospital.ownership_category) && (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {hospital.hospital_type && (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200/70">
                  {hospital.hospital_type}
                </span>
              )}
              {hospital.ownership_category && (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                  {hospital.ownership_category}
                </span>
              )}
            </div>
          )}

          <p className="mt-2 text-xs text-slate-600 flex items-start gap-1.5 leading-relaxed">
            <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
            <span>
              {hospital.address && !hospital.address.toLowerCase().includes("to be verified")
                ? hospital.address
                : `${hospital.area || hospital.city || "Medical District"}, ${hospital.city || ""}${hospital.state ? `, ${hospital.state}` : ""}`}
              {hospital.postal_code && !hospital.address?.includes(hospital.postal_code) && (
                <span className="font-semibold text-slate-700 ml-1">
                  — PIN: {hospital.postal_code}
                </span>
              )}
            </span>
          </p>

          {/* Contact Phone & Operating Hours */}
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-600">
            {hospital.phone && !hospital.phone.toLowerCase().includes("to be verified") && (
              <span className="inline-flex items-center gap-1 font-semibold text-slate-700">
                <Phone className="w-3 h-3 text-teal-600" />
                {hospital.phone}
              </span>
            )}
            {hospital.working_hours && !hospital.working_hours.toLowerCase().includes("to be verified") && (
              <span className="inline-flex items-center gap-1 font-medium text-slate-600">
                <Clock className="w-3 h-3 text-sky-600" />
                {hospital.working_hours}
              </span>
            )}
          </div>

          {/* Core On-Site Hospital Facilities */}
          {(hospital.icu_available || hospital.pharmacy_available || hospital.laboratory_available || hospital.ambulance_available) && (
            <div className="mt-2 flex flex-wrap gap-1">
              {hospital.icu_available && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200/70">ICU</span>}
              {hospital.ambulance_available && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200/70">Ambulance</span>}
              {hospital.pharmacy_available && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200/70">Pharmacy</span>}
              {hospital.laboratory_available && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200/70">Diagnostic Lab</span>}
              {hospital.blood_bank_available && <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-purple-50 text-purple-700 border border-purple-200/70">Blood Bank</span>}
            </div>
          )}

          {/* Assigned Health Issue & Hospital Treatment Highlight */}
          {hospital.matched_health_issue && hospital.matched_treatment && (
            <div className="mt-3 rounded-xl bg-teal-50/90 border border-teal-200/90 p-2.5 space-y-1">
              <p className="text-[10px] font-extrabold uppercase tracking-wider text-teal-800">
                Suggested care route: {hospital.matched_health_issue} {hospital.matched_department ? `(${hospital.matched_department})` : ""}
              </p>
              <p className="text-[11px] text-slate-700 leading-snug line-clamp-2">
                {hospital.matched_treatment}
              </p>
            </div>
          )}

          {/* Departments */}
          {hospital.departments && hospital.departments.length > 0 && (
            <div className="mt-3.5">
              <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                Key Departments
              </p>
              <div className="flex flex-wrap gap-1.5">
                {[...hospital.departments]
                  .sort((a, b) => {
                    const target = (hospital.matched_department || highlightDepartment || "").toLowerCase();
                    if (!target) return 0;
                    const aMatch = a.name.toLowerCase().includes(target) || target.includes(a.name.toLowerCase());
                    const bMatch = b.name.toLowerCase().includes(target) || target.includes(b.name.toLowerCase());
                    return Number(bMatch) - Number(aMatch);
                  })
                  .slice(0, 3)
                  .map((department) => {
                  const highlighted =
                    Boolean(hospital.matched_department || highlightDepartment) &&
                    (department.name
                      .toLowerCase()
                      .includes((hospital.matched_department || highlightDepartment || "").toLowerCase()) ||
                      (hospital.matched_department || highlightDepartment || "")
                        .toLowerCase()
                        .includes(department.name.toLowerCase()));
                  return (
                    <span
                      key={department.id}
                      className={`text-xs px-2.5 py-1 rounded-md font-medium ${
                        highlighted
                          ? "bg-teal-100 text-teal-900 ring-1 ring-teal-500/40 font-bold"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {department.name}
                    </span>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between gap-2 flex-wrap">
          <span
            className="text-xs text-slate-500 flex items-center gap-1 font-medium"
          >
            <Bed className="w-3.5 h-3.5 text-slate-400" />
            {hasBeds ? `${hospital.total_beds} Beds` : "OPD & Care Active"}
          </span>

          <div className="flex items-center gap-1.5">
            {/* Show on Map trigger */}
            {onShowOnMap && hasExactMapLocation && (
              <button
                type="button"
                onClick={handleMapFocus}
                title="Center on interactive map"
                className="px-2.5 py-2 rounded-xl border border-sky-200 bg-sky-50 text-sky-700 hover:bg-sky-100 text-xs font-bold transition-all flex items-center gap-1"
              >
                <MapPinned className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Map</span>
              </button>
            )}

            {/* Google Maps Route */}
            <a
              href={mapsUrl}
              target="_blank"
              rel="noopener noreferrer"
              title="Open directions in Google Maps"
              className="px-2.5 py-2 rounded-xl border border-slate-200 bg-white hover:border-slate-300 text-slate-700 text-xs font-bold transition-all flex items-center gap-1"
            >
              <Navigation className="w-3.5 h-3.5 text-teal-600" />
              <span>Route</span>
            </a>

            {/* Direct Phone if available */}
            {hospital.phone && hospital.phone !== "To be verified" && (
              <a
                href={`tel:${hospital.phone}`}
                className="p-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold transition-all"
                title={`Call ${hospital.phone}`}
              >
                <Phone className="w-3.5 h-3.5" />
              </a>
            )}

            {/* Book Appointment Button — active for ALL hospitals */}
            {onBookHospital ? (
              <button
                type="button"
                onClick={() => onBookHospital(hospital)}
                className="px-3.5 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-extrabold tracking-wide transition-all shadow-sm"
              >
                BOOK
              </button>
            ) : (
              <Link
                href={`/patient/hospitals/${hospital.id}${
                  highlightDepartment
                    ? `?department=${encodeURIComponent(highlightDepartment)}`
                    : ""
                }`}
                className="px-3.5 py-2 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-extrabold tracking-wide transition-all shadow-sm"
              >
                BOOK
              </Link>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}
