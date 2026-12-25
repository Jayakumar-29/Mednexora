"use client";

import React, { useEffect, useState } from "react";
import {
  MapPin,
  Navigation,
  Compass,
  AlertCircle,
  CheckCircle2,
  Building,
  ArrowRight,
  Loader2,
} from "lucide-react";
import { api } from "@/services/api";
import { setStoredLocation } from "@/lib/auth";

interface LocationPermissionProps {
  onLocationConfirmed: (locationName: string, lat: number, lon: number) => void;
  isModal?: boolean;
  onClose?: () => void;
}

// Preset popular regional coordinates with accurate postal pincodes
const POPULAR_LOCATIONS = [
  { name: "Nellore, Andhra Pradesh - 524001", lat: 14.4426, lon: 79.9865 },
  { name: "Peelamedu, Coimbatore - 641004", lat: 11.0250, lon: 77.0120 },
  { name: "Coimbatore, Tamil Nadu - 641001", lat: 11.0168, lon: 76.9558 },
  { name: "Chennai, Tamil Nadu - 600001", lat: 13.0827, lon: 80.2707 },
  { name: "Bengaluru, Karnataka - 560001", lat: 12.9716, lon: 77.5946 },
  { name: "Tirupati, Andhra Pradesh - 517501", lat: 13.6288, lon: 79.4192 },
  { name: "Kochi, Kerala - 682001", lat: 9.9312, lon: 76.2673 },
  { name: "Madurai, Tamil Nadu - 625001", lat: 9.9252, lon: 78.1198 },
];

export default function LocationPermission({
  onLocationConfirmed,
  isModal = false,
  onClose,
}: LocationPermissionProps) {
  const [mode, setMode] = useState<"choose" | "manual">("choose");
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [manualAddress, setManualAddress] = useState("");
  const [suggestions, setSuggestions] = useState<Array<{ place_id: string; text: string }>>([]);

  useEffect(() => {
    const input = manualAddress.trim();
    if (input.length < 3) { setSuggestions([]); return; }
    const timer = window.setTimeout(() => {
      api.autocompleteLocation(input).then((result) => setSuggestions(result.suggestions)).catch(() => setSuggestions([]));
    }, 300);
    return () => window.clearTimeout(timer);
  }, [manualAddress]);

  // Request browser geolocation
  const handleAllowLocation = () => {
    setLoading(true);
    setErrorMessage(null);

    if (!navigator.geolocation) {
      setErrorMessage("Geolocation is not supported by your browser. Please enter your location manually.");
      setMode("manual");
      setLoading(false);
      return;
    }

    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const lat = position.coords.latitude;
        const lon = position.coords.longitude;
        const locationName = `Detected Location (${lat.toFixed(3)}, ${lon.toFixed(3)})`;

        try {
          // Save in backend
          await api.updateLocation({
            latitude: lat,
            longitude: lon,
            address: locationName,
            accuracy: position.coords.accuracy,
            timestamp: position.timestamp,
          });

          // Cache in local storage
          setStoredLocation({ latitude: lat, longitude: lon, name: locationName });
          onLocationConfirmed(locationName, lat, lon);
        } catch (err: any) {
          console.warn("Could not sync location to backend, proceeding with local coords:", err);
          setStoredLocation({ latitude: lat, longitude: lon, name: locationName });
          onLocationConfirmed(locationName, lat, lon);
        } finally {
          setLoading(false);
        }
      },
      (error) => {
        setLoading(false);
        let msg = "Location permission denied or unavailable.";
        if (error.code === error.PERMISSION_DENIED) {
          msg = "Location permission is required for accurate nearby hospital discovery. You can also search for a location manually.";
        } else if (error.code === error.TIMEOUT) {
          msg = "Location request timed out. Please enter your location manually.";
        }
        setErrorMessage(msg);
        setMode("manual");
      },
      { timeout: 10000, enableHighAccuracy: true }
    );
  };

  // Submit manual location
  const handleManualLocationSubmit = async (lat: number, lon: number, name: string) => {
    setLoading(true);
    setErrorMessage(null);

    try {
      await api.updateLocation({
        latitude: lat,
        longitude: lon,
        address: name,
      });

      setStoredLocation({ latitude: lat, longitude: lon, name });
      onLocationConfirmed(name, lat, lon);
    } catch (err) {
      console.warn("Could not sync manual location to backend:", err);
      setStoredLocation({ latitude: lat, longitude: lon, name });
      onLocationConfirmed(name, lat, lon);
    } finally {
      setLoading(false);
    }
  };

  const handleCustomTextSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualAddress.trim()) {
      setErrorMessage("Please enter an address or city name.");
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const normalizedAddress = manualAddress.trim();
      const coordinateMatch = normalizedAddress.match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$/);
      if (coordinateMatch) {
        const lat = Number(coordinateMatch[1]);
        const lon = Number(coordinateMatch[2]);
        if (lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
          await handleManualLocationSubmit(lat, lon, `Dropped pin (${lat.toFixed(4)}, ${lon.toFixed(4)})`);
          return;
        }
      }
      const location = await api.geocodeLocation(normalizedAddress);
      await handleManualLocationSubmit(location.latitude, location.longitude, location.address);
    } catch (err: any) {
      setErrorMessage(err.message || "We could not find that place. Try adding the city and state, or paste latitude, longitude.");
    } finally {
      setLoading(false);
    }
  };

  const content = (
    <div className="bg-white rounded-3xl p-6 sm:p-8 max-w-lg w-full shadow-xl border border-slate-100 text-center">
      {/* Icon */}
      <div className="w-16 h-16 rounded-2xl bg-sky-50 text-sky-600 flex items-center justify-center mx-auto mb-5 shadow-inner">
        <Compass className="w-8 h-8 animate-spin-slow stroke-[2]" />
      </div>

      {mode === "choose" ? (
        <>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">
            Enable Location Access
          </h2>
          <p className="mt-2 text-sm text-slate-500 leading-relaxed max-w-sm mx-auto">
            MedNexora requires your location to calculate accurate distances, recommend the nearest specialized hospitals, and route emergencies.
          </p>

          {errorMessage && (
            <div className="mt-4 p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-center gap-2 text-left">
              <AlertCircle className="w-4 h-4 shrink-0 text-amber-600" />
              <span>{errorMessage}</span>
            </div>
          )}

          <div className="mt-8 space-y-3">
            <button
              type="button"
              onClick={handleAllowLocation}
              disabled={loading}
              className="w-full py-3.5 px-6 rounded-2xl bg-gradient-to-r from-sky-600 to-teal-600 hover:from-sky-700 hover:to-teal-700 text-white font-bold text-sm shadow-md shadow-sky-600/20 transition-all duration-200 flex items-center justify-center gap-2 hover:scale-[1.01] active:scale-[0.99] disabled:opacity-70"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Requesting Browser Permission...</span>
                </>
              ) : (
                <>
                  <Navigation className="w-4 h-4" />
                  <span>Allow Location (Browser GPS)</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                setErrorMessage(null);
                setMode("manual");
              }}
              disabled={loading}
              className="w-full py-3.5 px-6 rounded-2xl bg-slate-100 hover:bg-slate-200/80 text-slate-700 font-semibold text-sm transition-colors flex items-center justify-center gap-2"
            >
              <MapPin className="w-4 h-4 text-slate-500" />
              <span>Enter Location Manually</span>
            </button>
          </div>

          <p className="mt-5 text-[11px] text-slate-400">
            🔒 Your coordinates are only used locally to calculate proximity to medical facilities.
          </p>
        </>
      ) : (
        <>
          <div className="flex items-center justify-between mb-4">
            <button
              type="button"
              onClick={() => setMode("choose")}
              className="text-xs text-sky-600 font-semibold hover:underline"
            >
              ← Back to Auto-Detect
            </button>
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
              Manual Setup
            </span>
          </div>

          <h2 className="text-xl font-bold text-slate-900 tracking-tight">
            Select or Enter Your City
          </h2>
          <p className="mt-1 text-xs text-slate-500 mb-5">
            Choose a hub, or search a city, area, landmark, full address, or a latitude/longitude pin.
          </p>

          {/* Quick Preset Buttons */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-5 text-left">
            {POPULAR_LOCATIONS.map((loc) => (
              <button
                key={loc.name}
                type="button"
                onClick={() => handleManualLocationSubmit(loc.lat, loc.lon, loc.name)}
                disabled={loading}
                className="p-3 rounded-xl border border-slate-200 hover:border-sky-500 hover:bg-sky-50/50 transition-all duration-200 text-left group"
              >
                <p className="text-xs font-bold text-slate-800 group-hover:text-sky-700 flex items-center gap-1.5">
                  <Building className="w-3.5 h-3.5 text-slate-400 group-hover:text-sky-600" />
                  {loc.name.split(",")[0]}
                </p>
                <p className="text-[10px] text-slate-400 mt-0.5">{loc.name.split(",")[1]}</p>
              </button>
            ))}
          </div>

          {/* Custom Input Form */}
          <form onSubmit={handleCustomTextSubmit} className="space-y-3">
            <div className="relative">
              <label htmlFor="manual-location" className="mb-1.5 block text-left text-[11px] font-bold uppercase tracking-wider text-slate-500">Search location</label>
              <input
                id="manual-location"
                type="text"
                value={manualAddress}
                onChange={(e) => setManualAddress(e.target.value)}
                placeholder="e.g. Peelamedu, Coimbatore or 11.0185, 76.9792"
                className="w-full px-4 py-3 rounded-xl border border-slate-300 text-sm text-slate-800 placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-sky-500 focus:border-sky-500"
              />
              {suggestions.length > 0 && <div className="absolute z-10 mt-1 w-full overflow-hidden rounded-xl border border-slate-200 bg-white text-left shadow-lg">{suggestions.map((suggestion) => <button key={suggestion.place_id} type="button" onClick={() => { setManualAddress(suggestion.text); setSuggestions([]); }} className="block w-full px-4 py-2.5 text-left text-xs text-slate-700 hover:bg-sky-50">{suggestion.text}</button>)}</div>}
            </div>

            <button
              type="submit"
              disabled={loading || !manualAddress.trim()}
              className="w-full py-3 px-4 rounded-xl bg-sky-600 hover:bg-sky-700 text-white font-bold text-xs shadow-xs transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <>
                  <span>Find hospitals near this place</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </>
              )}
            </button>
          </form>
          <p className="mt-3 text-left text-[11px] leading-relaxed text-slate-400">Your location is resolved only when you submit it, then used to calculate nearby hospital distances.</p>
        </>
      )}

      {isModal && onClose && (
        <button
          type="button"
          onClick={onClose}
          className="mt-4 text-xs text-slate-400 hover:text-slate-600"
        >
          Cancel
        </button>
      )}
    </div>
  );

  if (isModal) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-200">
        {content}
      </div>
    );
  }

  return (
    <div className="min-h-[80vh] flex items-center justify-center p-4">
      {content}
    </div>
  );
}
