"use client";

import { Building2, Clock3, ExternalLink, ImageIcon, MapPin, Navigation, Phone, ShieldCheck, Star } from "lucide-react";
import { Hospital } from "@/types";
import { applyHospitalImageFallback, getHospitalPhotoUrl } from "@/lib/hospitalVisuals";

export default function HospitalDetails({ hospital }: { hospital: Hospital }) {
  const mapsUrl = hospital.google_maps_url || hospital.map_uri || `https://www.google.com/maps/dir/?api=1&destination=${hospital.latitude},${hospital.longitude}&travelmode=driving`;
  const facilities = hospital.facilities || [];
  const photoUrl = getHospitalPhotoUrl(hospital);

  return (
    <section className="overflow-hidden rounded-[2rem] border border-sky-100 bg-white shadow-[0_20px_70px_-38px_rgba(2,132,199,0.55)]">
      <div className="relative min-h-56 overflow-hidden bg-slate-950 p-6 text-white sm:p-8">
        <img
          src={photoUrl}
          alt={hospital.name}
          onError={(e) => applyHospitalImageFallback(e, hospital)}
          className="absolute inset-0 h-full w-full object-cover opacity-40"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-slate-950 via-slate-950/80 to-slate-900/35" />
        <div className="relative max-w-3xl">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold uppercase tracking-[0.15em] text-teal-200">
            {hospital.verified_by_mednexora !== false && <span className="inline-flex items-center gap-1 rounded-full border border-teal-300/30 bg-teal-300/10 px-2.5 py-1"><ShieldCheck className="h-3.5 w-3.5" /> Demo Directory Listing</span>}
            {hospital.emergency_available === true && <span className="rounded-full border border-rose-300/30 bg-rose-400/15 px-2.5 py-1 text-rose-100">Emergency Flag (Demo data)</span>}
          </div>
          <h1 className="mt-4 text-3xl font-black tracking-tight sm:text-4xl">{hospital.name}</h1>
          <p className="mt-3 flex max-w-2xl items-start gap-2 text-sm leading-relaxed text-slate-200"><MapPin className="mt-0.5 h-4 w-4 shrink-0 text-teal-300" />{hospital.address}, {hospital.city}</p>
          <div className="mt-5 flex flex-wrap gap-2 text-xs font-bold">
            {hospital.rating != null && <span className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 px-3 py-2 backdrop-blur"><Star className="h-3.5 w-3.5 fill-amber-300 text-amber-300" />{hospital.rating.toFixed(1)} / 5 (Demo data)</span>}
            {hospital.distance_km != null && <span className="rounded-xl bg-white/10 px-3 py-2 backdrop-blur">{hospital.distance_km.toFixed(1)} km away</span>}
            {hospital.travel_time_minutes != null && <span className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 px-3 py-2 backdrop-blur"><Clock3 className="h-3.5 w-3.5 text-teal-300" />~{hospital.travel_time_minutes} min travel</span>}
          </div>
        </div>
      </div>

      <div className="grid gap-6 p-6 sm:p-8 lg:grid-cols-[1.35fr_.85fr]">
        <div className="space-y-6">
          <div>
            <p className="text-xs font-black uppercase tracking-[0.14em] text-sky-700">Care capabilities</p>
            <h2 className="mt-1 text-xl font-extrabold text-slate-950">Verified departments & services</h2>
            <div className="mt-4 flex flex-wrap gap-2">
              {hospital.departments.length ? hospital.departments.map((department) => <span className="rounded-xl border border-sky-100 bg-sky-50 px-3 py-2 text-xs font-bold text-sky-900" key={`department-${department.id}`}>{department.name}</span>) : <p className="text-sm text-slate-500">Department information has not been verified yet.</p>}
            </div>
          </div>

          <div>
            <p className="text-xs font-black uppercase tracking-[0.14em] text-slate-500">On-site facilities</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {facilities.length ? facilities.map((facility, index) => {
                const label = typeof facility === "string" ? facility : facility.name;
                const id = typeof facility === "string" ? facility : facility.id;
                return <span className="rounded-xl bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700" key={`facility-${id}-${index}`}>{label}</span>;
              }) : <p className="text-sm text-slate-500">Facility information has not been published.</p>}
            </div>
          </div>
        </div>

        <aside className="rounded-2xl border border-slate-200 bg-slate-50 p-5">
          <div className="flex items-center gap-2"><div className="rounded-xl bg-sky-100 p-2 text-sky-700"><Building2 className="h-5 w-5" /></div><div><p className="text-sm font-extrabold text-slate-950">Visit & contact</p><p className="text-xs text-slate-500">Open the actual location in Google Maps</p></div></div>
          <a href={mapsUrl} target="_blank" rel="noopener noreferrer" className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-slate-950 px-4 py-3 text-sm font-bold text-white transition hover:bg-sky-800"><Navigation className="h-4 w-4 text-teal-300" />Get directions <ExternalLink className="h-3.5 w-3.5" /></a>
          {hospital.phone && <a href={`tel:${hospital.phone}`} className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-bold text-slate-800 hover:border-sky-300"><Phone className="h-4 w-4 text-sky-700" />{hospital.phone}</a>}
          <div className="mt-5 border-t border-slate-200 pt-4 text-xs leading-relaxed text-slate-500">
            <p><b className="text-slate-700">Hours:</b> {hospital.working_hours || "Confirm directly with the hospital"}</p>
            <p className="mt-2">Location, travel time and directions are based on the place coordinates you selected.</p>
            {(hospital.google_maps_photos_url || hospital.photo_search_url) && (
              <div className="mt-3 pt-3 border-t border-slate-200 space-y-1.5">
                <p className="flex items-center gap-1.5 font-semibold text-slate-700">
                  <ImageIcon className="h-3.5 w-3.5 text-sky-600" />
                  <span>Photo Asset{hospital.image_file_name ? `: ${hospital.image_file_name}` : ""}</span>
                </p>
                <div className="flex flex-wrap gap-2">
                  {hospital.google_maps_photos_url && (
                    <a
                      href={hospital.google_maps_photos_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-bold text-slate-700 hover:border-sky-400 hover:text-sky-700"
                    >
                      Maps Photos <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                  {hospital.photo_search_url && (
                    <a
                      href={hospital.photo_search_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-bold text-slate-700 hover:border-sky-400 hover:text-sky-700"
                    >
                      Photo Search <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            )}
          </div>
        </aside>
      </div>
    </section>
  );
}
