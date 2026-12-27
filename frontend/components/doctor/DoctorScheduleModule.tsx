"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Calendar, Clock, Plus, RefreshCw, Trash2 } from "lucide-react";
import { api } from "@/services/api";

interface DoctorScheduleModuleProps {
  onScheduleChanged?: () => void;
}

export default function DoctorScheduleModule({ onScheduleChanged }: DoctorScheduleModuleProps) {
  const [calendarData, setCalendarData] = useState<any>(null);
  const [viewMode, setViewMode] = useState<"DAILY" | "WEEKLY" | "MONTHLY">("WEEKLY");
  const [selectedDate, setSelectedDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [freeWindows, setFreeWindows] = useState<Array<{ start_time: string; end_time: string; label: string }>>([
    { start_time: "09:30", end_time: "12:30", label: "Morning OPD Free Time" },
  ]);
  const [newWindow, setNewWindow] = useState({ start_time: "16:00", end_time: "18:30", label: "Evening Free Time" });
  const [applyDays, setApplyDays] = useState(1);
  const [dutyStatus, setDutyStatus] = useState("AVAILABLE");
  const [maxWorkload, setMaxWorkload] = useState(30);
  const [durations, setDurations] = useState({
    "General Consultation": 10,
    "Follow-up": 5,
    "Detailed Consultation": 15,
  });
  const [breaks, setBreaks] = useState<Array<{ start_time: string; end_time: string; label: string }>>([]);
  const [newBreak, setNewBreak] = useState({ start_time: "16:00", end_time: "16:15", label: "Evening Break" });
  const [holidayForm, setHolidayForm] = useState({ holiday_date: new Date().toISOString().slice(0, 10), title: "" });
  const [leaveForm, setLeaveForm] = useState({ leave_start: "", leave_end: "" });
  const [conflicts, setConflicts] = useState<any[]>([]);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadCalendar = useCallback(async () => {
    try {
      const res = await api.getDoctorScheduleCalendar(undefined, 30);
      setCalendarData(res);
      if (res.breaks?.length) {
        setBreaks(res.breaks.map((b: any) => ({ start_time: b.start_time, end_time: b.end_time, label: b.label })));
      }
    } catch (err: any) {
      setNotice(err.message || "Could not load schedule calendar.");
    }
  }, []);

  useEffect(() => {
    loadCalendar();
  }, [loadCalendar]);

  const handleSaveSchedule = async () => {
    const validWins = freeWindows.filter((w) => w.start_time && w.end_time && w.end_time > w.start_time);
    if (validWins.length === 0) {
      setNotice("Please add at least one valid Free Time window (End Time must be after Start Time).");
      return;
    }
    const sortedWins = [...validWins].sort((a, b) => a.start_time.localeCompare(b.start_time));
    setSaving(true);
    setConflicts([]);
    try {
      const res = await api.updateDoctorSchedule({
        available_date: selectedDate,
        start_time: sortedWins[0].start_time,
        end_time: sortedWins[sortedWins.length - 1].end_time,
        free_windows: sortedWins,
        apply_days: applyDays,
        consultation_minutes: durations["General Consultation"] || 10,
        consultation_durations: durations,
        max_workload: maxWorkload,
        emergency_duty: dutyStatus === "EMERGENCY_DUTY",
        temporary_unavailability: dutyStatus === "UNAVAILABLE" || dutyStatus === "ON_LEAVE",
        leave_start: leaveForm.leave_start || undefined,
        leave_end: leaveForm.leave_end || undefined,
        breaks,
      });
      setConflicts(res.conflicts || []);
      setNotice(
        `Free-time schedule published (${applyDays} day(s) starting ${selectedDate}). Generated ${res.slots_generated || 0} slots.` +
          (res.conflicts_identified ? ` ${res.conflicts_identified} conflict(s) detected & patients notified.` : "")
      );
      await loadCalendar();
      if (onScheduleChanged) onScheduleChanged();
    } catch (err: any) {
      setNotice(err.message || "Failed to update schedule.");
    } finally {
      setSaving(false);
    }
  };

  const handleAddHoliday = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!holidayForm.title.trim()) return;
    try {
      const res = await api.addDoctorHoliday(holidayForm);
      setNotice(`Holiday added (${res.conflicts_notified || 0} patient(s) notified).`);
      setHolidayForm({ ...holidayForm, title: "" });
      await loadCalendar();
      if (onScheduleChanged) onScheduleChanged();
    } catch (err: any) {
      setNotice(err.message || "Failed to add holiday.");
    }
  };

  const handleDeleteHoliday = async (id: number) => {
    await api.deleteDoctorHoliday(id);
    await loadCalendar();
  };

  const daysList: any[] = calendarData?.calendar_days || [];
  const visibleDays =
    viewMode === "DAILY"
      ? daysList.filter((d) => d.date === selectedDate)
      : viewMode === "WEEKLY"
      ? daysList.slice(0, 7)
      : daysList;
  const selectedDayData = daysList.find((d) => d.date === selectedDate);

  return (
    <div className="space-y-5">
      {notice && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-bold text-emerald-900 flex justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="underline">Dismiss</button>
        </div>
      )}

      {conflicts.length > 0 && (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 space-y-2">
          <div className="flex items-center gap-2 text-amber-900 font-black text-xs">
            <AlertTriangle className="w-4 h-4" />
            <span>Scheduling Conflicts Detected ({conflicts.length})</span>
          </div>
          {conflicts.map((c, idx) => (
            <div key={idx} className="bg-white rounded-xl p-2.5 text-xs border border-amber-200 flex justify-between">
              <span><b>{c.patient_name}</b> ({c.appointment_code}): {c.reason}</span>
              <span className="text-amber-700 font-bold">Notified</span>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left: Hours, Breaks, Leave & Holidays Editor */}
        <div className="lg:col-span-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h2 className="text-sm font-black text-slate-900">Availability &amp; Slot Generator</h2>
              <p className="text-[11px] text-slate-500">{calendarData?.hospital_name || "Hospital"} · Synchronized with booking &amp; AI wait predictions</p>
            </div>
            <Clock className="w-4 h-4 text-teal-600" />
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="font-bold text-slate-600">
              Target Date
              <input type="date" value={selectedDate} onChange={(e) => setSelectedDate(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5" />
            </label>
            <label className="font-bold text-slate-600">
              Clinical Status
              <select value={dutyStatus} onChange={(e) => setDutyStatus(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5">
                <option value="AVAILABLE">Available</option>
                <option value="EMERGENCY_DUTY">Emergency Duty</option>
                <option value="UNAVAILABLE">Temporary Unavailable</option>
                <option value="ON_LEAVE">On Leave</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-3 gap-2.5 text-xs">
            <label className="font-bold text-slate-600">
              Publish Span
              <select value={applyDays} onChange={(e) => setApplyDays(Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-300 px-2 py-1.5 bg-white">
                <option value={1}>Selected Date (1 Day)</option>
                <option value={3}>Next 3 Days</option>
                <option value={7}>Next 7 Days</option>
                <option value={14}>Next 14 Days</option>
              </select>
            </label>
            <label className="font-bold text-slate-600">
              Max Patients/Day
              <input type="number" value={maxWorkload} onChange={(e) => setMaxWorkload(Number(e.target.value))} className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-1.5" />
            </label>
            <div className="rounded-xl bg-teal-50 border border-teal-200 px-2.5 py-1.5 flex flex-col justify-center">
              <span className="text-[10px] font-bold text-teal-800 uppercase">Slot Mode</span>
              <span className="text-[11px] font-black text-slate-900">Doctor Inputs Only</span>
            </div>
          </div>

          <div className="rounded-2xl bg-sky-50/70 p-3 border border-sky-200 space-y-2">
            <p className="text-[11px] font-black uppercase text-sky-900">Doctor Free Time Windows</p>
            <p className="text-[10px] text-slate-600">Only exact slots inside these windows will appear to patients (no predefined slots).</p>
            {freeWindows.map((w, idx) => (
              <div key={idx} className="flex items-center gap-1.5 bg-white rounded-xl border border-sky-200 p-2 text-xs">
                <input
                  type="time"
                  value={w.start_time}
                  onChange={(e) => setFreeWindows((prev) => prev.map((x, i) => (i === idx ? { ...x, start_time: e.target.value } : x)))}
                  className="rounded-lg border border-slate-300 px-1.5 py-1 font-bold"
                />
                <span className="font-bold text-slate-400">to</span>
                <input
                  type="time"
                  value={w.end_time}
                  onChange={(e) => setFreeWindows((prev) => prev.map((x, i) => (i === idx ? { ...x, end_time: e.target.value } : x)))}
                  className="rounded-lg border border-slate-300 px-1.5 py-1 font-bold"
                />
                <input
                  type="text"
                  value={w.label}
                  onChange={(e) => setFreeWindows((prev) => prev.map((x, i) => (i === idx ? { ...x, label: e.target.value } : x)))}
                  className="flex-1 min-w-0 rounded-lg border border-slate-200 px-2 py-1 text-[11px]"
                />
                {freeWindows.length > 1 && (
                  <button type="button" onClick={() => setFreeWindows((prev) => prev.filter((_, i) => i !== idx))} className="text-rose-600 p-1">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
            <div className="flex gap-1.5 pt-1">
              <input type="time" value={newWindow.start_time} onChange={(e) => setNewWindow({ ...newWindow, start_time: e.target.value })} className="rounded-lg border border-slate-300 px-1.5 py-1 text-xs bg-white" />
              <input type="time" value={newWindow.end_time} onChange={(e) => setNewWindow({ ...newWindow, end_time: e.target.value })} className="rounded-lg border border-slate-300 px-1.5 py-1 text-xs bg-white" />
              <input type="text" value={newWindow.label} onChange={(e) => setNewWindow({ ...newWindow, label: e.target.value })} className="flex-1 rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white" />
              <button type="button" onClick={() => setFreeWindows((prev) => [...prev, newWindow])} className="px-2.5 py-1 rounded-lg bg-sky-600 text-white text-[11px] font-bold flex items-center gap-1">
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </div>
          </div>

          <div className="rounded-2xl bg-slate-50 p-3 border border-slate-200 space-y-2">
            <p className="text-[11px] font-black uppercase text-slate-700">Consultation Time Per Visit Type (Mins)</p>
            <div className="grid grid-cols-1 gap-1.5 text-xs">
              {Object.entries(durations).map(([k, v]) => (
                <label key={k} className="flex items-center justify-between gap-2 bg-white px-3 py-1.5 rounded-xl border border-slate-200">
                  <span className="font-semibold text-slate-800">
                    {k === "General Consultation" ? "Consultation (Standard)" : k === "Follow-up" ? "Follow-up Visit" : "Detailed Specialist Review"}
                  </span>
                  <div className="flex items-center gap-1">
                    <input
                      type="number"
                      min={5}
                      max={90}
                      value={v}
                      onChange={(e) => setDurations((prev) => ({ ...prev, [k]: Number(e.target.value) }))}
                      className="w-14 text-center font-bold border border-slate-300 rounded-lg py-0.5"
                    />
                    <span className="text-[10px] font-bold text-slate-500">min</span>
                  </div>
                </label>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <p className="text-[11px] font-black uppercase text-slate-700">Lunch &amp; Break Windows</p>
            {breaks.map((b, i) => (
              <div key={i} className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-1.5 text-xs">
                <span><b>{b.label}</b> ({b.start_time} – {b.end_time})</span>
                <button type="button" onClick={() => setBreaks((prev) => prev.filter((_, idx) => idx !== i))} className="text-rose-600">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
            <div className="flex gap-1.5">
              <input type="time" value={newBreak.start_time} onChange={(e) => setNewBreak({ ...newBreak, start_time: e.target.value })} className="rounded-lg border border-slate-300 px-1.5 py-1 text-xs" />
              <input type="time" value={newBreak.end_time} onChange={(e) => setNewBreak({ ...newBreak, end_time: e.target.value })} className="rounded-lg border border-slate-300 px-1.5 py-1 text-xs" />
              <input type="text" value={newBreak.label} onChange={(e) => setNewBreak({ ...newBreak, label: e.target.value })} className="flex-1 rounded-lg border border-slate-300 px-2 py-1 text-xs" />
              <button type="button" onClick={() => setBreaks((prev) => [...prev, newBreak])} className="px-2 rounded-lg bg-slate-200 hover:bg-slate-300">
                <Plus className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs">
            <label className="font-bold text-slate-600">
              Leave Start (Optional)
              <input type="date" value={leaveForm.leave_start} onChange={(e) => setLeaveForm({ ...leaveForm, leave_start: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-2 py-1.5" />
            </label>
            <label className="font-bold text-slate-600">
              Leave End (Optional)
              <input type="date" value={leaveForm.leave_end} onChange={(e) => setLeaveForm({ ...leaveForm, leave_end: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-2 py-1.5" />
            </label>
          </div>

          <button
            type="button"
            disabled={saving}
            onClick={handleSaveSchedule}
            className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-black disabled:opacity-50"
          >
            {saving ? "Generating Slots & Checking Conflicts..." : "Save Schedule & Auto-Generate Slots"}
          </button>

          {/* Holiday Manager */}
          <form onSubmit={handleAddHoliday} className="pt-3 border-t border-slate-100 space-y-2">
            <p className="text-[11px] font-black uppercase text-slate-700">Hospital / Clinic Holidays</p>
            <div className="flex gap-2">
              <input type="date" value={holidayForm.holiday_date} onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })} className="rounded-xl border border-slate-300 px-2 py-1.5 text-xs" />
              <input type="text" placeholder="Holiday title" value={holidayForm.title} onChange={(e) => setHolidayForm({ ...holidayForm, title: e.target.value })} className="flex-1 rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs" />
              <button type="submit" className="px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-bold">Block</button>
            </div>
            {(calendarData?.holidays || []).map((h: any) => (
              <div key={h.id} className="flex items-center justify-between text-xs bg-rose-50 border border-rose-200 px-3 py-1.5 rounded-xl">
                <span><b>{h.holiday_date}</b> · {h.title}</span>
                <button type="button" onClick={() => handleDeleteHoliday(h.id)} className="text-rose-700"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            ))}
          </form>
        </div>

        {/* Right: Daily / Weekly / Monthly Calendar & Slot View */}
        <div className="lg:col-span-7 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div className="flex items-center gap-2">
              <Calendar className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-black text-slate-900">Calendar &amp; Consultation Time Slots</h3>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-bold">
                {(["DAILY", "WEEKLY", "MONTHLY"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setViewMode(m)}
                    className={`px-3 py-1 rounded-lg ${viewMode === m ? "bg-white text-slate-900 shadow-xs" : "text-slate-600"}`}
                  >
                    {m}
                  </button>
                ))}
              </div>
              <button type="button" onClick={loadCalendar} className="p-2 rounded-xl border border-slate-200 text-slate-600">
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-5 gap-2.5">
            {visibleDays.map((d) => {
              const isSelected = d.date === selectedDate;
              return (
                <button
                  key={d.date}
                  type="button"
                  onClick={() => setSelectedDate(d.date)}
                  className={`p-3 rounded-2xl border text-left transition ${
                    isSelected
                      ? "border-teal-500 bg-teal-50 ring-2 ring-teal-500/20"
                      : d.status === "HOLIDAY" || d.status === "ON_LEAVE"
                      ? "border-rose-200 bg-rose-50/50"
                      : "border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <p className="text-[10px] font-bold text-slate-500">{d.day_of_week.slice(0, 3)}</p>
                  <p className="text-xs font-black text-slate-900">{d.date.slice(5)}</p>
                  <p className="text-[10px] font-bold mt-1 text-teal-800">{d.total_slots > 0 ? `${d.available_slots}/${d.total_slots} open` : "No slots published"}</p>
                  <p className="text-[9px] font-semibold text-slate-500 truncate">{d.holiday_title || (d.status === "NOT_PUBLISHED" ? "Awaiting Doctor Input" : d.status)}</p>
                </button>
              );
            })}
          </div>

          <div className="border-t border-slate-100 pt-4">
            <h4 className="text-xs font-black uppercase text-slate-700 mb-2.5">
              Generated Slots for {selectedDate} ({selectedDayData?.slots?.length || 0})
            </h4>
            {!selectedDayData?.slots?.length ? (
              <p className="text-xs text-slate-500 bg-slate-50 p-4 rounded-2xl text-center">
                No slots generated for this date yet. Click &ldquo;Save Schedule &amp; Auto-Generate Slots&rdquo; to generate slots.
              </p>
            ) : (
              <div className="grid grid-cols-3 sm:grid-cols-5 md:grid-cols-6 gap-2 max-h-[260px] overflow-y-auto pr-1">
                {selectedDayData.slots.map((s: any) => (
                  <div
                    key={s.id}
                    className={`p-2 rounded-xl border text-center text-[11px] font-bold ${
                      s.status === "BOOKED"
                        ? "bg-sky-50 border-sky-200 text-sky-900"
                        : "bg-emerald-50/60 border-emerald-200 text-emerald-900"
                    }`}
                  >
                    <span>{s.start_time} – {s.end_time}</span>
                    <span className="block text-[9px] opacity-75">{s.duration_minutes}m · {s.status}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
