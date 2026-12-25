"use client";

import React from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, PhoneCall } from "lucide-react";

interface EmergencyButtonProps {
  className?: string;
  variant?: "banner" | "button";
}

export default function EmergencyButton({
  className = "",
  variant = "banner",
}: EmergencyButtonProps) {
  if (variant === "button") {
    return (
      <Link
        href="/emergency"
        className={`inline-flex items-center justify-center gap-2 px-6 py-3 rounded-2xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-sm tracking-wide shadow-md shadow-rose-500/25 transition-all duration-200 hover:scale-[1.02] active:scale-[0.98] emergency-glow ${className}`}
      >
        <PhoneCall className="w-4 h-4 animate-bounce" />
        <span>GET EMERGENCY HELP</span>
      </Link>
    );
  }

  return (
    <div
      className={`rounded-2xl border-2 border-rose-200 bg-gradient-to-br from-rose-50/90 via-red-50/50 to-orange-50/40 p-5 text-center shadow-xs transition-all duration-300 hover:border-rose-300 ${className}`}
    >
      <div className="flex items-center justify-center gap-2 text-rose-700 font-extrabold text-sm uppercase tracking-wider">
        <span className="flex h-2.5 w-2.5 relative">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-rose-600"></span>
        </span>
        <AlertTriangle className="w-4 h-4 text-rose-600" />
        <span>EMERGENCY ASSISTANCE</span>
      </div>

      <p className="mt-1.5 text-xs text-rose-800/80 font-medium max-w-sm mx-auto">
        Immediate 24/7 routing to nearby trauma centers, ambulance hotlines & emergency response. No login required.
      </p>

      <div className="mt-4">
        <Link
          href="/emergency"
          className="inline-flex items-center justify-center gap-2 w-full sm:w-auto px-6 py-3 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-sm tracking-wide shadow-md shadow-rose-600/30 transition-all duration-200 hover:scale-[1.02] active:scale-[0.98]"
        >
          <PhoneCall className="w-4 h-4 animate-pulse" />
          <span>GET EMERGENCY HELP</span>
          <ArrowRight className="w-4 h-4 ml-1" />
        </Link>
      </div>
    </div>
  );
}
