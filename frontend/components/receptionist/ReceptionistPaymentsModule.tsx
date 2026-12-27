"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  BadgeCheck,
  Banknote,
  CheckCircle2,
  CreditCard,
  Printer,
  RefreshCw,
  Search,
  ShieldCheck,
  Wallet,
  X,
} from "lucide-react";
import { api } from "@/services/api";

interface BillingSummary {
  total_records: number;
  online_count: number;
  offline_count: number;
  pending_offline: number;
  pending_online_verify: number;
  collected_amount_inr: number;
}

interface BillingItem {
  appointment_id: number;
  appointment_code: string;
  token: number | null;
  patient_name: string;
  doctor_name: string;
  department: string;
  scheduled_label: string;
  consultation_fee: number;
  transaction_id: number | null;
  order_code: string | null;
  gateway: string | null;
  gateway_payment_id: string | null;
  payment_mode: string;
  payment_method: string | null;
  payment_status: string;
  reception_verified: boolean;
  verified_at: string | null;
  verified_by: number | null;
  receipt_number: string | null;
}

export default function ReceptionistPaymentsModule({
  onNotify,
  onGlobalRefresh,
}: {
  onNotify: (msg: string) => void;
  onGlobalRefresh?: () => void;
}) {
  const [items, setItems] = useState<BillingItem[]>([]);
  const [summary, setSummary] = useState<BillingSummary>({
    total_records: 0,
    online_count: 0,
    offline_count: 0,
    pending_offline: 0,
    pending_online_verify: 0,
    collected_amount_inr: 0,
  });
  const [search, setSearch] = useState("");
  const [modeFilter, setModeFilter] = useState<"ALL" | "ONLINE" | "PAY_AT_HOSPITAL">("ALL");
  const [verifyFilter, setVerifyFilter] = useState<"ALL" | "PENDING" | "VERIFIED">("ALL");
  const [loading, setLoading] = useState(true);
  const [actingTxId, setActingTxId] = useState<number | null>(null);
  const [offlineMethods, setOfflineMethods] = useState<Record<number, string>>({});
  const [receiptItem, setReceiptItem] = useState<BillingItem | null>(null);

  const loadBilling = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getReceptionistBillingFees({
        q: search.trim() || undefined,
        paymentMode: modeFilter,
        verificationStatus: verifyFilter,
      });
      setItems(Array.isArray(data?.items) ? data.items : []);
      if (data?.summary) setSummary(data.summary);
    } catch (err: any) {
      onNotify(err?.message || "Failed to load patient payment records.");
    } finally {
      setLoading(false);
    }
  }, [search, modeFilter, verifyFilter, onNotify]);

  useEffect(() => {
    void loadBilling();
  }, [loadBilling]);

  const handleCollectOffline = async (item: BillingItem) => {
    if (!item.transaction_id) return;
    setActingTxId(item.transaction_id);
    try {
      const method = offlineMethods[item.transaction_id] || "CASH_AT_HOSPITAL";
      const res = await api.verifyReceptionistOfflinePayment(item.transaction_id, method);
      onNotify(
        `Offline payment verified for ${item.patient_name} (${item.appointment_code}) · Receipt ${res?.receipt_number || "issued"}.`
      );
      await loadBilling();
      onGlobalRefresh?.();
    } catch (err: any) {
      onNotify(err?.message || "Could not verify offline payment.");
    } finally {
      setActingTxId(null);
    }
  };

  const handleVerifyOnline = async (item: BillingItem) => {
    if (!item.transaction_id) return;
    setActingTxId(item.transaction_id);
    try {
      const res = await api.verifyReceptionistOnlinePayment(
        item.transaction_id,
        `Online receipt verified at front desk (${item.payment_method || item.gateway || "ONLINE"})`
      );
      onNotify(
        `Online payment verified at reception for ${item.patient_name} (${item.appointment_code}) · Receipt ${res?.receipt_number || item.receipt_number || "confirmed"}.`
      );
      await loadBilling();
      onGlobalRefresh?.();
    } catch (err: any) {
      onNotify(err?.message || "Could not verify online payment.");
    } finally {
      setActingTxId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Header & Search */}
      <div className="rounded-3xl bg-white border border-slate-200 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-[11px] font-black uppercase tracking-wider text-teal-700">
              RECEPTIONIST PAYMENT VERIFICATION DESK · ZERO EXTRA FEE (₹0 SURCHARGE)
            </span>
            <h2 className="text-lg font-black text-slate-900 mt-0.5">
              Payments &amp; Fee Verification (Online &amp; Offline Patients)
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Verify online UPI/Card/NetBanking receipts and collect offline pay-at-hospital fees (Exact doctor fee only: ₹500 / ₹300 / ₹200).
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadBilling()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-teal-600" : ""}`} />
            Refresh Desk
          </button>
        </div>

        {/* Summary Cards */}
        <div className="mt-4 grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
          <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200">
            <p className="text-[10px] font-bold uppercase text-slate-400">Total Appointments</p>
            <p className="text-xl font-black text-slate-900 mt-0.5">{summary.total_records}</p>
          </div>
          <div className="p-3.5 rounded-2xl bg-sky-50 border border-sky-200">
            <p className="text-[10px] font-bold uppercase text-sky-700">Online Patients</p>
            <p className="text-xl font-black text-sky-900 mt-0.5">{summary.online_count}</p>
            <p className="text-[10px] text-sky-700 font-semibold mt-0.5">
              {summary.pending_online_verify} waiting desk check
            </p>
          </div>
          <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200">
            <p className="text-[10px] font-bold uppercase text-amber-700">Offline (In Hospital)</p>
            <p className="text-xl font-black text-amber-900 mt-0.5">{summary.offline_count}</p>
            <p className="text-[10px] text-amber-700 font-semibold mt-0.5">
              {summary.pending_offline} pending collection
            </p>
          </div>
          <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200">
            <p className="text-[10px] font-bold uppercase text-rose-700">Needs Verification</p>
            <p className="text-xl font-black text-rose-900 mt-0.5">
              {summary.pending_offline + summary.pending_online_verify}
            </p>
          </div>
          <div className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200">
            <p className="text-[10px] font-bold uppercase text-emerald-700">Verified / Collected</p>
            <p className="text-xl font-black text-emerald-900 mt-0.5">
              ₹{Number(summary.collected_amount_inr || 0).toFixed(0)}
            </p>
          </div>
        </div>

        {/* Filter Controls */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {(
              [
                { id: "ALL", label: "All Patients" },
                { id: "ONLINE", label: "Online Patients" },
                { id: "PAY_AT_HOSPITAL", label: "Offline (In Hospital)" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setModeFilter(tab.id)}
                className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
                  modeFilter === tab.id
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {tab.label}
              </button>
            ))}

            <span className="mx-1 text-slate-300">|</span>

            {(
              [
                { id: "ALL", label: "All Status" },
                { id: "PENDING", label: "Pending Verification" },
                { id: "VERIFIED", label: "Verified" },
              ] as const
            ).map((vf) => (
              <button
                key={vf.id}
                type="button"
                onClick={() => setVerifyFilter(vf.id)}
                className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
                  verifyFilter === vf.id
                    ? "bg-teal-700 text-white"
                    : "bg-teal-50 text-teal-800 hover:bg-teal-100"
                }`}
              >
                {vf.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-72">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search patient, code, receipt..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/30"
            />
          </div>
        </div>
      </div>

      {/* Payment Records Table */}
      <div className="rounded-3xl bg-white border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-black uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">Token &amp; Code</th>
                <th className="py-3 px-4">Patient</th>
                <th className="py-3 px-4">Doctor &amp; Slot</th>
                <th className="py-3 px-4">Exact Fee</th>
                <th className="py-3 px-4">Payment Mode</th>
                <th className="py-3 px-4">Status &amp; Verification</th>
                <th className="py-3 px-4 text-right">Reception Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-500 font-semibold">
                    {loading ? "Loading payment records..." : "No matching online or offline payment records found."}
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const isOnline = item.payment_mode === "ONLINE";
                  const isVerified = Boolean(item.reception_verified);
                  const txId = item.transaction_id;

                  return (
                    <tr key={`${item.appointment_id}-${txId ?? "no-tx"}`} className="hover:bg-slate-50/80">
                      <td className="py-3 px-4">
                        <span className="inline-flex items-center px-2 py-0.5 rounded-lg bg-slate-900 text-white font-black text-[11px]">
                          #{item.token || "-"}
                        </span>
                        <p className="font-bold text-slate-700 mt-1">{item.appointment_code}</p>
                        {item.order_code && (
                          <p className="text-[10px] text-slate-400 font-mono">{item.order_code}</p>
                        )}
                      </td>

                      <td className="py-3 px-4">
                        <p className="font-extrabold text-slate-900">{item.patient_name}</p>
                        {item.receipt_number && (
                          <p className="text-[10px] font-bold text-emerald-700 mt-0.5">
                            Receipt: {item.receipt_number}
                          </p>
                        )}
                      </td>

                      <td className="py-3 px-4">
                        <p className="font-bold text-slate-800">{item.doctor_name}</p>
                        <p className="text-[11px] text-slate-500">{item.department}</p>
                        <p className="text-[10px] text-slate-400 mt-0.5">{item.scheduled_label}</p>
                      </td>

                      <td className="py-3 px-4">
                        <p className="text-sm font-black text-slate-900">
                          ₹{Number(item.consultation_fee || 0).toFixed(0)}
                        </p>
                        <span className="text-[10px] font-semibold text-teal-700">₹0 extra fee</span>
                      </td>

                      <td className="py-3 px-4">
                        {isOnline ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-sky-50 text-sky-800 border border-sky-200 font-bold">
                            <CreditCard className="w-3 h-3" />
                            ONLINE ({item.payment_method || item.gateway || "DIGITAL"})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-bold">
                            <Banknote className="w-3 h-3" />
                            OFFLINE ({item.payment_method || "IN HOSPITAL"})
                          </span>
                        )}
                      </td>

                      <td className="py-3 px-4">
                        <div className="space-y-1">
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-black ${
                              item.payment_status === "SUCCESSFUL" || item.payment_status === "PAID"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {item.payment_status}
                          </span>
                          <div>
                            {isVerified ? (
                              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                                <BadgeCheck className="w-3.5 h-3.5" /> Verified at Desk
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700">
                                {isOnline ? "Awaiting Desk Verification" : "Collect Fee at Reception"}
                              </span>
                            )}
                          </div>
                        </div>
                      </td>

                      <td className="py-3 px-4 text-right">
                        {!txId ? (
                          <span className="text-[11px] text-slate-400">No tx record</span>
                        ) : isVerified ? (
                          <button
                            type="button"
                            onClick={() => setReceiptItem(item)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 font-bold"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Receipt
                          </button>
                        ) : isOnline ? (
                          <button
                            type="button"
                            disabled={actingTxId === txId}
                            onClick={() => void handleVerifyOnline(item)}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-extrabold shadow-sm"
                          >
                            <ShieldCheck className="w-3.5 h-3.5" />
                            {actingTxId === txId ? "Verifying..." : "Verify Online Payment"}
                          </button>
                        ) : (
                          <div className="inline-flex items-center justify-end gap-1.5 flex-wrap">
                            <select
                              value={offlineMethods[txId] || "CASH_AT_HOSPITAL"}
                              onChange={(e) =>
                                setOfflineMethods((prev) => ({ ...prev, [txId]: e.target.value }))
                              }
                              className="rounded-lg border border-slate-200 px-2 py-1.5 text-[11px] font-bold bg-white"
                            >
                              <option value="CASH_AT_HOSPITAL">Cash</option>
                              <option value="UPI_AT_DESK">Desk UPI</option>
                              <option value="CARD_AT_DESK">Desk Card</option>
                            </select>
                            <button
                              type="button"
                              disabled={actingTxId === txId}
                              onClick={() => void handleCollectOffline(item)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white font-extrabold shadow-sm"
                            >
                              <Wallet className="w-3.5 h-3.5" />
                              {actingTxId === txId ? "Saving..." : "Collect & Verify"}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Printable Verification Receipt Modal */}
      {receiptItem && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-3xl bg-white border border-slate-200 shadow-2xl p-6 space-y-4 text-xs">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-[10px] font-black uppercase tracking-wider text-emerald-700">
                  MEDNEXORA RECEPTION VERIFIED PAYMENT RECEIPT
                </p>
                <h3 className="text-base font-black text-slate-900 mt-0.5">
                  Token #{receiptItem.token || "-"} · {receiptItem.appointment_code}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setReceiptItem(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="rounded-2xl bg-slate-50 border border-slate-200 p-4 space-y-2">
              <div className="flex justify-between">
                <span className="text-slate-500">Patient</span>
                <b className="text-slate-900">{receiptItem.patient_name}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Doctor</span>
                <b className="text-slate-900">{receiptItem.doctor_name}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Department &amp; Time</span>
                <b className="text-slate-900">{receiptItem.department} · {receiptItem.scheduled_label}</b>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Payment Mode</span>
                <b className="text-slate-900">
                  {receiptItem.payment_mode} ({receiptItem.payment_method || receiptItem.gateway || "Counter"})
                </b>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Extra / Platform Fee</span>
                <b className="text-emerald-700">₹0 (Exact Fee Only)</b>
              </div>
              <div className="flex justify-between pt-2 border-t border-slate-200 text-sm">
                <span className="font-bold text-slate-700">Total Paid &amp; Verified</span>
                <b className="font-black text-emerald-700">₹{Number(receiptItem.consultation_fee || 0).toFixed(0)}</b>
              </div>
              <div className="flex justify-between text-[11px] pt-1">
                <span className="text-slate-500">Receipt No.</span>
                <b className="font-mono text-slate-800">{receiptItem.receipt_number || receiptItem.order_code || "CONFIRMED"}</b>
              </div>
            </div>

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 text-white font-bold"
              >
                <Printer className="w-3.5 h-3.5" /> Print Receipt
              </button>
              <button
                type="button"
                onClick={() => setReceiptItem(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 font-bold text-slate-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
