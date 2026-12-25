"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck, Loader2, RefreshCw } from "lucide-react";
import { api } from "@/services/api";

export default function DoctorNotificationsModule({ onUnreadCountChange }: { onUnreadCountChange?: (n: number) => void }) {
  const [notifications, setNotifications] = useState<any[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [category, setCategory] = useState("ALL");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getDoctorNotifications(category, unreadOnly);
      setNotifications(res.notifications || []);
      setUnreadCount(res.unread_count || 0);
      if (onUnreadCountChange) onUnreadCountChange(res.unread_count || 0);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, [category, unreadOnly, onUnreadCountChange]);

  useEffect(() => {
    load();
    const id = setInterval(load, 20000);
    return () => clearInterval(id);
  }, [load]);

  const markRead = async (id: number) => {
    await api.markDoctorNotificationRead(id);
    await load();
  };

  const markAllRead = async () => {
    await api.markAllDoctorNotificationsRead();
    await load();
  };

  const prioBadge = (p: string) => {
    if (p === "CRITICAL") return "bg-rose-600 text-white";
    if (p === "HIGH") return "bg-amber-100 text-amber-900 border border-amber-300";
    return "bg-slate-100 text-slate-700";
  };

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-sm space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-2xl bg-teal-50 text-teal-700 border border-teal-200">
            <Bell className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-black text-slate-900">Clinical Alerts &amp; Notifications ({unreadCount} unread)</h2>
            <p className="text-xs text-slate-500">Appointment requests, patient arrivals, cancellations, emergencies &amp; AI queue shifts</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setUnreadOnly(!unreadOnly)}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold border ${unreadOnly ? "bg-slate-900 text-white border-slate-900" : "bg-white text-slate-700 border-slate-200"}`}
          >
            {unreadOnly ? "Showing Unread" : "Unread Filter"}
          </button>
          <button
            type="button"
            onClick={markAllRead}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-xs font-bold"
          >
            <CheckCheck className="w-3.5 h-3.5" /> Mark All Read
          </button>
          <button type="button" onClick={load} className="p-2 rounded-xl border border-slate-200 text-slate-600">
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin text-teal-600" : ""}`} />
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {["ALL", "APPOINTMENT_REQUEST", "APPOINTMENT_CANCELLED", "EMERGENCY_ALERT", "WAITING_TIME_UPDATE", "SCHEDULE_CHANGE"].map((c) => (
          <button
            key={c}
            type="button"
            onClick={() => setCategory(c)}
            className={`px-2.5 py-1 rounded-xl text-[11px] font-bold border ${
              category === c ? "bg-slate-900 text-white border-slate-900" : "bg-slate-50 text-slate-600 border-slate-200"
            }`}
          >
            {c.replaceAll("_", " ")}
          </button>
        ))}
      </div>

      <div className="space-y-2.5 max-h-[500px] overflow-y-auto pr-1">
        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-5 h-5 animate-spin mx-auto text-teal-600" /></div>
        ) : notifications.length === 0 ? (
          <p className="text-xs text-slate-500 py-10 text-center bg-slate-50 rounded-2xl">No notifications in this category yet.</p>
        ) : (
          notifications.map((n) => (
            <div
              key={n.id}
              className={`rounded-2xl border p-4 flex flex-wrap items-start justify-between gap-3 transition ${
                n.is_read ? "border-slate-200 bg-white" : "border-teal-300 bg-teal-50/40 shadow-xs"
              }`}
            >
              <div className="space-y-1 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-black ${prioBadge(n.priority)}`}>{n.priority}</span>
                  <span className="text-[10px] font-bold text-slate-500">{n.category}</span>
                  {!n.is_read && <span className="w-2 h-2 rounded-full bg-teal-600 inline-block" />}
                </div>
                <p className="text-xs font-extrabold text-slate-900">{n.title}</p>
                <p className="text-xs text-slate-600">{n.message}</p>
                <p className="text-[10px] text-slate-400">{n.created_at}</p>
              </div>
              {!n.is_read && (
                <button
                  type="button"
                  onClick={() => markRead(n.id)}
                  className="px-3 py-1 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700"
                >
                  Mark Read
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
