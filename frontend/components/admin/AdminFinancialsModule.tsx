"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, CreditCard, Info, Loader2 } from "lucide-react";
import { api } from "@/services/api";

export default function AdminFinancialsModule() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getAdminFinancials()
      .then(setData)
      .catch(() =>
        setData({
          notice: "Unable to load financial fee schedules.",
          transactions: [],
          hospital_revenue: [],
          doctor_revenue: [],
          refunds: [],
          treatment_cost_schedules: [],
          doctor_fee_schedules: [],
        })
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="py-12 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-violet-600" /></div>;

  const transactions = data?.transactions || [];
  const hospRev = data?.hospital_revenue || [];
  const docRev = data?.doctor_revenue || [];
  const refunds = data?.refunds || [];

  return (
    <div className="space-y-5">
      <div className={`rounded-2xl border p-4 text-xs font-semibold flex items-start gap-2.5 ${data?.payment_gateway_integrated ? "border-emerald-200 bg-emerald-50 text-emerald-950" : "border-amber-200 bg-amber-50 text-amber-950"}`}>
        {data?.payment_gateway_integrated ? <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" /> : <Info className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />}
        <div>
          <p className="font-black uppercase tracking-wider text-[10px]">
            Payment Gateway Status: {data?.payment_gateway_integrated ? "Razorpay Configured" : "Razorpay Keys Not Configured (Offline Pay-at-Hospital Active)"}
          </p>
          <p className="mt-0.5">{data?.notice}</p>
        </div>
      </div>

      {/* Real Database Transactions & Revenue Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 text-xs">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 border-b border-slate-100 pb-3">Hospital-Wise Payment Revenue ({hospRev.length})</h3>
          {hospRev.length === 0 ? (
            <p className="text-slate-500 py-4 text-center">No patient payment orders recorded yet.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {hospRev.map((h: any, idx: number) => (
                <div key={idx} className="flex justify-between items-center bg-slate-50 px-3 py-2 rounded-xl">
                  <div><b className="text-slate-900">{h.hospital_name}</b><span className="block text-[10px] text-slate-500">{h.count} orders</span></div>
                  <div className="text-right"><b className="text-emerald-800">₹{h.collected_inr} collected</b><span className="block text-[10px] text-amber-700">₹{h.pending_inr} pending</span></div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-black text-slate-900 border-b border-slate-100 pb-3">Doctor-Wise Collections &amp; Refunds ({docRev.length})</h3>
          {docRev.length === 0 && refunds.length === 0 ? (
            <p className="text-slate-500 py-4 text-center">No completed payment collections yet.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {docRev.map((d: any, idx: number) => (
                <div key={idx} className="flex justify-between items-center bg-slate-50 px-3 py-2 rounded-xl">
                  <div><b className="text-slate-900">{d.doctor_name}</b><span className="block text-[10px] text-slate-500">{d.count} bookings</span></div>
                  <b className="text-violet-800">₹{d.collected_inr}</b>
                </div>
              ))}
              {refunds.map((rf: any) => (
                <div key={rf.refund_code} className="flex justify-between items-center bg-rose-50 px-3 py-2 rounded-xl border border-rose-100">
                  <div><b className="text-rose-900">{rf.refund_code}</b><span className="block text-[10px] text-rose-700">{rf.reason}</span></div>
                  <span className="font-black text-rose-800">₹{rf.requested_amount} · {rf.status}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {transactions.length > 0 && (
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
          <h3 className="text-sm font-black text-slate-900">Recorded Transactions ({transactions.length})</h3>
          <div className="overflow-x-auto border border-slate-100 rounded-2xl">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                <tr><th className="px-4 py-2">Order</th><th className="px-4 py-2">Hospital / Doctor</th><th className="px-4 py-2">Mode</th><th className="px-4 py-2">Total</th><th className="px-4 py-2">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {transactions.slice(0, 25).map((t: any) => (
                  <tr key={t.id}>
                    <td className="px-4 py-2 font-mono font-bold">{t.order_code}</td>
                    <td className="px-4 py-2">{t.hospital_name} · {t.doctor_name}</td>
                    <td className="px-4 py-2">{t.payment_mode} ({t.payment_method})</td>
                    <td className="px-4 py-2 font-black">₹{t.total_amount}</td>
                    <td className="px-4 py-2"><span className="px-2 py-0.5 rounded-full bg-slate-100 font-bold">{t.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
            <CreditCard className="w-4 h-4 text-violet-600" />
            <h3 className="text-sm font-black text-slate-900">Hospital Treatment Cost Schedules ({data?.treatment_cost_schedules?.length || 0})</h3>
          </div>
          <div className="max-h-[300px] overflow-y-auto space-y-2 text-xs">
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
          <div className="max-h-[300px] overflow-y-auto space-y-2 text-xs">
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
