"use client";

import React, { useState, useEffect, useRef, useCallback, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Search,
  Sparkles,
  MapPin,
  Building2,
  Stethoscope,
  Filter,
  ArrowRight,
  Loader2,
  RefreshCw,
  AlertCircle,
  HelpCircle,
  Brain,
  SlidersHorizontal,
  AlertTriangle,
  PhoneCall,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  ShieldAlert,
  FileText,
  Activity,
  CheckCircle2,
  Calendar,
  Clock,
  Info,
  Compass,
  LayoutDashboard,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import HospitalCard from "@/components/HospitalCard";
import LocationPermission from "@/components/LocationPermission";
import MyAppointments from "@/components/MyAppointments";
import LocationMap from "@/components/LocationMap";
import AICareAssistant from "@/components/AICareAssistant";
import FloatingHelpDesk from "@/components/FloatingHelpDesk";
import PatientProfileCard from "@/components/PatientProfileCard";
import HospitalBookingSection from "@/components/HospitalBookingSection";
import { Hospital, AuthResponse, PatientProfile, Appointment } from "@/types";
import { api } from "@/services/api";
import { getStoredToken, getStoredUser, getStoredLocation, setStoredLocation } from "@/lib/auth";

// Quick symptom search suggestions
const QUICK_SYMPTOMS = [
  "Fever & Body Ache",
  "Severe Chest Pain",
  "Stomach Pain & Acidity",
  "Skin Rash & Itching",
  "Bone Joint & Knee Pain",
  "Pregnancy Consultation",
  "Redness in Eye & Blur",
  "Child Vaccination",
];

function PatientDashboardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const forceSetupLocation = searchParams.get("setup_location") === "true";

  // Auth state
  const [user, setUser] = useState<AuthResponse | null>(null);
  const [profile, setProfile] = useState<PatientProfile | null>(null);

  // Location state
  const [locationName, setLocationName] = useState<string>("Loading location...");
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [showLocationModal, setShowLocationModal] = useState<boolean>(false);
  const [needsLocationSetup, setNeedsLocationSetup] = useState<boolean>(false);

  // Search & Hospital state
  const [searchQuery, setSearchQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [hospitals, setHospitals] = useState<Hospital[]>([]);
  const [discoveryNotice, setDiscoveryNotice] = useState<string | null>(null);
  const [hospitalError, setHospitalError] = useState<string | null>(null);
  const [detectedSpecialty, setDetectedSpecialty] = useState<string | null>(null);
  const [aiExplanation, setAiExplanation] = useState<string | null>(null);
  const [filterEmergencyOnly, setFilterEmergencyOnly] = useState(false);
  const [radiusKm, setRadiusKm] = useState(10);
  const [selectedHospital, setSelectedHospital] = useState<Hospital | null>(null);
  const [bookingHospital, setBookingHospital] = useState<Hospital | null>(null);
  const [appointmentsRefreshTrigger, setAppointmentsRefreshTrigger] = useState(0);
  const [doctorsRefreshTrigger, setDoctorsRefreshTrigger] = useState(0);
  const [activeAppointment, setActiveAppointment] = useState<Appointment | null>(null);

  const fetchActiveAppointment = async () => {
    try {
      const list = await api.getMyAppointments();
      const active = (list || []).find(
        (a) => a.status === "WAITING" || a.status === "IN_CONSULTATION" || a.status === "CONFIRMED"
      );
      setActiveAppointment(active || null);
    } catch {
      setActiveAppointment(null);
    }
  };

  useEffect(() => {
    if (user) {
      fetchActiveAppointment();
    }
  }, [user, appointmentsRefreshTrigger]);

  const handleSelectHospitalForBooking = async (hospital: Hospital) => {
    let targetHospital = hospital;
    if (typeof hospital.id !== "number" || hospital.source !== "mednexora") {
      try {
        targetHospital = await api.ensureBookableHospital(hospital);
      } catch {
        targetHospital = hospital;
      }
    }
    setHospitals((prev) => {
      const exists = prev.some((h) => String(h.id) === String(targetHospital.id));
      return exists ? prev.map((h) => (String(h.id) === String(targetHospital.id) ? targetHospital : h)) : [targetHospital, ...prev];
    });
    setBookingHospital(targetHospital);
    const bookingEl = document.getElementById("hospital-booking-section");
    if (bookingEl) {
      bookingEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const handleAppointmentBooked = () => {
    setAppointmentsRefreshTrigger((prev) => prev + 1);
  };

  // Rich Clinical Breakdown grounded in the 433 Health Issues Excel Knowledge Base & Trained ML Engine
  const [matchedCondition, setMatchedCondition] = useState<string | null>(null);
  const [matchedIssueNo, setMatchedIssueNo] = useState<number | null>(null);
  const [matchedCategory, setMatchedCategory] = useState<string | null>(null);
  const [matchedUrgency, setMatchedUrgency] = useState<string | null>(null);
  const [searchLatencyMs, setSearchLatencyMs] = useState<number | null>(null);
  const [possibleCauses, setPossibleCauses] = useState<string | null>(null);
  const [generalManagement, setGeneralManagement] = useState<string | null>(null);
  const [whenToSeekCare, setWhenToSeekCare] = useState<string | null>(null);
  const [safetyNote, setSafetyNote] = useState<string | null>(null);
  const [suggestedTreatments, setSuggestedTreatments] = useState<string[]>([]);
  const [relatedIssues, setRelatedIssues] = useState<Array<{ issue_no: number; health_issue: string; category: string; department: string; urgency: string }>>([]);
  const [isEmergencyResult, setIsEmergencyResult] = useState<boolean>(false);
  const [followUpQuestion, setFollowUpQuestion] = useState<string | null>(null);
  const [crisisAlert, setCrisisAlert] = useState<boolean>(false);
  const [crisisHelpline, setCrisisHelpline] = useState<string | null>(null);

  // Voice Assistant State
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const recognitionRef = useRef<any>(null);

  // Auth & location check. Never substitute an unrelated city for a patient's
  // location: discovery must use GPS, a saved coordinate, or a geocoded address.
  const loadDefaultHospitals = useCallback(async (lat?: number, lon?: number, selectedRadiusKm = radiusKm) => {
    setLoadingInitial(true);
    setSelectedHospital(null);
    try {
      if (lat == null || lon == null) throw new Error("A patient location is required to find nearby hospitals.");
      const result = await api.discoverHospitals(lat, lon, selectedRadiusKm * 1000);
      setHospitals(result.hospitals);
      setDiscoveryNotice(result.notice || null);
      setHospitalError(null);
    } catch (err: any) {
      console.error("Failed to load hospitals:", err);
      setHospitals([]);
      setDiscoveryNotice(null);
      setHospitalError(err.message || "Live hospital discovery is currently unavailable.");
    } finally {
      setLoadingInitial(false);
    }
  }, [radiusKm]);

  useEffect(() => {
    const token = getStoredToken();
    const storedUser = getStoredUser();

    if (!token || !storedUser || storedUser.role !== "patient") {
      router.push("/login");
      return;
    }

    setUser(storedUser);

    const cachedLoc = getStoredLocation();
    if (!forceSetupLocation && cachedLoc) {
      setLocationName(cachedLoc.name);
      setCoords({ lat: cachedLoc.latitude, lon: cachedLoc.longitude });
      loadDefaultHospitals(cachedLoc.latitude, cachedLoc.longitude);
      return;
    }

    api.getPatientProfile()
      .then((patientProfile) => {
        setProfile(patientProfile);
        if (!forceSetupLocation && patientProfile.latitude != null && patientProfile.longitude != null) {
          const name = patientProfile.location || "Saved location";
          setLocationName(name);
          setCoords({ lat: patientProfile.latitude, lon: patientProfile.longitude });
          setStoredLocation({ latitude: patientProfile.latitude, longitude: patientProfile.longitude, name });
          loadDefaultHospitals(patientProfile.latitude, patientProfile.longitude);
          return;
        }
        setNeedsLocationSetup(true);
        setLoadingInitial(false);
      })
      .catch((err) => {
        console.warn("Failed to fetch patient profile:", err);
        setNeedsLocationSetup(true);
        setLoadingInitial(false);
      });

    if (typeof window !== "undefined" && !window.location.hash) {
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  }, [forceSetupLocation, router, loadDefaultHospitals]);

  const handleLocationConfirmed = (name: string, lat: number, lon: number) => {
    setLocationName(name);
    setCoords({ lat, lon });
    setSelectedHospital(null);
    setNeedsLocationSetup(false);
    setShowLocationModal(false);
    loadDefaultHospitals(lat, lon);
  };

  const handleSearch = async (queryText?: string) => {
    const textToSearch = queryText || searchQuery;
    if (!textToSearch.trim()) return;

    setSearching(true);
    setSelectedHospital(null);
    setSearchQuery(textToSearch);
    try {
      const result = await api.searchHospitalsByProblem({
        query: textToSearch.trim(),
        latitude: coords?.lat,
        longitude: coords?.lon,
        city: locationName,
      });

      const matchedHospitals = result.hospitals || [];
      setHospitals(matchedHospitals);
      const closestMappableHospital = matchedHospitals.find(
        (hospital) =>
          Number.isFinite(hospital.latitude) &&
          Number.isFinite(hospital.longitude) &&
          hospital.location_precision !== "directory_approximate"
      ) || null;
      setSelectedHospital(closestMappableHospital);
      const closestBookableMatch = result.is_emergency
        ? null
        : matchedHospitals.find(
            (hospital) =>
              hospital.appointment_enabled === true &&
              typeof hospital.id === "number" &&
              hospital.source === "mednexora" &&
              hospital.verified_by_mednexora === true &&
              hospital.verification_status === "VERIFIED"
          ) || null;
      setBookingHospital(closestBookableMatch);
      setDetectedSpecialty(result.detected_specialty || null);
      setMatchedCondition(result.matched_condition || null);
      setMatchedIssueNo(result.issue_no ?? null);
      setMatchedCategory(result.category || null);
      setMatchedUrgency(result.urgency || null);
      setSearchLatencyMs(result.latency_ms ?? null);
      setPossibleCauses(result.possible_causes || null);
      setGeneralManagement(result.general_management || null);
      setWhenToSeekCare(result.when_to_seek_care || null);
      setSafetyNote(result.safety_note || null);
      setSuggestedTreatments(result.suggested_treatments || []);
      setRelatedIssues(result.related_issues || []);
      setIsEmergencyResult(result.is_emergency || false);
      setFollowUpQuestion(result.follow_up_question || null);
      setCrisisAlert(Boolean(result.crisis_alert));
      setCrisisHelpline(result.crisis_helpline || null);
      setAiExplanation(result.explanation || "Clinical classification identified from trained 433 Health Issues engine.");
      setDiscoveryNotice(
        `${result.navigation_disclaimer || ""}`.trim() || null
      );
      setHospitalError(null);
      // Make the clinical engine go directly to the matched hospitals tailored to this health issue.
      window.setTimeout(() => {
        document.getElementById("matched-hospitals-section")?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      }, 150);
    } catch (err: any) {
      console.error("Search failed:", err);
      setHospitalError(err.message || "Unable to match this care requirement right now.");
    } finally {
      setSearching(false);
    }
  };

  const startVoiceSearch = () => {
    if (typeof window === "undefined") return;
    const SpeechRecognition =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;

    if (!SpeechRecognition) {
      alert("Voice speech recognition is not supported in this browser. Please use Google Chrome, Microsoft Edge, or enter your symptoms by typing.");
      return;
    }

    if (isListening) {
      recognitionRef.current?.stop();
      setIsListening(false);
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.lang = "en-US";

      recognition.onstart = () => {
        setIsListening(true);
      };

      recognition.onresult = (event: any) => {
        const transcript = Array.from(event.results)
          .map((res: any) => res[0].transcript)
          .join("");
        setSearchQuery(transcript);
        if (event.results[0].isFinal) {
          handleSearch(transcript);
        }
      };

      recognition.onerror = (event: any) => {
        console.warn("Speech recognition error:", event.error);
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      console.error("Speech recognition start failed:", err);
      setIsListening(false);
    }
  };

  const toggleSpeakSummary = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;

    if (isSpeaking) {
      window.speechSynthesis.cancel();
      setIsSpeaking(false);
      return;
    }

    const textToSpeak = [
      matchedCondition ? `Clinical assessment for ${matchedCondition}.` : "",
      detectedSpecialty ? `Recommended healthcare department is ${detectedSpecialty}.` : "",
      isEmergencyResult ? "Urgent emergency warning! Please call 108 or proceed to the nearest emergency center immediately." : "",
      generalManagement ? `Management guidance: ${generalManagement}.` : "",
      whenToSeekCare ? `Urgent care guidance: ${whenToSeekCare}.` : "",
      `Found ${hospitals.length} accredited hospitals equipped with ${detectedSpecialty || "specialized"} care in your area.`
    ].filter(Boolean).join(" ");

    if (!textToSpeak) return;

    const utterance = new SpeechSynthesisUtterance(textToSpeak);
    utterance.rate = 0.95;
    utterance.pitch = 1.0;
    utterance.onend = () => setIsSpeaking(false);
    utterance.onerror = () => setIsSpeaking(false);

    setIsSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const clearFilter = () => {
    setDetectedSpecialty(null);
    setMatchedCondition(null);
    setMatchedIssueNo(null);
    setMatchedCategory(null);
    setMatchedUrgency(null);
    setSearchLatencyMs(null);
    setPossibleCauses(null);
    setGeneralManagement(null);
    setWhenToSeekCare(null);
    setSafetyNote(null);
    setSuggestedTreatments([]);
    setRelatedIssues([]);
    setIsEmergencyResult(false);
    setAiExplanation(null);
    setSearchQuery("");
    setBookingHospital(null);
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      setIsSpeaking(false);
    }
    loadDefaultHospitals(coords?.lat, coords?.lon);
  };

  // Filtered hospitals
  const supportsEmergencyFilter = hospitals.some((hospital) => hospital.emergency_available !== null && hospital.emergency_available !== undefined);
  const displayedHospitals = filterEmergencyOnly && supportsEmergencyFilter
    ? hospitals.filter((h) => h.emergency_available)
    : hospitals;

  // If user still needs first-time location setup, render the flow step
  if (needsLocationSetup) {
    return (
      <div className="min-h-screen flex flex-col bg-slate-50">
        <Navbar user={user} currentLocation={null} showEmergencyShortcut={true} />
        <main className="flex-1 flex items-center justify-center p-4">
          <LocationPermission
            onLocationConfirmed={handleLocationConfirmed}
            isModal={false}
          />
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar
        user={user}
        currentLocation={locationName}
        onOpenLocationModal={() => setShowLocationModal(true)}
        showEmergencyShortcut={true}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
        {/* Dedicated Patient Dashboard Navigation Banner */}
        <section className="bg-gradient-to-r from-teal-900 via-sky-900 to-slate-900 rounded-3xl p-5 sm:p-6 text-white border border-teal-500/30 shadow-xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-teal-500/20 border border-teal-400/40 text-teal-300 flex items-center justify-center shrink-0">
              <LayoutDashboard className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-black uppercase tracking-wider text-teal-300 bg-teal-500/20 px-2 py-0.5 rounded-full border border-teal-400/30">
                  PATIENT CARE PORTAL
                </span>
                <span className="text-xs text-sky-200">Personal Health & Records</span>
              </div>
              <h2 className="text-base sm:text-lg font-bold text-white mt-0.5">
                Manage Your Information, Prescriptions & Queue Telemetry
              </h2>
            </div>
          </div>
          <Link
            href="/patient/dashboard"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 font-extrabold text-xs tracking-wide transition-all shadow-lg shadow-teal-500/20 shrink-0 hover:scale-102"
          >
            <span>Open Patient Dashboard</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </section>

        {/* Futuristic Quantum Neural Symptom Diagnostics Analyzer */}
        <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-950 via-slate-900 to-cyan-950 text-white p-6 sm:p-10 border-2 border-cyan-500/40 shadow-[0_0_60px_-15px_rgba(6,182,212,0.35)]">
          {/* Futuristic Cybernetic Background Mesh & Glow */}
          <div className="absolute inset-0 opacity-15 bg-[radial-gradient(#06b6d4_1px,transparent_1px)] [background-size:20px_20px] pointer-events-none" />
          <div className="absolute -top-24 -right-24 w-96 h-96 bg-cyan-500/15 rounded-full blur-3xl pointer-events-none" />
          <div className="absolute -bottom-24 -left-24 w-96 h-96 bg-teal-500/15 rounded-full blur-3xl pointer-events-none" />

          <div className="relative z-10 max-w-4xl mx-auto text-center sm:text-left">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full text-[11px] font-black uppercase tracking-widest bg-cyan-500/15 text-cyan-300 border border-cyan-400/40 shadow-xs mb-3.5">
              <Sparkles className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
              <span>QUANTUM NEURAL SYMPTOM TRIAGE · CLINICAL ENGINE</span>
            </div>

            <h1 className="text-2xl sm:text-4xl font-black tracking-tight text-white leading-tight">
              What clinical symptoms or conditions are you experiencing?
            </h1>
            <p className="mt-2 text-xs sm:text-sm text-cyan-100/80 leading-relaxed max-w-3xl">
              MedNexora Neural Diagnostics matches your natural language symptoms against accredited clinical knowledge bases to identify the required medical specialty and recommend nearby equipped hospitals.
            </p>

            {/* Futuristic Search Input Box with Integrated Voice Assistant */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSearch();
              }}
              className="mt-6 flex flex-col sm:flex-row gap-3"
            >
              <div className="relative flex-1">
                <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none text-cyan-400">
                  <Search className="w-5 h-5" />
                </div>
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Type or speak symptoms: e.g. severe chest pressure, high fever with chills, knee joint swelling..."
                  className="w-full pl-12 pr-14 py-4 rounded-2xl bg-slate-900/90 border border-cyan-500/40 text-white placeholder-slate-400 text-sm font-medium focus:outline-hidden focus:ring-4 focus:ring-cyan-500/30 focus:border-cyan-400 shadow-inner backdrop-blur-md transition-all"
                />

                {/* Voice Assistant Microphone Button */}
                <button
                  type="button"
                  onClick={startVoiceSearch}
                  title={isListening ? "Listening... Click to stop" : "Speak symptoms with Voice Assistant"}
                  className={`absolute inset-y-0 right-2.5 my-auto h-10 w-10 rounded-xl flex items-center justify-center transition-all ${
                    isListening
                      ? "bg-rose-600 text-white animate-pulse shadow-lg shadow-rose-600/50 scale-105"
                      : "bg-slate-800 hover:bg-cyan-500/20 text-cyan-300 hover:text-cyan-200 border border-cyan-500/30"
                  }`}
                >
                  {isListening ? (
                    <Mic className="w-4 h-4 animate-bounce text-white" />
                  ) : (
                    <Mic className="w-4 h-4" />
                  )}
                </button>
              </div>

              <button
                type="submit"
                disabled={searching || !searchQuery.trim()}
                className="py-4 px-8 rounded-2xl bg-gradient-to-r from-cyan-400 via-teal-400 to-emerald-400 hover:from-cyan-300 hover:to-teal-300 text-slate-950 font-black text-sm tracking-wide shadow-lg shadow-cyan-500/25 transition-all duration-200 flex items-center justify-center gap-2 hover:scale-[1.02] active:scale-[0.98] disabled:opacity-50 cursor-pointer"
              >
                {searching ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-slate-950" />
                    <span>Neural Analysis...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4 text-slate-950" />
                    <span>Analyze & Find Care</span>
                  </>
                )}
              </button>
            </form>

            {/* Voice Assistant Live Status Indicator */}
            {isListening && (
              <div className="mt-3 px-4 py-2 rounded-xl bg-rose-950/80 border border-rose-500/50 text-rose-200 text-xs font-semibold flex items-center gap-2 animate-in fade-in duration-200">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500 animate-ping shrink-0" />
                <span>Voice Neural Assistant active: Listening to your speech... Speak symptoms naturally.</span>
              </div>
            )}

            {/* Quick Symptom Chips */}
            <div className="mt-5 flex items-center gap-2 flex-wrap justify-center sm:justify-start">
              <span className="text-[11px] font-black uppercase tracking-wider text-cyan-300 mr-1">
                Common Clinical Profiles:
              </span>
              {[
                "Severe Chest Pain",
                "Fever & Body Ache",
                "Abdominal Pain & Cramps",
                "Shortness of Breath",
                "Joint Pain & Knee Swelling",
                "Skin Rash & Itching",
                "Sudden Severe Headache",
                "Eye Redness & Blur",
              ].map((sym) => (
                <button
                  key={sym}
                  type="button"
                  onClick={() => {
                    setSearchQuery(sym);
                    handleSearch(sym);
                  }}
                  className="text-xs px-3 py-1.5 rounded-xl bg-slate-900/80 hover:bg-cyan-950/70 text-cyan-200 hover:text-white border border-cyan-500/30 hover:border-cyan-400 transition-all hover:scale-105 shadow-2xs"
                >
                  {sym}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Waiting TimeTrix Banner matching Patient Care Portal design directly below Clinical Engine */}
        <section className="bg-gradient-to-r from-teal-900 via-sky-900 to-slate-900 rounded-3xl p-5 sm:p-6 text-white border border-teal-500/30 shadow-xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-teal-500/20 border border-teal-400/40 text-teal-300 flex items-center justify-center shrink-0">
              <Clock className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-black uppercase tracking-wider text-teal-300 bg-teal-500/20 px-2 py-0.5 rounded-full border border-teal-400/30">
                  WAITING TIMETRIX
                </span>
                <span className="text-xs text-sky-200">
                  {activeAppointment
                    ? `Live Queue Telemetry · ~${Math.round(activeAppointment.waiting_time ?? activeAppointment.estimated_wait_minutes ?? 0)} mins wait`
                    : "Live Queue & Waiting Prediction"}
                </span>
              </div>
              <h2 className="text-base sm:text-lg font-bold text-white mt-0.5">
                Track Live Waiting Time, Average Time &amp; Patients In Front
              </h2>
            </div>
          </div>
          <Link
            href="/patient/dashboard#waiting_time"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-teal-400 hover:bg-teal-300 text-slate-950 font-extrabold text-xs tracking-wide transition-all shadow-lg shadow-teal-500/20 shrink-0 hover:scale-102"
          >
            <span>Open Waiting TimeTrix</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </section>

        {/* My Appointments in Horizontal Row directly below Problem Analyzer */}
        <MyAppointments
          horizontal={true}
          compact={false}
          patient={profile}
          refreshTrigger={appointmentsRefreshTrigger}
          onFeedbackSubmitted={() => {
            setAppointmentsRefreshTrigger((prev) => prev + 1);
            setDoctorsRefreshTrigger((prev) => prev + 1);
          }}
        />

        <section className="rounded-2xl border border-rose-200 bg-gradient-to-r from-rose-50 to-white p-5 shadow-sm sm:flex sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-white"><AlertTriangle className="h-5 w-5" /></div>
            <div><h2 className="font-bold text-rose-950">Need urgent medical help?</h2><p className="mt-0.5 text-sm text-rose-800">For severe chest pain, trouble breathing, unconsciousness, major bleeding, or trauma, call emergency services immediately.</p></div>
          </div>
          <div className="mt-4 flex shrink-0 gap-2 sm:mt-0"><a href="tel:108" className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-rose-700"><PhoneCall className="h-4 w-4" /> Call 108</a><button onClick={() => router.push("/emergency")} className="rounded-lg border border-rose-300 bg-white px-4 py-2.5 text-sm font-bold text-rose-800 hover:bg-rose-50">Emergency centres</button></div>
        </section>

        {/* ChatGPT-Style Rich AI Clinical Breakdown & Guidance Card */}
        {detectedSpecialty && (
          <section className="bg-white rounded-3xl border border-teal-200/90 shadow-xl shadow-teal-950/5 overflow-hidden animate-in fade-in slide-in-from-top-4 duration-300">
            {/* Top Bar with Medical Specialty & Voice Controls */}
            <div className="bg-gradient-to-r from-slate-900 via-sky-950 to-teal-950 p-5 px-6 text-white flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-2xl bg-teal-500/20 text-teal-300 flex items-center justify-center border border-teal-500/30 shrink-0">
                  <Brain className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[11px] font-black uppercase tracking-wider text-teal-300">
                      TRAINED CLINICAL ENGINE · 433 HEALTH ISSUES MATRIX
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-500/20 text-teal-200 border border-teal-500/40">
                      {detectedSpecialty}
                    </span>
                    {matchedCondition && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-sky-500/20 text-sky-200 border border-sky-500/40">
                        {matchedIssueNo ? `#${matchedIssueNo} · ` : ""}{matchedCondition}
                      </span>
                    )}
                    {matchedUrgency && (
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                        matchedUrgency.toLowerCase().includes("emergency")
                          ? "bg-rose-500/30 text-rose-100 border-rose-400"
                          : matchedUrgency.toLowerCase().includes("prompt")
                          ? "bg-amber-500/30 text-amber-100 border-amber-400"
                          : "bg-cyan-500/20 text-cyan-200 border-cyan-500/40"
                      }`}>
                        Urgency: {matchedUrgency}
                      </span>
                    )}
                    {searchLatencyMs != null && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/20 text-emerald-200 border border-emerald-400/30">
                        {searchLatencyMs} ms
                      </span>
                    )}
                  </div>
                  <h3 className="text-base font-extrabold text-white mt-0.5">
                    {matchedCondition
                      ? `Clinical Guidance for ${matchedCondition}${matchedCategory ? ` (${matchedCategory})` : ""}`
                      : "Clinical Symptom Assessment"}
                  </h3>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={toggleSpeakSummary}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    isSpeaking
                      ? "bg-rose-500 text-white animate-pulse"
                      : "bg-white/10 hover:bg-white/20 text-teal-200 border border-white/15"
                  }`}
                  title={isSpeaking ? "Stop Voice Assistant" : "Listen to Voice Assistant Summary"}
                >
                  {isSpeaking ? (
                    <>
                      <VolumeX className="w-3.5 h-3.5" />
                      <span>Stop Voice</span>
                    </>
                  ) : (
                    <>
                      <Volume2 className="w-3.5 h-3.5 text-teal-300" />
                      <span>Voice Assistant</span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={clearFilter}
                  className="px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-slate-300 hover:text-white text-xs font-semibold transition-all"
                >
                  Clear Filter
                </button>
              </div>
            </div>

            {/* Emergency Alert Banner if Critical */}
            {isEmergencyResult && (
              <div className="bg-rose-50 border-b border-rose-200 p-4 px-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-rose-600 text-white flex items-center justify-center shrink-0">
                    <ShieldAlert className="w-5 h-5" />
                  </div>
                  <div>
                    <h4 className="text-xs font-extrabold text-rose-950 uppercase tracking-wide">
                      URGENT CLINICAL WARNING DETECTED
                    </h4>
                    <p className="text-xs text-rose-800 font-medium mt-0.5">
                      {whenToSeekCare || "Immediate emergency assessment required. Do not delay emergency hospital care."}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {crisisAlert && (
                    <a
                      href="tel:14416"
                      className="px-3.5 py-1.5 rounded-xl bg-indigo-700 hover:bg-indigo-800 text-white text-xs font-bold transition flex items-center gap-1 shadow-md"
                    >
                      <PhoneCall className="w-3.5 h-3.5" /> Tele-MANAS 14416
                    </a>
                  )}
                  <a
                    href="tel:112"
                    className="px-3.5 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition flex items-center gap-1 shadow-md shadow-rose-900/20"
                  >
                    <PhoneCall className="w-3.5 h-3.5" /> Call 112
                  </a>
                  <button
                    onClick={() => router.push("/emergency")}
                    className="px-3 py-1.5 rounded-xl border border-rose-300 bg-white text-rose-800 hover:bg-rose-50 text-xs font-bold transition"
                  >
                    Emergency Centres
                  </button>
                </div>
              </div>
            )}

            {/* Low-Confidence Follow-Up Clarification Banner */}
            {followUpQuestion && !isEmergencyResult && (
              <div className="bg-amber-50 border-b border-amber-200 p-4 px-6 flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <h4 className="text-xs font-extrabold text-amber-950 uppercase tracking-wide">
                    Clarifying Follow-Up Needed (General Medicine Suggested)
                  </h4>
                  <p className="text-xs text-amber-900 font-medium mt-0.5 leading-relaxed">
                    {followUpQuestion}
                  </p>
                </div>
              </div>
            )}

            {/* Body: Natural Language ChatGPT-Style Explanation & Medical Knowledge Cards */}
            <div className="p-6 space-y-5">
              {crisisAlert && (
                <div className="rounded-2xl border-2 border-indigo-300 bg-indigo-50 p-4 text-xs font-bold text-indigo-950">
                  Immediate Mental Health &amp; Crisis Support: {crisisHelpline || "Tele-MANAS 14416 & Emergency 112"} (24x7 confidential helpline).
                </div>
              )}
              <p className="text-sm text-slate-700 leading-relaxed font-medium bg-slate-50 p-4 rounded-2xl border border-slate-200">
                {aiExplanation || "Specialty and clinical navigation identified from verified medical reference datasets."}
              </p>

              {/* 3-Column / 4-Card Clinical Intelligence Grid */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {/* Card 1: Causes & Risk Factors */}
                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs space-y-2">
                  <div className="flex items-center gap-2 text-sky-800 font-bold text-xs uppercase tracking-wider">
                    <Activity className="w-4 h-4 text-sky-600" />
                    <span>Possible Causes & Risks</span>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {possibleCauses || "Multiple contributing physiological, viral, or environmental factors."}
                  </p>
                </div>

                {/* Card 2: General Management */}
                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs space-y-2">
                  <div className="flex items-center gap-2 text-teal-800 font-bold text-xs uppercase tracking-wider">
                    <CheckCircle2 className="w-4 h-4 text-teal-600" />
                    <span>General Management</span>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {generalManagement || "Rest, hydration, and consultation with registered healthcare specialists."}
                  </p>
                </div>

                {/* Card 3: When to Seek Care */}
                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs space-y-2">
                  <div className="flex items-center gap-2 text-amber-800 font-bold text-xs uppercase tracking-wider">
                    <AlertTriangle className="w-4 h-4 text-amber-600" />
                    <span>When to Seek Urgent Care</span>
                  </div>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    {whenToSeekCare || "Seek immediate attention for shortness of breath, chest pain, or rapid deterioration."}
                  </p>
                </div>
              </div>

              {/* Suggested Treatments & Diagnostic Workup */}
              {suggestedTreatments.length > 0 && (
                <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center gap-1">
                    <Stethoscope className="w-3.5 h-3.5 text-teal-600" /> Hospital Treatment & Workup:
                  </span>
                  {suggestedTreatments.map((t, idx) => (
                    <span
                      key={idx}
                      className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-teal-50 text-teal-800 border border-teal-200/80"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              )}

              {/* Closely Related Conditions */}
              {relatedIssues.length > 1 && (
                <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                    Related Health Issues:
                  </span>
                  {relatedIssues.slice(1).map((ri) => (
                    <button
                      key={ri.issue_no}
                      type="button"
                      onClick={() => {
                        setSearchQuery(ri.health_issue);
                        handleSearch(ri.health_issue);
                      }}
                      className="px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-slate-100 hover:bg-sky-100 text-slate-700 hover:text-sky-900 border border-slate-200 transition-colors"
                    >
                      #{ri.issue_no} {ri.health_issue} ({ri.department})
                    </button>
                  ))}
                </div>
              )}

              {/* Safety Disclaimer Footer */}
              <div className="text-[11px] text-slate-400 bg-slate-50 p-2.5 px-3.5 rounded-xl border border-slate-100 flex items-start gap-2">
                <Info className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                <span>
                  {safetyNote || "Educational information only; symptoms overlap across conditions. Always consult a licensed clinician for definitive diagnosis."}
                </span>
              </div>
            </div>
          </section>
        )}

        {detectedSpecialty && bookingHospital && !isEmergencyResult && (
          <section className="rounded-2xl border border-teal-200 bg-gradient-to-r from-teal-50 to-cyan-50 p-4 sm:flex sm:items-center sm:justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-600 text-white">
                <Calendar className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-black uppercase tracking-wide text-teal-800">Closest appointment-enabled match</p>
                <h3 className="mt-0.5 text-sm font-extrabold text-slate-900">{bookingHospital.name}</h3>
                <p className="mt-0.5 text-xs text-slate-600">Continue to select a verified clinician and an available time slot for {detectedSpecialty}.</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => handleSelectHospitalForBooking(bookingHospital)}
              className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-xs font-extrabold text-white hover:bg-teal-700 sm:mt-0 sm:w-auto"
            >
              Continue to appointment <ArrowRight className="h-4 w-4" />
            </button>
          </section>
        )}

        {/* Results Bar & Filters */}
        <section id="matched-hospitals-section" className="scroll-mt-24 space-y-6">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-200/80 pb-4">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900 tracking-tight flex items-center gap-2 flex-wrap">
                <span>
                  {detectedSpecialty
                    ? `Recommended Hospitals for ${matchedCondition || detectedSpecialty}`
                    : "Nearby Healthcare Centers"}
                </span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-slate-200 text-slate-700 font-bold">
                  {displayedHospitals.length}
                </span>
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {detectedSpecialty
                  ? `Ranked specifically for ${detectedSpecialty} care near ${locationName}`
                  : `Sorted by proximity to ${locationName}`}
              </p>
            </div>

            {/* Filter options */}
            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-600">Radius <select value={radiusKm} onChange={(event) => { const nextRadius = Number(event.target.value); setRadiusKm(nextRadius); loadDefaultHospitals(coords?.lat, coords?.lon, nextRadius); }} className="ml-1 rounded-xl border border-slate-200 bg-white px-2 py-1.5 text-xs"><option value={1}>1 km</option><option value={2}>2 km</option><option value={5}>5 km</option><option value={10}>10 km</option><option value={25}>25 km</option><option value={50}>50 km</option></select></label>
              <button
                type="button"
                onClick={() => supportsEmergencyFilter && setFilterEmergencyOnly(!filterEmergencyOnly)}
                disabled={!supportsEmergencyFilter}
                title={!supportsEmergencyFilter ? "OpenStreetMap does not verify 24/7 emergency availability." : undefined}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 border disabled:cursor-not-allowed disabled:opacity-50 ${
                  filterEmergencyOnly
                    ? "bg-rose-100 text-rose-800 border-rose-300 shadow-2xs"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    filterEmergencyOnly ? "bg-rose-600" : "bg-slate-300"
                  }`}
                />
                <span>24/7 Emergency Only</span>
              </button>

              <button
                type="button"
                onClick={() => loadDefaultHospitals(coords?.lat, coords?.lon)}
                className="p-1.5 rounded-xl border border-slate-200 bg-white text-slate-500 hover:text-slate-800"
                title="Refresh list"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            </div>
          </div>

          {discoveryNotice && (
            <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900">
              {discoveryNotice}
            </div>
          )}

          {hospitalError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {hospitalError}
            </div>
          )}

          {coords && (
            <LocationMap
              latitude={coords.lat}
              longitude={coords.lon}
              locationName={locationName}
              specialty={detectedSpecialty}
              hospitals={displayedHospitals}
              selectedHospital={selectedHospital}
              onSelectHospital={setSelectedHospital}
            />
          )}

          {/* Hospitals Grid */}
          {loadingInitial ? (
            <div className="py-24 text-center space-y-3">
              <Loader2 className="w-8 h-8 animate-spin text-sky-600 mx-auto" />
              <p className="text-xs text-slate-500 font-medium">
                Locating medical centers in your vicinity...
              </p>
            </div>
          ) : displayedHospitals.length === 0 ? (
            <div className="bg-white rounded-3xl p-12 text-center border border-slate-200">
              <Building2 className="w-12 h-12 text-slate-300 mx-auto mb-3" />
              <h3 className="text-base font-bold text-slate-800">
                No matching hospitals found
              </h3>
              <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                Try searching for a different symptom or expanding your search filters.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {displayedHospitals.map((hospital) => (
                <HospitalCard
                  key={hospital.id}
                  hospital={hospital}
                  highlightDepartment={detectedSpecialty}
                  onShowOnMap={(h) => setSelectedHospital(h)}
                  onBookHospital={(h) => handleSelectHospitalForBooking(h)}
                />
              ))}
            </div>
          )}
        </section>

        {/* Hospital Booking & Appointment Slot Scheduling Section */}
        <HospitalBookingSection
          hospitals={hospitals}
          selectedHospital={bookingHospital}
          onSelectHospital={(h) => setBookingHospital(h)}
          onAppointmentBooked={handleAppointmentBooked}
          initialSymptom={searchQuery}
          detectedSpecialty={detectedSpecialty}
          doctorsRefreshTrigger={doctorsRefreshTrigger}
        />

        {/* Comprehensive Patient Appointments & Live Queue Dashboard with Digital Prescriptions */}
        <MyAppointments
          patient={profile}
          refreshTrigger={appointmentsRefreshTrigger}
          onFeedbackSubmitted={() => {
            setAppointmentsRefreshTrigger((prev) => prev + 1);
            setDoctorsRefreshTrigger((prev) => prev + 1);
          }}
        />

        {/* AI Patient Care Assistant (Conversational ChatGPT replacing static help) */}
        <AICareAssistant
          currentLocation={locationName}
          userLat={coords?.lat}
          userLon={coords?.lon}
          onSearchSymptom={(sym) => {
            setSearchQuery(sym);
            handleSearch(sym);
          }}
        />
      </main>

      {/* Location Modal Trigger */}
      {showLocationModal && (
        <LocationPermission
          onLocationConfirmed={handleLocationConfirmed}
          isModal={true}
          onClose={() => setShowLocationModal(false)}
        />
      )}
      <FloatingHelpDesk />
    </div>
  );
}

export default function PatientDashboard() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-slate-50">
          <Loader2 className="w-8 h-8 animate-spin text-sky-600" />
        </div>
      }
    >
      <PatientDashboardContent />
    </Suspense>
  );
}
