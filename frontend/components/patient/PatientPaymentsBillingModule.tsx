"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CreditCard,
  Info,
  Loader2,
  Printer,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import { api } from "@/services/api";
import { PaymentTransactionItem } from "@/types";

export default function PatientPaymentsBillingModule({ onChanged }: { onChanged?: () => void }) {
  const [config, setConfig] = useState<any>(null);
  const [transactions, setTransactions] = useState<PaymentTransactionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedReceipt, setSelectedReceipt] = useState<any | null>(null);
  const [refundTx, setRefundTx] = useState<PaymentTransactionItem | null>(null);
  const [refundReason, setRefundReason] = useState("");
  const [processing, setProcessing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [cfg, hist] = await Promise.all([api.getPaymentConfig(), api.getPaymentHistory()]);
      setConfig(cfg);
      setTransactions(hist.transactions || []);
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to fetch payment records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRequestRefund = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!refundTx) return;
    setProcessing(true);
    setErrorMsg(null);
    try {
      const res = await api.requestPaymentRefund({
        transaction_id: refundTx.id,
        reason: refundReason.trim() || "Patient requested cancellation & refund",
        cancel_appointment_too: true,
      });
      setMessage(`Refund recorded: ${res.refund_code} (${res.status}) · Amount ₹${res.requested_amount}`);
      setRefundTx(null);
      setRefundReason("");
      await load();
      if (onChanged) onChanged();
    } catch (err: any) {
      setErrorMsg(err.message || "Refund request rejected.");
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="space-y-5 text-xs">
      {/* Gateway Configuration Status Banner */}
      {config && (
        <div className={`rounded-2xl border p-4 flex items-start gap-2.5 ${config.gateway_configured ? "bg-emerald-50 border-emerald-200 text-emerald-950" : "bg-amber-50 border-amber-200 text-amber-950"}`}>
          {config.gateway_configured ? <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" /> : <Info className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />}
          <div>
            <p className="font-black uppercase text-[10px]">
              {config.gateway} Gateway: {config.gateway_configured ? "Configured (UPI / Cards / NetBanking)" : `Not Configured (${(config.missing_keys || []).join(", ")})`}
            </p>
            <p className="mt-0.5">{config.notice}</p>
            <p className="mt-1 text-[11px] opacity-85"><b>Cancellation Policy:</b> {config.cancellation_policy}</p>
          </div>
        </div>
      )}

      {errorMsg && <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-rose-800 font-bold">{errorMsg}</div>}
      {message && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-emerald-800 font-bold">{message}</div>}

      {/* Payment Transactions Table */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <h3 className="text-sm font-black text-slate-900 flex items-center gap-2"><CreditCard className="w-4 h-4 text-sky-600" /> Payment History &amp; Receipts ({transactions.length})</h3>
          <button type="button" onClick={load} className="p-1.5 rounded-xl border border-slate-200 hover:bg-slate-50"><RefreshCw className="w-4 h-4" /></button>
        </div>

        {loading ? (
          <div className="py-10 text-center"><Loader2 className="w-6 h-6 animate-spin mx-auto text-sky-600" /></div>
        ) : transactions.length === 0 ? (
          <p className="text-slate-400 text-center py-8">No payment orders created yet. Book an appointment to generate an invoice &amp; receipt.</p>
        ) : (
          <div className="overflow-x-auto border border-slate-100 rounded-2xl">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Order / Apt</th>
                  <th className="px-4 py-2.5">Hospital &amp; Doctor</th>
                  <th className="px-4 py-2.5">Method</th>
                  <th className="px-4 py-2.5">Amount</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {transactions.map((t) => (
                  <tr key={t.id}>
                    <td className="px-4 py-2.5">
                      <b className="font-mono text-slate-900">{t.order_code}</b>
                      <span className="block text-[10px] text-slate-500">{t.appointment_code || "Pre-payment order"} · {t.created_at?.slice(0, 10)}</span>
                    </td>
                    <td className="px-4 py-2.5">
                      <b className="text-slate-900">{t.hospital_name || "Hospital"}</b>
                      <span className="block text-[10px] text-slate-500">{t.doctor_name || "Doctor"}</span>
                    </td>
                    <td className="px-4 py-2.5">{t.payment_mode} · {t.payment_method}</td>
                    <td className="px-4 py-2.5 font-black">₹{t.total_amount.toFixed(2)}</td>
                    <td className="px-4 py-2.5">
                      <span className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                        t.status === "SUCCESSFUL" ? "bg-emerald-100 text-emerald-800"
                        : t.status === "FAILED" ? "bg-rose-100 text-rose-800"
                        : "bg-amber-100 text-amber-800"
                      }`}>
                        {t.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 flex flex-wrap gap-1.5">
                      {t.receipt && (
                        <button type="button" onClick={() => setSelectedReceipt(t.receipt)} className="px-2.5 py-1 rounded-lg bg-slate-100 font-bold inline-flex items-center gap-1">
                          <Printer className="w-3 h-3" /> Receipt
                        </button>
                      )}
                      {t.refund_eligibility?.eligible && (
                        <button type="button" onClick={() => setRefundTx(t)} className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 font-bold inline-flex items-center gap-1">
                          <RotateCcw className="w-3 h-3" /> Request Refund
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Refund Modal / Panel */}
      {refundTx && (
        <form onSubmit={handleRequestRefund} className="rounded-3xl border border-rose-200 bg-rose-50/70 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h4 className="font-black text-rose-950 flex items-center gap-1.5"><AlertTriangle className="w-4 h-4" /> Cancel &amp; Request Refund ({refundTx.order_code})</h4>
            <button type="button" onClick={() => setRefundTx(null)} className="font-bold text-slate-600">Close</button>
          </div>
          <p className="text-rose-900">{refundTx.refund_eligibility?.reason} (Eligible refund: <b>₹{refundTx.refund_eligibility?.refundable_amount}</b>)</p>
          <input required value={refundReason} onChange={(e) => setRefundReason(e.target.value)} placeholder="Reason for cancellation / refund..." className="w-full rounded-xl border border-rose-200 bg-white px-3 py-2" />
          <button type="submit" disabled={processing} className="px-4 py-2 rounded-xl bg-rose-600 text-white font-black">
            {processing ? "Processing..." : "Confirm Refund Request"}
          </button>
        </form>
      )}

      {/* Digital Payment Receipt Sheet */}
      {selectedReceipt && (
        <div className="rounded-3xl border border-teal-200 bg-white p-6 shadow-md space-y-4">
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <div>
              <span className="text-[10px] font-black uppercase text-teal-700">{selectedReceipt.brand}</span>
              <h4 className="text-base font-black text-slate-900">Payment Receipt · {selectedReceipt.receipt_number}</h4>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={() => window.print()} className="px-3 py-1.5 rounded-xl bg-slate-900 text-white font-bold inline-flex items-center gap-1">
                <Printer className="w-3.5 h-3.5" /> Print Receipt
              </button>
              <button type="button" onClick={() => setSelectedReceipt(null)} className="px-3 py-1.5 rounded-xl border border-slate-300 font-bold">Close</button>
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div><span className="text-slate-400 block">Patient</span><b>{selectedReceipt.patient_name}</b></div>
            <div><span className="text-slate-400 block">Hospital</span><b>{selectedReceipt.hospital_name}</b></div>
            <div><span className="text-slate-400 block">Doctor</span><b>{selectedReceipt.doctor_name}</b></div>
            <div><span className="text-slate-400 block">Appointment ID</span><b className="font-mono">{selectedReceipt.appointment_code || "N/A"}</b></div>
            <div><span className="text-slate-400 block">Transaction ID</span><b className="font-mono">{selectedReceipt.transaction_id}</b></div>
            <div><span className="text-slate-400 block">Method</span><b>{selectedReceipt.payment_mode} ({selectedReceipt.payment_method})</b></div>
            <div><span className="text-slate-400 block">Fee + Charges + Tax</span><b>₹{selectedReceipt.consultation_fee} + ₹{selectedReceipt.service_charge} + ₹{selectedReceipt.tax_amount}</b></div>
            <div><span className="text-slate-400 block">Total Payable / Paid</span><b className="text-base text-emerald-700">₹{selectedReceipt.total_amount} ({selectedReceipt.status})</b></div>
          </div>
        </div>
      )}
    </div>
  );
}
