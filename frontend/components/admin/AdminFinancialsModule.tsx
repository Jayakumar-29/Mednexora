"use client";

import React, { useEffect, useState } from "react";
import { CreditCard, Info, Loader2 } from "lucide-react";
import { api } from "@/services/api";

export default function AdminFinancialsModule() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getAdminFinancials()
      .then(setData)
      .catch(() => setData({ notice: "Unable to load financial fee schedules.", treatment_cost_schedules: [], doctor_fee_schedules: [] }))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div>;

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs font-semibold text-amber-950 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
        <span>{data?.notice}</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
            <CreditCard className="w-4 h-4 text-violet-600" />
            <h3 className="text-sm font-black text-slate-900">Hospital Treatment Cost Schedules ({data?.treatment_cost_schedules?.length || 0})</h3>
          </div>
          <div className="max-h-[360px] overflow-y-auto space-y-2 text-xs">
            {(data?.treatment_cost_schedules || []).map((t: any) => (
              <div key={t.id} className="flex justify-between items-center bg-slate-50 px-3 py-2 rounded-xl">
                <div><b className="text-slate-900">{t.treatment_name}</b><span className="block text-[10px] text-slate-500">{t.hospital_name} · {t.category}</span></div>
                <span className="font-black text-emerald-800">{t.estimated_cost}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 border-b border-slate-100 pb-3">Configured Doctor Consultation Fees ({data?.doctor_fee_schedules?.length || 0})</h3>
          <div className="max-h-[360px] overflow-y-auto space-y-2 text-xs">
            {(data?.doctor_fee_schedules || []).length === 0 ? (
              <p className="text-slate-500 py-6 text-center">No doctor consultation fee overrides saved yet.</p>
            ) : (
              data.doctor_fee_schedules.map((d: any) => (
                <div key={d.doctor_id} className="flex justify-between items-center bg-slate-50 px-3 py-2 rounded-xl">
                  <div><b className="text-slate-900">{d.doctor_name}</b><span className="block text-[10px] text-slate-500">{d.hospital_name} · {d.specialization}</span></div>
                  <span className="font-black text-violet-800">₹{d.consultation_fee}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
