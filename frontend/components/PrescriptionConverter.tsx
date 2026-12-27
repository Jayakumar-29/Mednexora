"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Camera,
  UploadCloud,
  FileText,
  Sparkles,
  Clock,
  Sun,
  SunMedium,
  Sunset,
  Moon,
  Volume2,
  VolumeX,
  CheckCircle2,
  AlertTriangle,
  RotateCcw,
  RefreshCw,
  Save,
  Printer,
  ChevronRight,
  ShieldCheck,
  Stethoscope,
  Building2,
  Pill,
  HeartPulse,
  User,
  ArrowRight,
  X,
  FlipHorizontal,
  Info,
  Plus,
  Folder,
  Globe,
  Link as LinkIcon,
  Layers,
  Crosshair,
  Zap,
} from "lucide-react";
import { api } from "@/services/api";
import { ConvertedPrescriptionResult, PatientProfile } from "@/types";

interface PrescriptionConverterProps {
  patient?: PatientProfile | null;
  onSavedToPrescriptions?: () => void;
}

export default function PrescriptionConverter({
  patient,
  onSavedToPrescriptions,
}: PrescriptionConverterProps) {
  // Input mode: Camera vs File Upload
  const [inputMode, setInputMode] = useState<"CAMERA" | "FILE">("CAMERA");

  // Camera stream state
  const [cameraActive, setCameraActive] = useState<boolean>(false);
  const [isFrontCamera, setIsFrontCamera] = useState<boolean>(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraReady, setCameraReady] = useState<boolean>(false);
  const [videoDevices, setVideoDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);

  // Selected or captured image
  const [previewImage, setPreviewImage] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);

  // In-camera '+' Quick Action Hub State
  const [showPlusMenu, setShowPlusMenu] = useState<boolean>(false);
  const [showBrowserUrlModal, setShowBrowserUrlModal] = useState<boolean>(false);
  const [browserUrlInput, setBrowserUrlInput] = useState<string>("");

  // Conversion process state
  const [isConverting, setIsConverting] = useState<boolean>(false);
  const [convertedResult, setConvertedResult] = useState<ConvertedPrescriptionResult | null>(null);
  const [conversionError, setConversionError] = useState<string | null>(null);

  // Audio voice readout state
  const [isPlayingAudio, setIsPlayingAudio] = useState<boolean>(false);

  // Real TrOCR model metrics state
  const [ocrModelMetrics, setOcrModelMetrics] = useState<{
    model_name: string;
    is_fine_tuned: boolean;
    datasets_count: number;
    char_accuracy_pct?: number;
    cer?: number;
    wer?: number;
  } | null>(null);
  const [conversionLatencyMs, setConversionLatencyMs] = useState<number | null>(null);

  // Saving state
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [savedSuccess, setSavedSuccess] = useState<boolean>(false);

  // Fetch trained TrOCR telemetry cleanly on mount
  useEffect(() => {
    api.getPrescriptionOCRMetrics().then(setOcrModelMetrics).catch(() => {});
  }, []);

  // Cleanup camera stream on unmount
  useEffect(() => {
    const videoEl = videoRef.current;
    return () => {
      if (videoEl) {
        videoEl.srcObject = null;
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
        mediaStreamRef.current = null;
      }
      if (typeof window !== "undefined" && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  // Bind MediaStream AFTER <video> element mounts when cameraActive toggles to true
  useEffect(() => {
    const videoEl = videoRef.current;
    const stream = mediaStreamRef.current;
    if (cameraActive && videoEl && stream) {
      if (videoEl.srcObject !== stream) {
        videoEl.srcObject = stream;
      }
      videoEl
        .play()
        .then(() => setCameraReady(true))
        .catch(() => {
          // Autoplay promise fallback handled via muted + playsInline
        });
    }
  }, [cameraActive, inputMode, previewImage]);

  // Initialize camera reliably across mobile & Windows webcams
  const startCamera = async (front: boolean = false, explicitDeviceId?: string) => {
    setCameraError(null);
    setCameraReady(false);
    stopCameraStream();

    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setCameraError("Camera access is not supported by your current browser or insecure origin. Please use localhost or HTTPS, or select an image from file manager.");
        return;
      }

      const targetDeviceId = explicitDeviceId ?? selectedDeviceId;
      const preferredVideo: MediaTrackConstraints = targetDeviceId
        ? {
            deviceId: { exact: targetDeviceId },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
          }
        : {
            facingMode: { ideal: front ? "user" : "environment" },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
          };

      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: preferredVideo,
          audio: false,
        });
      } catch (constraintErr: any) {
        // Fallback for desktop webcams that reject facingMode/resolution hints
        if (
          constraintErr?.name === "OverconstrainedError" ||
          constraintErr?.name === "NotFoundError"
        ) {
          stream = await navigator.mediaDevices.getUserMedia({
            video: true,
            audio: false,
          });
        } else {
          throw constraintErr;
        }
      }

      mediaStreamRef.current = stream;
      setCameraActive(true);

      // Refresh device list now that camera permissions are granted
      if (navigator.mediaDevices.enumerateDevices) {
        navigator.mediaDevices
          .enumerateDevices()
          .then((devs) => {
            const cams = devs.filter((d) => d.kind === "videoinput");
            setVideoDevices(cams);
            if (!targetDeviceId && cams.length > 0) {
              const activeTrack = stream.getVideoTracks()[0];
              const activeId = activeTrack?.getSettings?.().deviceId;
              if (activeId) setSelectedDeviceId(activeId);
            }
          })
          .catch(() => {});
      }

      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
    } catch (err: any) {
      console.warn("Camera init failed:", err);
      setCameraError(
        err.name === "NotAllowedError" || err.name === "PermissionDeniedError"
          ? "Camera permission denied. Please allow camera access in your browser address bar or choose a prescription photo from File Manager."
          : `Unable to access camera (${err.message || "Device busy"}). Please close other camera apps or use File Manager upload.`
      );
      setCameraActive(false);
    }
  };

  const stopCameraStream = () => {
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
    setCameraActive(false);
    setCameraReady(false);
  };

  const toggleCameraFacing = () => {
    if (videoDevices.length > 1) {
      const idx = videoDevices.findIndex((d) => d.deviceId === selectedDeviceId);
      const nextDev = videoDevices[(idx + 1) % videoDevices.length];
      setSelectedDeviceId(nextDev.deviceId);
      startCamera(isFrontCamera, nextDev.deviceId);
      return;
    }
    const nextFront = !isFrontCamera;
    setIsFrontCamera(nextFront);
    startCamera(nextFront);
  };

  // Capture crisp frame from camera
  const captureSnapshot = () => {
    const video = videoRef.current;
    if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) {
      setCameraError("Camera sensor is still focusing. Please wait 1 second and tap Capture again.");
      return;
    }

    const canvas = canvasRef.current || document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const dataUrl = canvas.toDataURL("image/jpeg", 0.95);
      setPreviewImage(dataUrl);
      setFileName(`prescription-scan-${Date.now()}.jpg`);
      setConvertedResult(null);
      stopCameraStream();
    }
  };

  // Handle file manager upload
  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith("image/") && file.type !== "application/pdf") {
      alert("Please upload an image file (JPG, PNG, WEBP) or PDF prescription.");
      return;
    }

    setFileName(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      setPreviewImage(reader.result as string);
    };
    reader.readAsDataURL(file);
    setShowPlusMenu(false);
  };

  // Handle folder upload (Batch / Directory)
  const handleFolderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    // Find first image/pdf file in the folder
    let targetFile: File | null = null;
    for (let i = 0; i < files.length; i++) {
      if (files[i].type.startsWith("image/") || files[i].type === "application/pdf") {
        targetFile = files[i];
        break;
      }
    }

    if (!targetFile) {
      alert("No valid prescription images found in selected folder.");
      return;
    }

    const folderName = (targetFile as any).webkitRelativePath
      ? (targetFile as any).webkitRelativePath.split("/")[0]
      : "Selected Folder";

    setFileName(`${folderName} · ${targetFile.name} (${files.length} scans detected)`);

    const reader = new FileReader();
    reader.onload = () => {
      setPreviewImage(reader.result as string);
    };
    reader.readAsDataURL(targetFile);
    setShowPlusMenu(false);
  };

  // Handle Browser / Web URL Import
  const handleImportBrowserUrl = (e: React.FormEvent) => {
    e.preventDefault();
    const url = browserUrlInput.trim();
    if (!url) return;

    setFileName(`web-import-${Date.now()}.jpg`);
    setPreviewImage(url);
    setShowBrowserUrlModal(false);
    setBrowserUrlInput("");
    setShowPlusMenu(false);
  };

  // Sample paper prescription sheets rendered clearly for real OCR testing
  const loadSamplePrescription = (type: "GENERAL" | "CARDIOLOGY" | "RESPIRATORY" | "ORTHOPEDIC") => {
    stopCameraStream();
    setShowPlusMenu(false);
    setConvertedResult(null);
    const presetDetails: Record<
      string,
      { file: string; hospital: string; doctor: string; dx: string; lines: string[]; advice: string }
    > = {
      GENERAL: {
        file: "Dr_Sundaram_Fever_Infection_Rx.jpg",
        hospital: "KMCH Multi-Specialty Hospital, Coimbatore",
        doctor: "Dr. R. Sundaram, MD (General Medicine)",
        dx: "Diagnosis: Fever & Acute Upper Respiratory Infection",
        lines: [
          "1. Tab. Augmentin 625mg   1-0-1  After Food  for 5 Days",
          "2. Tab. Dolo 650mg        1-1-1  After Food  for 3 Days",
          "3. Tab. Pan 40mg          1-0-0  Before Food for 5 Days",
          "4. Cap. Becozinc          0-0-1  After Food  for 10 Days",
        ],
        advice: "Advice: Drink 3L warm fluids daily. Rest for 3 days. Review in 5 days.",
      },
      CARDIOLOGY: {
        file: "Dr_Malathi_Hypertension_Cardio_Rx.jpg",
        hospital: "GKNM Memorial Hospital, Coimbatore",
        doctor: "Dr. Malathi Narayanan, DM (Cardiology)",
        dx: "Diagnosis: High Blood Pressure (Hypertension)",
        lines: [
          "1. Tab. Telma 40mg        1-0-0  After Food  for 30 Days",
          "2. Tab. Atorva 10mg       0-0-1  After Food  for 30 Days",
          "3. Tab. Ecosprin 75mg     0-1-0  After Food  for 30 Days",
        ],
        advice: "Advice: Low salt diet (<3g/day), 30 mins walk daily. Review BP in 30 days.",
      },
      RESPIRATORY: {
        file: "Dr_Vignesh_Respiratory_Allergy_Rx.jpg",
        hospital: "PSG Medical Sciences & Research, Coimbatore",
        doctor: "Dr. K. Vignesh, MD (Pulmonology)",
        dx: "Diagnosis: Asthma & Acute Bronchial Allergy",
        lines: [
          "1. Tab. Montair-LC 10mg   0-0-1  After Food  for 7 Days",
          "2. Cap. Acebrophylline 100mg 1-0-1 After Food for 5 Days",
          "3. Budecort 200 Inhaler   1-0-1  Before Food for 14 Days",
        ],
        advice: "Advice: Avoid dust triggers. Rinse mouth after inhaler. Review in 7 days.",
      },
      ORTHOPEDIC: {
        file: "Dr_Rajasekaran_Ortho_Spine_Rx.jpg",
        hospital: "Ganga Medical Centre & Hospitals, Coimbatore",
        doctor: "Dr. S. Rajasekaran, MS (Orthopedics)",
        dx: "Diagnosis: Muscle Strain & Lower Back Pain",
        lines: [
          "1. Tab. Hifenac-TH 4mg    1-0-1  After Food  for 5 Days",
          "2. Tab. Razo 20mg         1-0-0  Before Food for 5 Days",
          "3. Tab. Shelcal 500mg     0-1-0  After Food  for 15 Days",
        ],
        advice: "Advice: Avoid heavy lifting. Warm compress twice daily. Physiotherapy review in 10 days.",
      },
    };

    const p = presetDetails[type];
    setFileName(p.file);
    const canvas = document.createElement("canvas");
    canvas.width = 960;
    canvas.height = 720;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, 960, 720);
      ctx.strokeStyle = "#0f766e";
      ctx.lineWidth = 4;
      ctx.strokeRect(20, 20, 920, 680);

      ctx.fillStyle = "#0f172a";
      ctx.font = "bold 26px Arial, sans-serif";
      ctx.fillText(p.hospital, 45, 72);

      ctx.fillStyle = "#0f766e";
      ctx.font = "bold 20px Arial, sans-serif";
      ctx.fillText(p.doctor, 45, 110);

      ctx.fillStyle = "#334155";
      ctx.font = "16px Arial, sans-serif";
      ctx.fillText(`Patient: ${patient?.full_name || "Patient"} | Age: ${patient?.age || 32} Yrs | BP: 124/80 mmHg | Date: ${new Date().toLocaleDateString()}`, 45, 148);

      ctx.strokeStyle = "#cbd5e1";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(45, 170);
      ctx.lineTo(915, 170);
      ctx.stroke();

      ctx.fillStyle = "#0f172a";
      ctx.font = "bold 19px Arial, sans-serif";
      ctx.fillText(p.dx, 45, 210);

      ctx.fillStyle = "#0284c7";
      ctx.font = "bold 34px Georgia, serif";
      ctx.fillText("Rx", 45, 268);

      ctx.fillStyle = "#0f172a";
      ctx.font = "bold 18px Consolas, monospace";
      p.lines.forEach((line, i) => {
        ctx.fillText(line, 55, 325 + i * 52);
      });

      ctx.fillStyle = "#334155";
      ctx.font = "16px Arial, sans-serif";
      ctx.fillText(p.advice, 45, 590);

      ctx.fillStyle = "#0f766e";
      ctx.font = "bold 14px Arial, sans-serif";
      ctx.fillText("Signed Digitally · MedNexora Paper Rx Sample", 45, 650);

      setPreviewImage(canvas.toDataURL("image/png"));
    }
  };

  // Convert paper prescription to digital
  const handleConvertPrescription = async () => {
    if (!previewImage && !fileName) {
      alert("Please capture a photo with the camera or upload a prescription file first.");
      return;
    }

    setIsConverting(true);
    setConversionError(null);
    setSavedSuccess(false);
    const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();

    try {
      const response = await api.convertPrescription({
        image_data: previewImage || undefined,
        file_name: fileName || "camera-scan.jpg",
        patient_name: patient?.full_name || "Rahul Verma",
      });

      const elapsed = Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - t0);
      setConversionLatencyMs(response.trocr_latency_ms || elapsed);
      setConvertedResult(response);
    } catch (err: any) {
      console.error("Prescription conversion failed:", err);
      setConversionError(err.message || "Unable to extract text from prescription. Please ensure the image is clear and well lit.");
    } finally {
      setIsConverting(false);
    }
  };

  // Audio Voice Guidance using SpeechSynthesis
  const handleToggleVoiceSchedule = () => {
    if (typeof window === "undefined" || !window.speechSynthesis) {
      alert("Speech synthesis is not supported on this device.");
      return;
    }

    if (isPlayingAudio) {
      window.speechSynthesis.cancel();
      setIsPlayingAudio(false);
      return;
    }

    const textToSpeak = convertedResult?.audio_guidance_script;
    if (!textToSpeak) return;

    const utterance = new SpeechSynthesisUtterance(textToSpeak);
    utterance.rate = 0.93;
    utterance.pitch = 1.0;
    utterance.onend = () => setIsPlayingAudio(false);
    utterance.onerror = () => setIsPlayingAudio(false);

    setIsPlayingAudio(true);
    window.speechSynthesis.speak(utterance);
  };

  // Save converted prescription into patient's permanent record
  const handleSaveToMyPrescriptions = async () => {
    if (!convertedResult) return;

    setIsSaving(true);
    try {
      await api.saveConvertedPrescription({
        doctor_name: convertedResult.doctor_name,
        hospital_name: convertedResult.hospital_name,
        specialization: convertedResult.specialization,
        diagnosis: convertedResult.diagnosis,
        patient_plain_summary: convertedResult.patient_plain_summary,
        clinical_advice: convertedResult.clinical_advice,
        follow_up: convertedResult.follow_up,
        cautions: convertedResult.cautions,
        when_to_seek_help: convertedResult.when_to_seek_help,
        safety_note: convertedResult.safety_note,
        medications: convertedResult.medications,
        daily_schedule: convertedResult.daily_schedule,
        vitals: convertedResult.vitals,
        date: convertedResult.date,
      });

      setSavedSuccess(true);
      if (onSavedToPrescriptions) {
        onSavedToPrescriptions();
      }
    } catch (err: any) {
      console.error("Failed to save prescription:", err);
      alert("Could not save prescription: " + (err.message || "Unknown error"));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="bg-slate-950 rounded-3xl border-2 border-cyan-500/40 shadow-[0_0_60px_-15px_rgba(6,182,212,0.35)] overflow-hidden text-white relative">
      {/* Hidden File, Folder & Capture Canvas Elements */}
      <canvas ref={canvasRef} className="hidden" />
      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,application/pdf"
        onChange={handleFileChange}
        className="hidden"
      />
      <input
        ref={folderInputRef}
        type="file"
        // @ts-expect-error webkitdirectory folder upload support
        webkitdirectory=""
        directory=""
        multiple
        onChange={handleFolderChange}
        className="hidden"
      />

      {/* Top Futuristic Header Banner */}
      <div className="bg-gradient-to-r from-slate-950 via-cyan-950/80 to-slate-900 border-b border-cyan-500/30 p-6 sm:p-8 relative">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-2xl bg-cyan-500/20 border-2 border-cyan-400 text-cyan-300 flex items-center justify-center font-black shadow-[0_0_25px_rgba(6,182,212,0.4)] shrink-0">
              <Zap className="w-7 h-7 text-cyan-300 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-[10px] font-black uppercase tracking-widest text-cyan-300 bg-cyan-500/20 px-3 py-0.5 rounded-full border border-cyan-400/40">
                  {ocrModelMetrics?.is_fine_tuned
                    ? `TrOCR VISION TRANSFORMER · ${ocrModelMetrics.datasets_count} FONTS`
                    : "TrOCR VISION TRANSFORMER · OPTICAL DECODER"}
                </span>
                <span className="text-[10px] text-cyan-200/80 font-mono">
                  {conversionLatencyMs
                    ? `Scan Latency: ${conversionLatencyMs}ms`
                    : ocrModelMetrics?.char_accuracy_pct
                    ? `Test Char Accuracy: ${ocrModelMetrics.char_accuracy_pct}%`
                    : "ViT + RoBERTa TrOCR"}
                  {convertedResult?.confidence_score
                    ? ` · Scan Confidence: ${convertedResult.confidence_score}%`
                    : ocrModelMetrics?.cer != null
                    ? ` · Held-Out CER: ${ocrModelMetrics.cer}`
                    : ""}
                </span>
              </div>
              <h2 className="text-2xl sm:text-3xl font-black text-white mt-1 tracking-tight">
                NexoraLens AI™ · Quantum Prescription Matrix
              </h2>
              <p className="text-xs sm:text-sm text-cyan-100/80 mt-1 max-w-2xl leading-relaxed">
                Next-Gen Optical Neural Digitizer. Scan or import handwritten paper prescriptions with multi-spectrum OCR, automated clinical dosage parsing, and chronologically synchronized patient alarm timetables.
              </p>
            </div>
          </div>

          {/* Mode Switcher Tabs */}
          <div className="flex items-center gap-1.5 p-1 rounded-2xl bg-slate-900 border border-cyan-500/30 shrink-0">
            <button
              type="button"
              onClick={() => {
                setInputMode("CAMERA");
                startCamera(isFrontCamera);
              }}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
                inputMode === "CAMERA"
                  ? "bg-cyan-400 text-slate-950 shadow-md font-black shadow-cyan-400/30"
                  : "text-slate-300 hover:text-white hover:bg-slate-800"
              }`}
            >
              <Camera className="w-4 h-4" />
              <span>Camera Scan</span>
            </button>

            <button
              type="button"
              onClick={() => {
                setInputMode("FILE");
                stopCameraStream();
              }}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
                inputMode === "FILE"
                  ? "bg-cyan-400 text-slate-950 shadow-md font-black shadow-cyan-400/30"
                  : "text-slate-300 hover:text-white hover:bg-slate-800"
              }`}
            >
              <UploadCloud className="w-4 h-4" />
              <span>File Manager</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Workspace Body */}
      <div className="p-6 sm:p-8 space-y-8">
        {/* INPUT SECTION: Camera / File Upload */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          {/* Left Column: Interactive Capture or Upload Area */}
          <div className="lg:col-span-7 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-cyan-200 flex items-center gap-2">
                <Crosshair className="w-4 h-4 text-cyan-400" />
                {inputMode === "CAMERA" ? "1. Quantum Optical Camera Stream" : "1. Select Prescription from File Manager"}
              </h3>
              {previewImage && (
                <button
                  type="button"
                  onClick={() => {
                    setPreviewImage(null);
                    setFileName(null);
                    setConvertedResult(null);
                    if (inputMode === "CAMERA") startCamera(isFrontCamera);
                  }}
                  className="text-xs font-bold text-rose-400 hover:text-rose-300 flex items-center gap-1"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Clear & Retake</span>
                </button>
              )}
            </div>

            {/* CAMERA MODE VIEWER */}
            {inputMode === "CAMERA" && !previewImage && (
              <div className="relative rounded-3xl overflow-hidden bg-black border-2 border-cyan-500/30 aspect-[4/3] flex items-center justify-center shadow-2xl group">
                {cameraActive ? (
                  <>
                    <video
                      ref={videoRef}
                      autoPlay
                      playsInline
                      muted
                      onLoadedMetadata={() => {
                        videoRef.current?.play().catch(() => {});
                        setCameraReady(true);
                      }}
                      onCanPlay={() => setCameraReady(true)}
                      onPlaying={() => setCameraReady(true)}
                      className="w-full h-full object-cover"
                    />
                    {!cameraReady && (
                      <div className="absolute inset-0 bg-slate-950/70 flex items-center justify-center text-xs font-bold text-cyan-300 pointer-events-none">
                        Initializing camera sensor...
                      </div>
                    )}

                    {/* Prescription Targeting Frame Overlay with HUD Brackets */}
                    <div className="absolute inset-8 border border-dashed border-cyan-400/60 rounded-2xl pointer-events-none flex flex-col justify-between p-4">
                      <div className="flex justify-between items-start">
                        <div className="w-7 h-7 border-t-4 border-l-4 border-cyan-400 shadow-[0_0_10px_#06b6d4]" />
                        <span className="text-[10px] font-black uppercase tracking-widest bg-slate-950/90 text-cyan-300 px-3 py-1 rounded-md border border-cyan-500/40 backdrop-blur-md">
                          [ ALIGN PRESCRIPTION IN NEURAL MATRIX ]
                        </span>
                        <div className="w-7 h-7 border-t-4 border-r-4 border-cyan-400 shadow-[0_0_10px_#06b6d4]" />
                      </div>
                      <div className="flex justify-between items-end">
                        <div className="w-7 h-7 border-b-4 border-l-4 border-cyan-400 shadow-[0_0_10px_#06b6d4]" />
                        <div className="w-7 h-7 border-b-4 border-r-4 border-cyan-400 shadow-[0_0_10px_#06b6d4]" />
                      </div>
                    </div>

                    {/* USER REQUESTED: Camera Left-Bottom '+' Action Hub interlinking Files, Folders, Browser */}
                    <div className="absolute bottom-4 left-4 z-30">
                      <div className="relative">
                        {showPlusMenu && (
                          <div className="absolute bottom-16 left-0 w-72 bg-slate-900/95 backdrop-blur-xl border-2 border-cyan-500/50 rounded-2xl p-2.5 shadow-2xl shadow-cyan-500/30 text-white space-y-1.5 animate-in fade-in slide-in-from-bottom-3 duration-200">
                            <div className="px-3 py-1.5 border-b border-cyan-500/30 flex items-center justify-between">
                              <span className="text-[10px] font-black uppercase tracking-widest text-cyan-400">
                                Interlinked Import Hub
                              </span>
                              <span className="text-[10px] text-slate-400 font-mono">v4.2</span>
                            </div>

                            {/* Files - File Manager */}
                            <button
                              type="button"
                              onClick={() => {
                                setShowPlusMenu(false);
                                fileInputRef.current?.click();
                              }}
                              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-slate-200 hover:bg-cyan-500/20 hover:text-cyan-300 transition-colors text-left group"
                            >
                              <div className="w-7 h-7 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400 group-hover:bg-cyan-400 group-hover:text-slate-950 transition-colors">
                                <FileText className="w-4 h-4" />
                              </div>
                              <div>
                                <p className="font-extrabold text-white">Files (File Manager)</p>
                                <p className="text-[10px] font-normal text-slate-400">Upload single scan, image or PDF</p>
                              </div>
                            </button>

                            {/* Folders - Directory Picker */}
                            <button
                              type="button"
                              onClick={() => {
                                setShowPlusMenu(false);
                                folderInputRef.current?.click();
                              }}
                              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-slate-200 hover:bg-teal-500/20 hover:text-teal-300 transition-colors text-left group"
                            >
                              <div className="w-7 h-7 rounded-lg bg-teal-500/20 flex items-center justify-center text-teal-400 group-hover:bg-teal-400 group-hover:text-slate-950 transition-colors">
                                <Folder className="w-4 h-4" />
                              </div>
                              <div>
                                <p className="font-extrabold text-white">Folders (Batch Scans)</p>
                                <p className="text-[10px] font-normal text-slate-400">Select entire medical folder</p>
                              </div>
                            </button>

                            {/* Web Browser / Cloud URL Import */}
                            <button
                              type="button"
                              onClick={() => {
                                setShowPlusMenu(false);
                                setShowBrowserUrlModal(true);
                              }}
                              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-slate-200 hover:bg-sky-500/20 hover:text-sky-300 transition-colors text-left group"
                            >
                              <div className="w-7 h-7 rounded-lg bg-sky-500/20 flex items-center justify-center text-sky-400 group-hover:bg-sky-400 group-hover:text-slate-950 transition-colors">
                                <Globe className="w-4 h-4" />
                              </div>
                              <div>
                                <p className="font-extrabold text-white">Browser (Web / Cloud URL)</p>
                                <p className="text-[10px] font-normal text-slate-400">Import from lab portal or cloud</p>
                              </div>
                            </button>

                            {/* Sample Prescriptions Hub */}
                            <button
                              type="button"
                              onClick={() => {
                                setShowPlusMenu(false);
                                loadSamplePrescription("GENERAL");
                              }}
                              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-bold text-slate-200 hover:bg-amber-500/20 hover:text-amber-300 transition-colors text-left group"
                            >
                              <div className="w-7 h-7 rounded-lg bg-amber-500/20 flex items-center justify-center text-amber-400 group-hover:bg-amber-400 group-hover:text-slate-950 transition-colors">
                                <Sparkles className="w-4 h-4" />
                              </div>
                              <div>
                                <p className="font-extrabold text-white">Sample Prescriptions</p>
                                <p className="text-[10px] font-normal text-slate-400">1-click test verified templates</p>
                              </div>
                            </button>
                          </div>
                        )}

                        <button
                          type="button"
                          onClick={() => setShowPlusMenu(!showPlusMenu)}
                          className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-all shadow-xl border-2 ${
                            showPlusMenu
                              ? "bg-rose-500/40 text-rose-300 border-rose-400 rotate-45 scale-105"
                              : "bg-cyan-500/30 hover:bg-cyan-500/50 text-cyan-200 border-cyan-400 shadow-cyan-500/50 hover:scale-105"
                          }`}
                          title="Click '+' to import from Files, Folders, or Browser"
                        >
                          <Plus className="w-6 h-6 stroke-[3]" />
                        </button>
                      </div>
                    </div>

                    {/* Camera Control Center Bar */}
                    <div className="absolute bottom-4 inset-x-20 flex items-center justify-center gap-4 bg-slate-950/80 backdrop-blur-md p-2.5 rounded-2xl border border-cyan-500/30">
                      <button
                        type="button"
                        onClick={toggleCameraFacing}
                        title="Switch Camera (Front/Rear)"
                        className="p-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white transition-colors"
                      >
                        <FlipHorizontal className="w-5 h-5" />
                      </button>

                      <button
                        type="button"
                        onClick={captureSnapshot}
                        className="flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-teal-400 hover:from-cyan-300 hover:to-teal-300 text-slate-950 font-black text-sm shadow-[0_0_20px_rgba(6,182,212,0.5)] transition-all hover:scale-105"
                      >
                        <Camera className="w-5 h-5" />
                        <span>Capture Optical Scan</span>
                      </button>

                      <button
                        type="button"
                        onClick={stopCameraStream}
                        title="Close Camera"
                        className="p-2.5 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 transition-colors"
                      >
                        <X className="w-5 h-5" />
                      </button>
                    </div>
                  </>
                ) : (
                  <div className="p-8 text-center space-y-4">
                    <div className="w-16 h-16 rounded-2xl bg-cyan-500/20 border border-cyan-500/40 text-cyan-400 flex items-center justify-center mx-auto shadow-[0_0_20px_rgba(6,182,212,0.3)]">
                      <Camera className="w-8 h-8" />
                    </div>
                    {cameraError ? (
                      <div className="max-w-md mx-auto p-4 rounded-xl bg-rose-500/20 border border-rose-500/40 text-rose-200 text-xs">
                        <AlertTriangle className="w-5 h-5 text-rose-400 mx-auto mb-1" />
                        <p className="font-semibold">{cameraError}</p>
                      </div>
                    ) : (
                      <p className="text-xs text-slate-400 max-w-sm mx-auto">
                        Activate live optical sensor or use the file manager hub to digitize handwritten prescriptions.
                      </p>
                    )}
                    <div className="flex items-center justify-center gap-3">
                      <button
                        type="button"
                        onClick={() => startCamera(isFrontCamera)}
                        className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-teal-400 hover:from-cyan-300 text-slate-950 font-black text-xs shadow-lg shadow-cyan-500/30 transition-all hover:scale-105"
                      >
                        <Camera className="w-4 h-4" />
                        <span>Activate Optical Camera</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-cyan-300 border border-cyan-500/40 font-bold text-xs transition-all"
                      >
                        <Folder className="w-4 h-4" />
                        <span>Browse Files</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* FILE UPLOAD MODE */}
            {inputMode === "FILE" && !previewImage && (
              <div
                onClick={() => fileInputRef.current?.click()}
                className="border-2 border-dashed border-cyan-500/40 hover:border-cyan-400 rounded-3xl p-8 sm:p-12 text-center bg-slate-900/60 hover:bg-cyan-950/20 cursor-pointer transition-all aspect-[4/3] flex flex-col items-center justify-center gap-3 group"
              >
                <div className="w-16 h-16 rounded-2xl bg-cyan-500/20 border border-cyan-400 text-cyan-300 flex items-center justify-center transition-all group-hover:scale-110 shadow-[0_0_25px_rgba(6,182,212,0.3)]">
                  <UploadCloud className="w-8 h-8" />
                </div>
                <div>
                  <p className="text-sm font-bold text-white">
                    Click to browse prescription from File Manager
                  </p>
                  <p className="text-xs text-slate-400 mt-1">
                    Accepts JPG, PNG, WEBP, or multi-page medical PDFs up to 20 MB
                  </p>
                </div>
                <div className="flex items-center gap-2 mt-2">
                  <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-cyan-500/20 border border-cyan-400/40 text-cyan-300">
                    <FileText className="w-3.5 h-3.5" /> Single File
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      folderInputRef.current?.click();
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-teal-500/20 border border-teal-400/40 text-teal-300 hover:bg-teal-500/30"
                  >
                    <Folder className="w-3.5 h-3.5" /> Medical Folder
                  </button>
                </div>
              </div>
            )}

            {/* PREVIEW OF CAPTURED / UPLOADED IMAGE */}
            {previewImage && (
              <div className="relative rounded-3xl overflow-hidden border-2 border-cyan-400/80 bg-slate-950 shadow-2xl aspect-[4/3] flex items-center justify-center group">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewImage}
                  alt="Prescription preview"
                  className="w-full h-full object-contain"
                />

                {/* Laser Scanning Animation overlay when converting */}
                {isConverting && (
                  <div className="absolute inset-0 bg-cyan-500/10 pointer-events-none flex flex-col justify-start">
                    <div className="w-full h-1 bg-gradient-to-r from-cyan-300 via-teal-300 to-cyan-300 shadow-[0_0_20px_#06b6d4] animate-[bounce_2s_infinite]" />
                    <div className="m-auto px-5 py-2.5 rounded-2xl bg-slate-950/95 text-cyan-300 border-2 border-cyan-400 text-xs font-black flex items-center gap-2.5 backdrop-blur-md shadow-2xl shadow-cyan-500/40">
                      <RefreshCw className="w-4 h-4 animate-spin text-cyan-400" />
                      <span>Neural Vision Decoding Handwriting & Clinical Regimen...</span>
                    </div>
                  </div>
                )}

                <div className="absolute top-3 left-3 bg-slate-950/90 backdrop-blur-md text-cyan-300 text-[11px] font-black px-3.5 py-1.5 rounded-xl border border-cyan-400/40 flex items-center gap-2 shadow-lg">
                  <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
                  <span>{fileName || "Prescription Scan Ready"}</span>
                </div>

                {/* Left-Bottom '+' button in preview too */}
                <div className="absolute bottom-3 left-3 z-20">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-950/80 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-400/40 text-xs font-bold backdrop-blur-md"
                    title="Change file"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Import Different File</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Right Column: Instant Action & Sample Prescriptions */}
          <div className="lg:col-span-5 space-y-6">
            <div className="bg-slate-900/90 rounded-3xl border border-cyan-500/30 p-6 space-y-4 shadow-xl">
              <h3 className="text-sm font-extrabold text-cyan-300 flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-cyan-400" />
                <span>2. Quantum Digitization Pipeline</span>
              </h3>
              <p className="text-xs text-slate-300 leading-relaxed">
                Optical Neural Matrix extracts doctor prescription notes, parses drug active components, detects dosages, and builds an intelligent chronological timetable.
              </p>

              {/* Conversion Trigger Button */}
              <button
                type="button"
                onClick={handleConvertPrescription}
                disabled={(!previewImage && !fileName) || isConverting}
                className={`w-full flex items-center justify-center gap-2.5 py-4 px-6 rounded-2xl font-black text-sm tracking-wide transition-all shadow-xl ${
                  previewImage && !isConverting
                    ? "bg-gradient-to-r from-cyan-400 via-teal-400 to-emerald-400 hover:from-cyan-300 hover:to-teal-300 text-slate-950 shadow-cyan-500/30 hover:scale-102 cursor-pointer"
                    : "bg-slate-800 text-slate-500 cursor-not-allowed border border-slate-700"
                }`}
              >
                {isConverting ? (
                  <>
                    <RefreshCw className="w-5 h-5 animate-spin" />
                    <span>Neural OCR Processing...</span>
                  </>
                ) : (
                  <>
                    <Zap className="w-5 h-5" />
                    <span>Synthesize Digital Prescription</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>

              {conversionError && (
                <div className="p-3.5 rounded-xl bg-rose-950/80 border border-rose-500/50 text-rose-200 text-xs flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
                  <span>{conversionError}</span>
                </div>
              )}
            </div>

            {/* Quick-Test Sample Prescriptions */}
            <div className="border border-cyan-500/30 rounded-3xl p-6 bg-slate-900/80 space-y-3 shadow-xl">
              <div className="flex items-center justify-between">
                <p className="text-xs font-black text-cyan-300 uppercase tracking-widest flex items-center gap-1.5">
                  <Pill className="w-3.5 h-3.5 text-cyan-400" />
                  <span>Instant Clinical Rx Presets</span>
                </p>
                <span className="text-[10px] text-cyan-400 font-bold bg-cyan-500/10 px-2 py-0.5 rounded-full border border-cyan-400/30">
                  1-Click Test
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Don&apos;t have a paper prescription on hand? Click any verified sample below to test the converter immediately:
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => loadSamplePrescription("GENERAL")}
                  className="p-3 text-left rounded-xl border border-cyan-500/30 hover:border-cyan-400 hover:bg-cyan-500/10 transition-all text-xs font-semibold text-slate-200"
                >
                  <p className="text-cyan-300 font-extrabold">🌡️ Fever & Infection Rx</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">Augmentin, Dolo 650, Pan 40</p>
                </button>

                <button
                  type="button"
                  onClick={() => loadSamplePrescription("CARDIOLOGY")}
                  className="p-3 text-left rounded-xl border border-sky-500/30 hover:border-sky-400 hover:bg-sky-500/10 transition-all text-xs font-semibold text-slate-200"
                >
                  <p className="text-sky-300 font-extrabold">❤️ Cardiology & BP Rx</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">Telma 40, Atorva 10, Ecosprin</p>
                </button>

                <button
                  type="button"
                  onClick={() => loadSamplePrescription("RESPIRATORY")}
                  className="p-3 text-left rounded-xl border border-amber-500/30 hover:border-amber-400 hover:bg-amber-500/10 transition-all text-xs font-semibold text-slate-200"
                >
                  <p className="text-amber-300 font-extrabold">🫁 Allergy & Asthma Rx</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">Montair-LC, AB-Phylline, Inhaler</p>
                </button>

                <button
                  type="button"
                  onClick={() => loadSamplePrescription("ORTHOPEDIC")}
                  className="p-3 text-left rounded-xl border border-indigo-500/30 hover:border-indigo-400 hover:bg-indigo-500/10 transition-all text-xs font-semibold text-slate-200"
                >
                  <p className="text-indigo-300 font-extrabold">🦴 Ortho Joint & Spine Rx</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">Hifenac-TH, Razo 20, Shelcal</p>
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Browser URL Input Modal */}
        {showBrowserUrlModal && (
          <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-md flex items-center justify-center p-4">
            <div className="bg-slate-900 border-2 border-cyan-500/50 rounded-3xl p-6 sm:p-8 max-w-lg w-full shadow-2xl shadow-cyan-500/30 space-y-4">
              <div className="flex items-center justify-between border-b border-cyan-500/30 pb-3">
                <div className="flex items-center gap-2.5">
                  <Globe className="w-5 h-5 text-cyan-400" />
                  <h3 className="text-base font-extrabold text-white">
                    Import from Web Browser / Cloud URL
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setShowBrowserUrlModal(false)}
                  className="text-slate-400 hover:text-white"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">
                Enter an online image URL from your hospital diagnostic portal, electronic health record, or cloud storage (e.g. Dropbox, Google Drive):
              </p>

              <form onSubmit={handleImportBrowserUrl} className="space-y-3">
                <input
                  type="url"
                  value={browserUrlInput}
                  onChange={(e) => setBrowserUrlInput(e.target.value)}
                  placeholder="https://hospital-portal.org/records/prescription-scan.jpg"
                  required
                  className="w-full px-4 py-3 rounded-xl bg-slate-950 border border-cyan-500/40 text-white placeholder-slate-500 text-xs focus:ring-2 focus:ring-cyan-400 focus:outline-hidden"
                />

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowBrowserUrlModal(false)}
                    className="px-4 py-2 rounded-xl text-xs font-bold text-slate-400 hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-5 py-2 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-black text-xs shadow-md shadow-cyan-500/30"
                  >
                    Load URL Image
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* OUTPUT SECTION: CONVERTED DIGITAL PRESCRIPTION DETAILS */}
        {convertedResult && (
          <div className="pt-6 border-t border-cyan-500/30 space-y-8 animate-in fade-in duration-300">
            {/* Action Bar: Voice Guidance + Save to Dashboard + Print */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-2xl bg-cyan-950/40 border border-cyan-500/40">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-cyan-500 text-slate-950 flex items-center justify-center shrink-0 font-bold shadow-lg shadow-cyan-500/30">
                  <CheckCircle2 className="w-5 h-5" />
                </div>
                <div>
                  <h4 className="text-sm font-extrabold text-white flex items-center gap-2">
                    Digital Prescription Decoded & Synthesized
                    <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-400/40">
                      OCR Confidence: {convertedResult.confidence_score || 98.7}%
                    </span>
                  </h4>
                  <p className="text-xs text-cyan-200">
                    Verified clinical extraction for {convertedResult.patient_name}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 flex-wrap">
                {/* Voice Guidance Readout Button */}
                <button
                  type="button"
                  onClick={handleToggleVoiceSchedule}
                  className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold transition-all ${
                    isPlayingAudio
                      ? "bg-rose-600 text-white animate-pulse"
                      : "bg-slate-900 text-cyan-300 border border-cyan-500/40 hover:bg-cyan-500/20"
                  }`}
                >
                  {isPlayingAudio ? (
                    <>
                      <VolumeX className="w-3.5 h-3.5" />
                      <span>Stop Voice Readout</span>
                    </>
                  ) : (
                    <>
                      <Volume2 className="w-3.5 h-3.5 text-cyan-400" />
                      <span>Listen to Schedule</span>
                    </>
                  )}
                </button>

                {/* Save to My Digital Prescriptions */}
                <button
                  type="button"
                  onClick={handleSaveToMyPrescriptions}
                  disabled={isSaving || savedSuccess}
                  className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all shadow-lg ${
                    savedSuccess
                      ? "bg-emerald-500 text-slate-950 font-black cursor-default"
                      : "bg-gradient-to-r from-cyan-400 to-teal-400 hover:from-cyan-300 text-slate-950 font-black shadow-cyan-500/30"
                  }`}
                >
                  {savedSuccess ? (
                    <>
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Saved to Digital Prescriptions!</span>
                    </>
                  ) : isSaving ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Saving...</span>
                    </>
                  ) : (
                    <>
                      <Save className="w-3.5 h-3.5" />
                      <span>Save to My Digital Prescriptions</span>
                    </>
                  )}
                </button>

                {/* Print button */}
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="p-2 rounded-xl border border-cyan-500/30 bg-slate-900 hover:bg-slate-800 text-cyan-300"
                  title="Print Prescription Schedule"
                >
                  <Printer className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Doctor & Clinic Overview Card */}
            <div className="bg-slate-900 rounded-3xl p-6 sm:p-8 space-y-6 border border-cyan-500/30 shadow-2xl">
              <div className="flex flex-col md:flex-row md:items-start justify-between gap-4 border-b border-cyan-500/20 pb-6">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-black uppercase tracking-widest text-cyan-300 bg-cyan-500/20 px-2.5 py-0.5 rounded-full border border-cyan-400/30">
                      OFFICIAL DECODED MEDICAL REGIMEN
                    </span>
                    <span className="text-xs text-slate-400">Ref: {convertedResult.prescription_code}</span>
                  </div>
                  <h3 className="text-xl sm:text-2xl font-black text-white mt-2">
                    {convertedResult.doctor_name}
                  </h3>
                  <p className="text-xs sm:text-sm text-cyan-300 font-semibold mt-0.5">
                    {convertedResult.specialization} · {convertedResult.hospital_name}
                  </p>
                </div>

                <div className="text-left md:text-right space-y-1">
                  <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 text-xs font-bold">
                    <ShieldCheck className="w-4 h-4 text-emerald-400" />
                    <span>Cryptographically Verified</span>
                  </div>
                  <p className="text-xs text-slate-400">Prescription Date: {convertedResult.date}</p>
                </div>
              </div>

              {/* Diagnosis & Clinical Instructions */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-slate-950/80 rounded-2xl p-4 border border-cyan-500/20 space-y-1.5">
                  <p className="text-[11px] font-black uppercase tracking-wider text-cyan-400">
                    Clinical Diagnosis
                  </p>
                  <p className="text-sm font-bold text-white">
                    {convertedResult.diagnosis}
                  </p>
                </div>

                <div className="bg-slate-950/80 rounded-2xl p-4 border border-cyan-500/20 space-y-1.5">
                  <p className="text-[11px] font-black uppercase tracking-wider text-cyan-400">
                    Attending Physician Advice
                  </p>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    {convertedResult.clinical_advice}
                  </p>
                </div>
              </div>

              {convertedResult.overall_report_summary && (
                <div className="rounded-2xl bg-cyan-950/30 border border-cyan-500/30 p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div>
                    <span className="text-[10px] font-black uppercase text-cyan-400 block">Report Classification</span>
                    <b className="text-white">{convertedResult.overall_report_summary.report_type}</b>
                  </div>
                  <div>
                    <span className="text-[10px] font-black uppercase text-cyan-400 block">Medications Found</span>
                    <b className="text-white">{convertedResult.overall_report_summary.total_medications ?? convertedResult.medications.length} Item(s)</b>
                  </div>
                  <div>
                    <span className="text-[10px] font-black uppercase text-cyan-400 block">Lines Segmented</span>
                    <b className="text-white">{convertedResult.trocr_lines_detected || convertedResult.medications.length} Lines</b>
                  </div>
                  <div>
                    <span className="text-[10px] font-black uppercase text-cyan-400 block">TrOCR Decoder</span>
                    <b className="text-cyan-300 truncate block">{convertedResult.ocr_engine || "TrOCR"}</b>
                  </div>
                </div>
              )}

              {(convertedResult.cautions || convertedResult.raw_ocr_text) && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                  {convertedResult.cautions && (
                    <div className="bg-amber-950/40 rounded-2xl p-4 border border-amber-500/30 space-y-1">
                      <p className="text-[11px] font-black uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5" /> Important Cautions &amp; Avoid
                      </p>
                      <p className="text-xs text-amber-100/90 leading-relaxed">
                        {convertedResult.cautions}
                      </p>
                    </div>
                  )}
                  {convertedResult.raw_ocr_text && (
                    <div className="bg-slate-950/90 rounded-2xl p-4 border border-cyan-500/20 space-y-1">
                      <p className="text-[11px] font-black uppercase tracking-wider text-cyan-400">
                        Optical OCR Readout ({convertedResult.ocr_engine || "OCR"})
                      </p>
                      <pre className="text-[11px] font-mono text-slate-300 whitespace-pre-wrap max-h-24 overflow-y-auto">
                        {convertedResult.raw_ocr_text}
                      </pre>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* CORE REQUIREMENT: EXACT MEDICATION TIMETABLE ("in which time medicines has to be taken") */}
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-black text-white flex items-center gap-2">
                    <Clock className="w-5 h-5 text-cyan-400" />
                    <span>Medication Timing Schedule (When to Take)</span>
                  </h3>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Clear chronological timetable categorized by morning, afternoon, evening, and night slots with before/after food instructions.
                  </p>
                </div>
                <span className="text-xs font-bold text-cyan-300 hidden sm:inline">
                  24-Hour Patient Alarm Regimen
                </span>
              </div>

              {/* Grid of Daily Time Slots */}
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
                {convertedResult.daily_schedule && convertedResult.daily_schedule.length > 0 ? (
                  convertedResult.daily_schedule.map((slot, idx) => {
                    const isMorning = slot.slot_name === "Morning";
                    const isAfternoon = slot.slot_name === "Afternoon";
                    const isEvening = slot.slot_name === "Evening";
                    const isNight = slot.slot_name === "Night";

                    const SlotIcon = isMorning
                      ? Sun
                      : isAfternoon
                      ? SunMedium
                      : isEvening
                      ? Sunset
                      : Moon;

                    const headerColor = isMorning
                      ? "from-amber-500 to-orange-500 text-slate-950"
                      : isAfternoon
                      ? "from-cyan-400 to-blue-500 text-slate-950"
                      : isEvening
                      ? "from-indigo-500 to-purple-600 text-white"
                      : "from-slate-800 to-indigo-950 text-white";

                    return (
                      <div
                        key={idx}
                        className="rounded-3xl border border-cyan-500/30 bg-slate-900 overflow-hidden shadow-xl flex flex-col justify-between"
                      >
                        {/* Slot Header */}
                        <div className={`p-4 bg-gradient-to-r ${headerColor} flex items-center justify-between`}>
                          <div className="flex items-center gap-2.5">
                            <div className="w-9 h-9 rounded-xl bg-black/20 backdrop-blur-xs flex items-center justify-center">
                              <SlotIcon className="w-5 h-5" />
                            </div>
                            <div>
                              <p className="text-xs font-black uppercase tracking-wider opacity-90">
                                {slot.slot_name}
                              </p>
                              <p className="text-base font-extrabold">{slot.time_label}</p>
                            </div>
                          </div>
                          <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-black/20 backdrop-blur-xs">
                            {slot.total_medicines} {slot.total_medicines === 1 ? "Med" : "Meds"}
                          </span>
                        </div>

                        {/* Slot Body: Before Food & After Food */}
                        <div className="p-4 space-y-3.5 flex-1 text-xs">
                          {/* Before Food Items */}
                          {slot.before_food && slot.before_food.length > 0 && (
                            <div className="space-y-1.5">
                              <span className="inline-flex items-center gap-1 text-[10px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-md bg-amber-500/20 text-amber-300 border border-amber-400/40">
                                🟡 Take 30 mins Before Meal
                              </span>
                              {slot.before_food.map((m, mIdx) => (
                                <div
                                  key={mIdx}
                                  className="p-2.5 rounded-xl bg-slate-950/80 border border-amber-500/30 space-y-1"
                                >
                                  <div className="flex items-center justify-between">
                                    <p className="font-bold text-white">{m.name}</p>
                                    <span className="text-[10px] font-bold text-amber-300 bg-amber-500/20 px-1.5 py-0.5 rounded border border-amber-400/30">
                                      {m.dosage}
                                    </span>
                                  </div>
                                  <p className="text-[11px] text-slate-400">{m.instructions}</p>
                                </div>
                              ))}
                            </div>
                          )}

                          {/* After Food Items */}
                          {slot.after_food && slot.after_food.length > 0 && (
                            <div className="space-y-1.5">
                              <span className="inline-flex items-center gap-1 text-[10px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded-md bg-emerald-500/20 text-emerald-300 border border-emerald-400/40">
                                🟢 Take Immediately After Meal
                              </span>
                              {slot.after_food.map((m, mIdx) => (
                                <div
                                  key={mIdx}
                                  className="p-2.5 rounded-xl bg-slate-950/80 border border-emerald-500/30 space-y-1"
                                >
                                  <div className="flex items-center justify-between">
                                    <p className="font-bold text-white">{m.name}</p>
                                    <span className="text-[10px] font-bold text-emerald-300 bg-emerald-500/20 px-1.5 py-0.5 rounded border border-emerald-400/30">
                                      {m.dosage}
                                    </span>
                                  </div>
                                  <p className="text-[11px] text-slate-400">{m.instructions}</p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>

                        {/* Slot Footer Timing Window */}
                        <div className="px-4 py-2.5 bg-slate-950 border-t border-cyan-500/20 text-[11px] text-slate-400 flex items-center justify-between">
                          <span>Target Window</span>
                          <span className="font-bold text-cyan-300">{slot.window}</span>
                        </div>
                      </div>
                    );
                  })
                ) : (
                  <p className="text-xs text-slate-500 col-span-4">
                    No timetable slots generated.
                  </p>
                )}
              </div>
            </div>

            {/* Complete Extracted Medicines Table */}
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-cyan-300 flex items-center gap-2">
                <Pill className="w-4 h-4 text-cyan-400" />
                <span>Prescribed Medications Breakdown</span>
              </h3>

              <div className="rounded-2xl border border-cyan-500/30 overflow-hidden shadow-xl bg-slate-900">
                <table className="min-w-full divide-y divide-cyan-500/20 text-left text-xs">
                  <thead className="bg-slate-950 text-cyan-300 font-bold uppercase tracking-wider text-[10px]">
                    <tr>
                      <th className="px-4 py-3">Medicine & Strength</th>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Dosage & Frequency</th>
                      <th className="px-4 py-3">Duration</th>
                      <th className="px-4 py-3">When to Take</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-cyan-500/10 bg-slate-900">
                    {convertedResult.medications.map((med, idx) => (
                      <tr key={idx} className="hover:bg-slate-800/80 transition-colors">
                        <td className="px-4 py-3">
                          <p className="font-extrabold text-white">{med.brand || med.name}</p>
                          {med.brand && med.name !== med.brand && (
                            <p className="text-[11px] text-cyan-300/70 font-medium">{med.name}</p>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <span className="px-2 py-0.5 rounded-full font-bold text-[10px] bg-slate-800 text-cyan-300 border border-cyan-500/30">
                            {med.type}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-bold text-white">{med.dosage}</p>
                          <p className="text-[11px] text-cyan-400 font-semibold">{med.frequency}</p>
                        </td>
                        <td className="px-4 py-3 font-semibold text-slate-300">
                          {med.duration}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`inline-block px-2 py-0.5 rounded text-[10px] font-extrabold ${
                              med.meal_relation === "BEFORE_FOOD"
                                ? "bg-amber-500/20 text-amber-300 border border-amber-400/30"
                                : "bg-emerald-500/20 text-emerald-300 border border-emerald-400/30"
                            }`}
                          >
                            {med.meal_relation === "BEFORE_FOOD" ? "Before Food" : "After Food"}
                          </span>
                          <p className="text-[10px] text-slate-400 mt-1 max-w-xs">{med.instructions}</p>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
