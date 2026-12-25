"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Activity,
  User,
  Calendar,
  Clock,
  FileText,
  MessageSquare,
  Sparkles,
  PhoneCall,
  Search,
  Building2,
  Stethoscope,
  RefreshCw,
  ShieldCheck,
  ChevronRight,
  HeartPulse,
  Droplet,
  MapPin,
  Ticket,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import PatientProfileCard from "@/components/PatientProfileCard";
import WaitingTimePredictionBar from "@/components/WaitingTimePredictionBar";
import MyAppointments from "@/components/MyAppointments";
import DigitalPrescriptionsList from "@/components/DigitalPrescriptionsList";
import PrescriptionConverter from "@/components/PrescriptionConverter";
import FeedbackAnalysisSection from "@/components/FeedbackAnalysisSection";
import LocationPermission from "@/components/LocationPermission";
import AICareAssistant from "@/components/AICareAssistant";
import FloatingHelpDesk from "@/components/FloatingHelpDesk";
import { AuthResponse, PatientProfile, Appointment } from "@/types";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser, getStoredLocation, setStoredLocation } from "@/lib/auth";

function PatientDashboardContent() {
  const router = useRouter();

  // Auth & Profile state
  const [user, setUser] = useState<AuthResponse | null>(null);
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [locationName, setLocationName] = useState<string>("Loading location...");
  const [showLocationModal, setShowLocationModal] = useState<boolean>(false);

  // Appointments & Telemetry state
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [activeAppointment, setActiveAppointment] = useState<Appointment | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshTrigger, setRefreshTrigger] = useState<number>(0);

  // Active sub-navigation tab in dashboard
  const [activeSection, setActiveSection] = useState<"ALL" | "INFO" | "CONVERTER" | "WAITING_TIME" | "APPOINTMENTS" | "PRESCRIPTIONS" | "FEEDBACK">("ALL");

  useEffect(() => {
    const token = getStoredToken();
    const storedUser = getStoredUser();

    if (!token || !storedUser || storedUser.role !== "patient") {
      router.push("/login");
      return;
    }

    setUser(storedUser);

    const cachedLoc = getStoredLocation();
    if (cachedLoc) {
      setLocationName(cachedLoc.name);
    }

    // Load profile
    api.getPatientProfile()
      .then((p) => {
        setProfile(p);
        if (p.location) {
          setLocationName(p.location);
        }
      })
      .catch((err) => console.warn("Profile fetch notice:", err));

    loadAppointments();
  }, [router, refreshTrigger]);

  // Handle URL hash navigation & prevent unintentional scroll to bottom
  useEffect(() => {
    if (typeof window !== "undefined") {
      const hash = window.location.hash.replace("#", "").toLowerCase();
      if (hash) {
        const validTabs: Record<string, "INFO" | "CONVERTER" | "WAITING_TIME" | "APPOINTMENTS" | "PRESCRIPTIONS" | "FEEDBACK"> = {
          info: "INFO",
          converter: "CONVERTER",
          waiting_time: "WAITING_TIME",
          appointments: "APPOINTMENTS",
          prescriptions: "PRESCRIPTIONS",
          feedback: "FEEDBACK",
        };
        if (validTabs[hash]) {
          setActiveSection(validTabs[hash]);
          setTimeout(() => {
            const el = document.getElementById(hash);
            if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
          }, 150);
          return;
        }
      }
      // Guarantee viewport begins strictly at the top of the dashboard
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, []);

  const loadAppointments = async () => {
    setLoading(true);
    try {
      const list = await api.getMyAppointments();
      const aptList = list || [];
      setAppointments(aptList);

      // Identify active upcoming appointment for live queue telemetry
      const active = aptList.find(
        (a) => a.status === "WAITING" || a.status === "IN_CONSULTATION" || a.status === "CONFIRMED"
      );
      setActiveAppointment(active || null);
    } catch (err) {
      console.warn("Failed to synchronize appointments:", err);
    } finally {
      setLoading(false);
    }
  };

  const handleLocationConfirmed = (name: string, lat: number, lon: number) => {
    setLocationName(name);
    setStoredLocation({ latitude: lat, longitude: lon, name });
    setShowLocationModal(false);
    if (profile) {
      api.updatePatientProfile({ location: name, latitude: lat, longitude: lon })
        .then((up) => setProfile(up))
        .catch(() => {});
    }
  };

  const completedAppointments = appointments.filter((a) => a.status === "COMPLETED");

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar
        user={user}
        currentLocation={locationName}
        onOpenLocationModal={() => setShowLocationModal(true)}
        showEmergencyShortcut={true}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
        {/* Top Care Hub Navigation Bar */}
        <section className="bg-white rounded-3xl border border-slate-200 p-4 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-sky-600 to-teal-500 text-white flex items-center justify-center font-black text-xl shadow-md shadow-teal-500/20 shrink-0">
              <Activity className="w-6 h-6 stroke-[2.5]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-black uppercase tracking-wider text-teal-700 bg-teal-50 px-2.5 py-0.5 rounded-full border border-teal-200">
                  PATIENT CARE HUB
                </span>
                <span className="text-xs text-slate-400 font-semibold hidden sm:inline">
                  Coimbatore Medical Region
                </span>
              </div>
              <h1 className="text-xl sm:text-2xl font-black text-slate-900 mt-0.5">
                Patient Care Dashboard
              </h1>
            </div>
          </div>

          {/* Quick Portal Switcher Pills */}
          <div className="flex items-center gap-2 flex-wrap">
            <Link
              href="/patient"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs transition-all hover:scale-102"
            >
              <Search className="w-3.5 h-3.5 text-sky-600" />
              <span>Hospital Booking & Search</span>
            </Link>

            <Link
              href="/emergency"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-bold text-xs transition-all"
            >
              <PhoneCall className="w-3.5 h-3.5 text-rose-600 animate-pulse" />
              <span>Emergency 108</span>
            </Link>
          </div>
        </section>

        {/* Section Navigation Tabs (Anchor Links) */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
          {[
            { id: "ALL", label: "Overview", icon: Activity },
            { id: "INFO", label: "Patient Information", icon: User },
            { id: "APPOINTMENTS", label: "Appointments Queue", icon: Calendar },
            { id: "WAITING_TIME", label: "Waiting TimeTrix", icon: Clock },
            { id: "CONVERTER", label: "NexoraLens AI™ (Rx Matrix)", icon: Sparkles },
            { id: "PRESCRIPTIONS", label: "Digital Prescriptions", icon: FileText },
            { id: "FEEDBACK", label: "Consultation Feedback", icon: MessageSquare },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeSection === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setActiveSection(tab.id as any);
                  if (tab.id !== "ALL") {
                    const el = document.getElementById(tab.id.toLowerCase());
                    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
                  } else {
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }
                }}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-2xl text-xs font-bold whitespace-nowrap transition-all border ${
                  isActive
                    ? "bg-slate-900 text-white border-slate-900 shadow-md shadow-slate-900/15"
                    : "bg-white text-slate-700 border-slate-200 hover:border-slate-300 hover:bg-slate-50"
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? "text-teal-400" : "text-slate-500"}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* PILLAR 1: Patient Overall Information Card */}
        <div id="info" className="scroll-mt-24">
          <PatientProfileCard
            profile={profile}
            user={user}
            currentLocation={locationName}
            onProfileUpdated={(updated) => setProfile(updated)}
          />
        </div>

        {/* PILLAR 2: Patient Appointments & Queue Dashboard */}
        <div id="appointments" className="scroll-mt-24">
          <MyAppointments
            compact={false}
            patient={profile}
            refreshTrigger={refreshTrigger}
            onFeedbackSubmitted={() => setRefreshTrigger((prev) => prev + 1)}
          />
        </div>

        {/* PILLAR 3: Dynamic Waiting Time Prediction Bar (placed below Patient Care & Queue Dashboard) */}
        <div id="waiting_time" className="scroll-mt-24">
          <WaitingTimePredictionBar
            activeAppointment={activeAppointment}
            city={locationName}
            onRefresh={loadAppointments}
            onBookClick={() => router.push("/patient#hospital-booking-section")}
          />
        </div>

        {/* PILLAR 4: AI Paper-to-Digital Prescription Converter (Camera & File Manager) */}
        <div id="converter" className="scroll-mt-24">
          <PrescriptionConverter
            patient={profile}
            onSavedToPrescriptions={() => {
              setRefreshTrigger((prev) => prev + 1);
              const rxEl = document.getElementById("prescriptions");
              if (rxEl) rxEl.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          />
        </div>

        {/* PILLAR 5: Digital Prescriptions Hub */}
        <div id="prescriptions" className="scroll-mt-24">
          <DigitalPrescriptionsList
            appointments={appointments}
            patient={profile}
          />
        </div>

        {/* PILLAR 6: Feedback Analysis & Sentiment Overview */}
        <div id="feedback" className="scroll-mt-24">
          <FeedbackAnalysisSection
            completedAppointments={completedAppointments}
            onFeedbackSubmitted={() => setRefreshTrigger((prev) => prev + 1)}
          />
        </div>

        {/* Integrated AI Care Assistant & Floating Help Desk */}
        <AICareAssistant
          currentLocation={locationName}
          onSearchSymptom={(sym) => router.push(`/patient?search=${encodeURIComponent(sym)}`)}
        />
        <FloatingHelpDesk />
      </main>

      {/* Location Modal */}
      {showLocationModal && (
        <LocationPermission
          onLocationConfirmed={handleLocationConfirmed}
          isModal={true}
          onClose={() => setShowLocationModal(false)}
        />
      )}
    </div>
  );
}

export default function PatientDashboardPage() {
  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-400 text-xs font-semibold">Loading Patient Dashboard...</div>}>
      <PatientDashboardContent />
    </Suspense>
  );
}
