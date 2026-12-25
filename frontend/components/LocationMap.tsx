"use client";

import React from "react";
import {
  ExternalLink,
  MapPinned,
  Navigation,
  Building2,
  Phone,
  Bed,
  ShieldCheck,
  RotateCcw,
  Compass,
} from "lucide-react";
import Link from "next/link";
import { Hospital } from "@/types";
import { applyHospitalImageFallback, getHospitalPhotoUrl } from "@/lib/hospitalVisuals";

interface LocationMapProps {
  latitude: number;
  longitude: number;
  locationName: string;
  specialty?: string | null;
  hospitals?: Hospital[];
  selectedHospital?: Hospital | null;
  onSelectHospital?: (hospital: Hospital | null) => void;
}

export default function LocationMap({
  latitude,
  longitude,
  locationName,
  specialty,
  hospitals = [],
  selectedHospital = null,
  onSelectHospital,
}: LocationMapProps) {
  const mappableHospitals = hospitals.filter(
    (hospital) => hospital.location_precision !== "directory_approximate"
  );
  // If a hospital is selected, center the map on that hospital's exact coordinates.
  // Otherwise, center on the patient's resolved location.
  const activeLat = selectedHospital?.latitude ?? latitude;
  const activeLon = selectedHospital?.longitude ?? longitude;
  const mapSpan = selectedHospital ? 0.012 : 0.028;
  const bbox = [
    activeLon - mapSpan,
    activeLat - mapSpan,
    activeLon + mapSpan,
    activeLat + mapSpan,
  ].map((value) => value.toFixed(6)).join(",");

  const targetQuery = selectedHospital
    ? `${selectedHospital.name}, ${selectedHospital.address}`
    : specialty
    ? `${specialty} hospitals near ${latitude},${longitude}`
    : `hospitals near ${latitude},${longitude}`;

  // OpenStreetMap's embed is a real draggable/zoomable map.  Pinning it by
  // provider coordinates avoids the ambiguous text-search map used before.
  const embedUrl = `https://www.openstreetmap.org/export/embed.html?bbox=${encodeURIComponent(bbox)}&layer=mapnik&marker=${encodeURIComponent(`${activeLat},${activeLon}`)}`;

  const externalMapUrl = selectedHospital
    ? selectedHospital.map_uri ||
      selectedHospital.google_maps_url ||
      `https://www.google.com/maps/dir/?api=1&origin=${latitude},${longitude}&destination=${selectedHospital.latitude},${selectedHospital.longitude}&travelmode=driving`
    : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(targetQuery)}`;

  return (
    <section
      id="live-map-explorer"
      className="overflow-hidden rounded-3xl border border-sky-200/80 bg-white shadow-xl shadow-sky-950/5 transition-all"
    >
      {/* Map Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-sky-100 bg-gradient-to-r from-sky-50 via-white to-teal-50 px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-slate-950 p-2 text-teal-300 shadow-lg shadow-slate-950/20">
            <MapPinned className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-black uppercase tracking-wider text-sky-700">
                Interactive Live Map Explorer
              </span>
              {selectedHospital && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800 border border-teal-300">
                  Focused on {selectedHospital.name}
                </span>
              )}
            </div>
            <p className="mt-0.5 text-sm font-bold text-slate-900">
              {selectedHospital
                ? `${selectedHospital.name} — ${selectedHospital.area || selectedHospital.city}`
                : `Medical Centers around ${locationName}`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {selectedHospital && onSelectHospital && (
            <button
              type="button"
              onClick={() => onSelectHospital(null)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 transition hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5 text-slate-500" /> Reset to My Location
            </button>
          )}

          <a
            href={externalMapUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-xl bg-slate-950 px-3.5 py-2 text-xs font-bold text-white transition hover:bg-sky-800 shadow-md"
          >
            <Navigation className="h-3.5 w-3.5 text-teal-300" />
            <span>{selectedHospital ? "Directions in Google Maps" : "Open in Google Maps"}</span>
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      </div>

      {/* Selected Hospital Highlight Card on Map */}
      {selectedHospital && (
        <div className="bg-gradient-to-r from-teal-900 via-sky-900 to-slate-900 text-white p-4 px-5 border-b border-teal-700/50 flex flex-col md:flex-row items-start md:items-center justify-between gap-4 animate-in fade-in duration-200">
          <div className="flex items-start gap-3.5">
            <img
              src={getHospitalPhotoUrl(selectedHospital)}
              alt={selectedHospital.name}
              onError={(e) => applyHospitalImageFallback(e, selectedHospital)}
              className="w-16 h-16 rounded-xl object-cover border border-white/20 shrink-0 bg-slate-800"
            />
            <div className="space-y-1">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-teal-300" />
              <h3 className="text-base font-bold text-white">
                {selectedHospital.name}
              </h3>
              {selectedHospital.emergency_available && (
                <span className="px-2 py-0.5 rounded text-[10px] font-extrabold bg-rose-600 text-white">
                  EMERGENCY (DEMO DATA)
                </span>
              )}
            </div>
            <p className="text-xs text-sky-100 flex items-center gap-1.5 font-medium">
              <span>{selectedHospital.address}</span>
              {selectedHospital.postal_code && (
                <span className="px-1.5 py-0.5 rounded bg-white/10 text-teal-300 font-bold">
                  PIN: {selectedHospital.postal_code}
                </span>
              )}
            </p>
            <div className="flex items-center gap-3 text-xs text-teal-200/90 pt-0.5">
              {selectedHospital.distance_km != null && (
                <span className="flex items-center gap-1 font-bold text-teal-300">
                  <Compass className="w-3.5 h-3.5" />
                  {selectedHospital.distance_km.toFixed(2)} km away
                  {selectedHospital.travel_time_minutes && ` (~${selectedHospital.travel_time_minutes} mins)`}
                </span>
              )}
              {selectedHospital.total_beds && (
                <span className="flex items-center gap-1">
                  <Bed className="w-3.5 h-3.5" /> {selectedHospital.total_beds} Beds (Demo)
                </span>
              )}
              {selectedHospital.phone && (
                <span className="flex items-center gap-1">
                  <Phone className="w-3.5 h-3.5" /> {selectedHospital.phone}
                </span>
              )}
            </div>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <a
              href={externalMapUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3.5 py-2 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 text-xs font-bold transition flex items-center gap-1.5 shadow-md"
            >
              <Navigation className="w-3.5 h-3.5" /> Route
            </a>
            {selectedHospital.appointment_enabled && typeof selectedHospital.id === "number" ? (
              <Link
                href={`/patient/hospitals/${selectedHospital.id}`}
                className="px-4 py-2 rounded-xl bg-white hover:bg-slate-100 text-slate-900 text-xs font-bold transition shadow-md"
              >
                Book Appointment
              </Link>
            ) : (
              <span className="px-4 py-2 rounded-xl bg-white/10 text-white text-xs font-bold">
                Live directory result
              </span>
            )}
          </div>
        </div>
      )}

      {/* Embed Iframe */}
      <div className="relative w-full h-80 sm:h-96 bg-slate-100">
        <iframe
          key={`${activeLat}-${activeLon}-${selectedHospital?.id ?? "patient"}`}
          title={`Interactive map centered on ${targetQuery}`}
          src={embedUrl}
          className="w-full h-full border-0"
          loading="lazy"
          referrerPolicy="no-referrer-when-downgrade"
        />
      </div>

      {/* Nearby Hospital Quick Pins Selector Bar */}
      {mappableHospitals.length > 0 && (
        <div className="p-3.5 bg-slate-50 border-t border-slate-200/80 flex items-center gap-2 overflow-x-auto scrollbar-none">
          <span className="text-xs font-bold text-slate-500 uppercase tracking-wider shrink-0 mr-1 flex items-center gap-1">
            <Building2 className="w-3.5 h-3.5" /> Tap to view on map:
          </span>
          {mappableHospitals.slice(0, 8).map((hospital) => {
            const isSelected = selectedHospital?.id === hospital.id;
            return (
              <button
                key={hospital.id}
                type="button"
                onClick={() => onSelectHospital?.(hospital)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all shrink-0 flex items-center gap-1.5 border shadow-2xs ${
                  isSelected
                    ? "bg-teal-600 text-white border-teal-700 shadow-md scale-105"
                    : "bg-white text-slate-700 border-slate-200 hover:border-teal-400 hover:bg-sky-50"
                }`}
              >
                <MapPinned className={`w-3.5 h-3.5 ${isSelected ? "text-teal-200" : "text-sky-600"}`} />
                <span className="max-w-[160px] truncate">{hospital.name}</span>
                {hospital.distance_km != null && (
                  <span className={`text-[10px] ${isSelected ? "text-teal-200" : "text-slate-400"}`}>
                    {hospital.distance_km.toFixed(1)}km
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
