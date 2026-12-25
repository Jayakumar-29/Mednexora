"use client";

import React, { useMemo, useRef, useState } from "react";
import {
  FileText,
  Stethoscope,
  ChevronLeft,
  ChevronRight,
  Pill,
  ArrowRight,
  Calendar,
} from "lucide-react";
import { Appointment, PatientProfile } from "@/types";
import PrescriptionModal from "@/components/PrescriptionModal";

interface DigitalPrescriptionsListProps {
  appointments: Appointment[];
  patient?: PatientProfile | null;
}

function parseRxTimestamp(apt: Appointment, rxData: any): number {
  const candidate =
    rxData?.issued_at ||
    rxData?.digital_timestamp ||
    apt.scheduled_at;
  if (candidate) {
    const t = new Date(candidate).getTime();
    if (!Number.isNaN(t)) return t;
  }
  return apt.id * 1000;
}

export default function DigitalPrescriptionsList({
  appointments,
  patient,
}: DigitalPrescriptionsListProps) {
  const [selectedPrescriptionApt, setSelectedPrescriptionApt] =
    useState<Appointment | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);

  // Strictly newest-first: Latest Rx on the far LEFT, older prescriptions sequentially to the RIGHT
  const orderedPrescriptions = useMemo(() => {
    const filtered = appointments.filter(
      (a) =>
        a.prescription ||
        a.status === "COMPLETED" ||
        a.status === "IN_CONSULTATION"
    );

    return filtered
      .map((apt) => {
        let rxData: any = null;
        if (apt.prescription) {
          try {
            rxData =
              typeof apt.prescription === "string"
                ? JSON.parse(apt.prescription)
                : apt.prescription;
          } catch {
            rxData = null;
          }
        }
        return {
          apt,
          rxData,
          sortTime: parseRxTimestamp(apt, rxData),
        };
      })
      .sort((a, b) => {
        if (b.sortTime !== a.sortTime) return b.sortTime - a.sortTime;
        return b.apt.id - a.apt.id;
      });
  }, [appointments]);

  const scrollTrack = (direction: "left" | "right") => {
    const el = trackRef.current;
    if (!el) return;
    el.scrollBy({
      left: direction === "left" ? -260 : 260,
      behavior: "smooth",
    });
  };

  return (
    <section className="rounded-2xl border border-sky-100 bg-white p-4 sm:p-5 shadow-md shadow-sky-950/5 relative overflow-hidden">
      {/* Compact Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="p-1 rounded-md bg-teal-100 text-teal-800">
              <FileText className="w-3.5 h-3.5" />
            </span>
            <h2 className="text-sm sm:text-base font-black text-slate-900">
              Digital Prescriptions (e-Rx)
            </h2>
            <span className="px-2 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-[10px] font-bold">
              {orderedPrescriptions.length}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5 flex items-center gap-1 flex-wrap">
            <span className="font-bold text-teal-700">Newest (Left)</span>
            <ArrowRight className="w-3 h-3 text-slate-400" />
            <span>Older (Right) · Click a box for full sheet</span>
          </p>
        </div>

        {orderedPrescriptions.length > 1 && (
          <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 p-0.5">
            <button
              type="button"
              onClick={() => scrollTrack("left")}
              title="Newest prescriptions (Left)"
              className="rounded p-1 text-slate-700 hover:bg-white transition"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => scrollTrack("right")}
              title="Older prescriptions (Right)"
              className="rounded p-1 text-slate-700 hover:bg-white transition"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Horizontal Sequential Medium-Small Clickable Boxes */}
      <div className="mt-3.5">
        {orderedPrescriptions.length > 0 ? (
          <div
            ref={trackRef}
            className="flex flex-row gap-3 overflow-x-auto pb-1.5 snap-x snap-mandatory scroll-smooth"
          >
            {orderedPrescriptions.map(({ apt, rxData }, index) => {
              const isLatest = index === 0;
              const diagnosis =
                rxData?.diagnosis ||
                apt.diagnosis ||
                apt.symptoms ||
                apt.department ||
                "Clinical Consultation";
              const doctorName =
                rxData?.doctor || apt.doctor_name || "Doctor";
              const rxCode =
                rxData?.prescription_id ||
                rxData?.prescription_code ||
                `RX-${apt.id.toString().padStart(4, "0")}`;
              const dateDisplay =
                rxData?.date ||
                new Date(apt.scheduled_at).toLocaleDateString([], {
                  month: "short",
                  day: "numeric",
                  year: "numeric",
                });
              const medCount = Array.isArray(rxData?.medications)
                ? rxData.medications.length
                : 2;

              return (
                <button
                  key={apt.id}
                  type="button"
                  onClick={() => setSelectedPrescriptionApt(apt)}
                  className={`group w-[200px] sm:w-[220px] shrink-0 snap-start text-left rounded-xl border p-3 transition-all cursor-pointer flex flex-col justify-between gap-2 ${
                    isLatest
                      ? "border-teal-400 bg-gradient-to-br from-teal-50/80 via-white to-white ring-1 ring-teal-500/20 shadow-sm hover:shadow-md"
                      : "border-slate-200 bg-slate-50/70 hover:bg-white hover:border-teal-300 hover:shadow-sm"
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between gap-1">
                      <span
                        className={`text-[9px] font-black uppercase tracking-wider px-1.5 py-0.5 rounded-full ${
                          isLatest
                            ? "bg-teal-600 text-white"
                            : "bg-slate-200 text-slate-700"
                        }`}
                      >
                        {isLatest ? "Latest" : `#${index + 1}`}
                      </span>
                      <span className="font-mono text-[10px] font-bold text-teal-800 truncate">
                        {rxCode}
                      </span>
                    </div>

                    <h3 className="text-xs font-extrabold text-slate-900 line-clamp-2 leading-snug group-hover:text-teal-800">
                      {diagnosis}
                    </h3>
                  </div>

                  <div className="space-y-1 pt-1.5 border-t border-slate-200/70 text-[10px] text-slate-600">
                    <div className="flex items-center gap-1 truncate font-semibold">
                      <Stethoscope className="w-3 h-3 text-teal-600 shrink-0" />
                      <span className="truncate">{doctorName}</span>
                    </div>
                    <div className="flex items-center justify-between text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="w-2.5 h-2.5" />
                        {dateDisplay}
                      </span>
                      <span className="inline-flex items-center gap-0.5 font-bold text-teal-700">
                        <Pill className="w-2.5 h-2.5" />
                        {medCount}
                      </span>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="rounded-xl bg-slate-50 p-4 text-center border border-slate-200 text-xs text-slate-500">
            No digital prescriptions yet. Issued prescriptions appear side-by-side here.
          </div>
        )}
      </div>

      {/* Full Prescription Details & 1-Page Print Modal */}
      {selectedPrescriptionApt && (
        <PrescriptionModal
          appointment={selectedPrescriptionApt}
          patient={patient || null}
          onClose={() => setSelectedPrescriptionApt(null)}
        />
      )}
    </section>
  );
}
