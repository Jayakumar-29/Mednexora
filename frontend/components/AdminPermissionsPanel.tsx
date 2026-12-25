"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  KeyRound,
  Lock,
  MapPin,
  Plus,
  Shield,
  UserCog,
  Users,
} from "lucide-react";
import { api } from "@/services/api";
import { AdminAccountRecord, AdminPermissionProfile } from "@/types";

interface AdminPermissionsPanelProps {
  profile: AdminPermissionProfile | null;
  adminAccounts: AdminAccountRecord[];
  onRefresh: () => Promise<void>;
  onNotify: (msg: string) => void;
}

const CITY_OPTIONS = [
  "ALL",
  "Coimbatore",
  "Chennai",
  "Madurai",
  "Nellore",
  "Tirupati",
  "Bengaluru",
  "Kochi",
];

export default function AdminPermissionsPanel({
  profile,
  adminAccounts,
  onRefresh,
  onNotify,
}: AdminPermissionsPanelProps) {
  const myPermissions = profile?.permissions || [];
  const availablePermissions = profile?.available_permissions || [];
  const rolePresets = profile?.role_presets || {};
  const canManageAdmins = myPermissions.includes("manage_admin_permissions");

  const [showNewAdmin, setShowNewAdmin] = useState(false);
  const [newAdmin, setNewAdmin] = useState({
    username: "",
    password: "",
    mobile_number: "",
    access_level: "HOSPITAL_ADMIN",
    permissions: ["manage_hospitals", "verify_hospitals", "view_audit_logs"] as string[],
    allowed_cities: ["ALL"] as string[],
  });
  const [saving, setSaving] = useState(false);
  const [editingAccount, setEditingAccount] = useState<AdminAccountRecord | null>(null);

  const handlePresetChange = (presetKey: string, isEdit = false) => {
    const presetPerms = rolePresets[presetKey]?.permissions || [];
    if (isEdit && editingAccount) {
      setEditingAccount({
        ...editingAccount,
        access_level: presetKey,
        permissions: [...presetPerms],
      });
    } else {
      setNewAdmin((prev) => ({
        ...prev,
        access_level: presetKey,
        permissions: [...presetPerms],
      }));
    }
  };

  const toggleNewAdminPermission = (permKey: string) => {
    setNewAdmin((prev) => {
      const exists = prev.permissions.includes(permKey);
      return {
        ...prev,
        access_level: "CUSTOM",
        permissions: exists
          ? prev.permissions.filter((p) => p !== permKey)
          : [...prev.permissions, permKey],
      };
    });
  };

  const toggleNewAdminCity = (cityName: string) => {
    setNewAdmin((prev) => {
      if (cityName === "ALL") {
        return { ...prev, allowed_cities: ["ALL"] };
      }
      const withoutAll = prev.allowed_cities.filter((c) => c !== "ALL");
      const exists = withoutAll.includes(cityName);
      const next = exists ? withoutAll.filter((c) => c !== cityName) : [...withoutAll, cityName];
      return { ...prev, allowed_cities: next.length ? next : ["ALL"] };
    });
  };

  const handleCreateAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.createAdminAccount({
        username: newAdmin.username.trim(),
        password: newAdmin.password,
        access_level: newAdmin.access_level,
        permissions: newAdmin.permissions,
        allowed_cities: newAdmin.allowed_cities,
        mobile_number: newAdmin.mobile_number.trim() || undefined,
      });
      onNotify(`Created admin account "${newAdmin.username}" with ${newAdmin.permissions.length} permissions.`);
      setShowNewAdmin(false);
      setNewAdmin({
        username: "",
        password: "",
        mobile_number: "",
        access_level: "HOSPITAL_ADMIN",
        permissions: rolePresets["HOSPITAL_ADMIN"]?.permissions || ["manage_hospitals", "verify_hospitals"],
        allowed_cities: ["ALL"],
      });
      await onRefresh();
    } catch (err: any) {
      onNotify(err.message || "Could not create admin account.");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAccountPermissions = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingAccount) return;
    setSaving(true);
    try {
      await api.updateAdminAccountPermissions(editingAccount.admin_id, {
        access_level: editingAccount.access_level,
        permissions: editingAccount.permissions,
        allowed_cities: editingAccount.allowed_cities,
        is_active: editingAccount.is_active,
      });
      onNotify(`Updated permissions for ${editingAccount.username}.`);
      setEditingAccount(null);
      await onRefresh();
    } catch (err: any) {
      onNotify(err.message || "Failed to update admin permissions.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="space-y-6">
      {/* Current Signed-In Admin Permissions Matrix */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="px-6 py-5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-4 bg-gradient-to-r from-violet-950 via-slate-900 to-indigo-950 text-white">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-violet-500/20 border border-violet-400/40 flex items-center justify-center text-violet-200">
              <KeyRound className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-extrabold">Admin Accessible Permissions & Scope</h2>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-violet-500/25 text-violet-200 border border-violet-400/40">
                  {profile?.access_level || "SUPER_ADMIN"}
                </span>
              </div>
              <p className="text-xs text-slate-300 mt-0.5">
                Signed in as <span className="font-bold text-white">{profile?.username || "admin"}</span> · Accessible Cities:{" "}
                <span className="font-bold text-cyan-300">
                  {(profile?.allowed_cities || ["ALL"]).join(", ")}
                </span>
              </p>
            </div>
          </div>

          {canManageAdmins && (
            <button
              type="button"
              onClick={() => setShowNewAdmin(!showNewAdmin)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-500 hover:bg-violet-400 text-white text-xs font-extrabold transition-all"
            >
              <Plus className="w-4 h-4" />
              <span>{showNewAdmin ? "Cancel New Admin" : "Create Admin Role"}</span>
            </button>
          )}
        </div>

        <div className="p-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {availablePermissions.map((perm) => {
              const granted = myPermissions.includes(perm.key);
              return (
                <div
                  key={perm.key}
                  className={`rounded-xl border p-3.5 transition-all ${
                    granted
                      ? "bg-emerald-50/50 border-emerald-200"
                      : "bg-slate-50 border-slate-200 opacity-70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">{perm.label}</span>
                    {granted ? (
                      <span className="inline-flex items-center gap-1 text-[10px] font-extrabold text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded-full">
                        <CheckCircle2 className="w-3 h-3" /> ALLOWED
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[10px] font-bold text-slate-500 bg-slate-200 px-2 py-0.5 rounded-full">
                        <Lock className="w-3 h-3" /> RESTRICTED
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-600 mt-1.5 leading-relaxed">
                    {perm.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Create Sub-Admin Account Form */}
      {canManageAdmins && showNewAdmin && (
        <form onSubmit={handleCreateAdmin} className="rounded-2xl border border-violet-200 bg-violet-50/40 p-6 space-y-4">
          <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <UserCog className="w-4 h-4 text-violet-700" /> Provision New Administrator & Set Accessible Permissions
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <label className="text-xs font-semibold text-slate-700">
              Admin Username *
              <input
                required
                placeholder="e.g. nellore_admin"
                value={newAdmin.username}
                onChange={(e) => setNewAdmin({ ...newAdmin, username: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>
            <label className="text-xs font-semibold text-slate-700">
              Password * (min 8 chars)
              <input
                required
                minLength={8}
                type="password"
                value={newAdmin.password}
                onChange={(e) => setNewAdmin({ ...newAdmin, password: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>
            <label className="text-xs font-semibold text-slate-700">
              Mobile (optional)
              <input
                value={newAdmin.mobile_number}
                onChange={(e) => setNewAdmin({ ...newAdmin, mobile_number: e.target.value })}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              />
            </label>
            <label className="text-xs font-semibold text-slate-700">
              Role Preset
              <select
                value={newAdmin.access_level}
                onChange={(e) => handlePresetChange(e.target.value, false)}
                className="mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-normal"
              >
                {Object.entries(rolePresets).map(([key, info]) => (
                  <option key={key} value={key}>{info.label}</option>
                ))}
                <option value="CUSTOM">Custom Permissions</option>
              </select>
            </label>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-bold text-slate-700">Grant Accessible Permissions:</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {availablePermissions.map((p) => (
                <label
                  key={p.key}
                  className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white p-2.5 text-xs cursor-pointer hover:border-violet-300"
                >
                  <input
                    type="checkbox"
                    checked={newAdmin.permissions.includes(p.key)}
                    onChange={() => toggleNewAdminPermission(p.key)}
                    className="mt-0.5 rounded border-slate-300 text-violet-700"
                  />
                  <div>
                    <p className="font-bold text-slate-800">{p.label}</p>
                    <p className="text-[10px] text-slate-500">{p.key}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-bold text-slate-700 flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5 text-violet-700" /> City Location Scope:
            </p>
            <div className="flex flex-wrap gap-2">
              {CITY_OPTIONS.map((city) => {
                const selected = newAdmin.allowed_cities.includes(city);
                return (
                  <button
                    key={city}
                    type="button"
                    onClick={() => toggleNewAdminCity(city)}
                    className={`px-3 py-1 rounded-lg text-xs font-bold border ${
                      selected
                        ? "bg-violet-700 text-white border-violet-700"
                        : "bg-white text-slate-700 border-slate-300"
                    }`}
                  >
                    {city}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowNewAdmin(false)}
              className="px-4 py-2 rounded-xl border border-slate-300 bg-white text-xs font-bold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 rounded-xl bg-violet-700 hover:bg-violet-800 text-white text-xs font-extrabold disabled:opacity-60"
            >
              {saving ? "Creating Admin..." : "Create Admin Account"}
            </button>
          </div>
        </form>
      )}

      {/* Admin Accounts Governance Table */}
      {canManageAdmins && adminAccounts.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Users className="w-4 h-4 text-violet-700" />
              <h3 className="text-sm font-bold text-slate-900">Administrator Accounts & Permission Matrix</h3>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-5 py-3">Username</th>
                  <th className="px-5 py-3">Access Level</th>
                  <th className="px-5 py-3">City Scope</th>
                  <th className="px-5 py-3">Granted Permissions</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Configure</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {adminAccounts.map((acc) => (
                  <tr key={acc.admin_id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-bold text-slate-900">{acc.username}</td>
                    <td className="px-5 py-3">
                      <span className="px-2.5 py-0.5 rounded-full bg-violet-50 text-violet-800 border border-violet-200 font-bold text-[10px]">
                        {acc.access_level}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-slate-700 font-semibold">
                      {(acc.allowed_cities || ["ALL"]).join(", ")}
                    </td>
                    <td className="px-5 py-3">
                      <span className="font-semibold text-slate-800">
                        {acc.permissions.length} / {availablePermissions.length} enabled
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${acc.is_active ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
                        {acc.is_active ? "ACTIVE" : "DISABLED"}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setEditingAccount({ ...acc })}
                        className="px-3 py-1.5 rounded-lg border border-violet-200 bg-violet-50 hover:bg-violet-100 text-violet-800 font-bold"
                      >
                        Edit Access
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Edit Existing Admin Permissions Modal */}
      {editingAccount && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleSaveAccountPermissions}
            className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-4"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Shield className="w-5 h-5 text-violet-700" />
                <h3 className="text-base font-extrabold text-slate-900">
                  Configure Permissions · {editingAccount.username}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setEditingAccount(null)}
                className="text-xs font-bold text-slate-500 hover:text-slate-800"
              >
                Close
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="text-xs font-semibold text-slate-700">
                Role Preset
                <select
                  value={editingAccount.access_level}
                  onChange={(e) => handlePresetChange(e.target.value, true)}
                  className="mt-1 block w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                >
                  {Object.entries(rolePresets).map(([key, info]) => (
                    <option key={key} value={key}>{info.label}</option>
                  ))}
                  <option value="CUSTOM">Custom Permissions</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs font-bold text-slate-700 pt-5">
                <input
                  type="checkbox"
                  checked={editingAccount.is_active}
                  disabled={editingAccount.admin_id === profile?.admin_id}
                  onChange={(e) => setEditingAccount({ ...editingAccount, is_active: e.target.checked })}
                  className="rounded border-slate-300"
                />
                Admin Account Active
              </label>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-bold text-slate-700">Accessible Permissions:</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {availablePermissions.map((p) => {
                  const checked = editingAccount.permissions.includes(p.key);
                  return (
                    <label
                      key={p.key}
                      className="flex items-start gap-2 rounded-xl border border-slate-200 p-2.5 text-xs cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          const next = checked
                            ? editingAccount.permissions.filter((k) => k !== p.key)
                            : [...editingAccount.permissions, p.key];
                          setEditingAccount({
                            ...editingAccount,
                            access_level: "CUSTOM",
                            permissions: next,
                          });
                        }}
                        className="mt-0.5 rounded border-slate-300"
                      />
                      <div>
                        <p className="font-bold text-slate-800">{p.label}</p>
                        <p className="text-[10px] text-slate-500">{p.key}</p>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-bold text-slate-700">Allowed Cities:</p>
              <div className="flex flex-wrap gap-2">
                {CITY_OPTIONS.map((city) => {
                  const selected = editingAccount.allowed_cities.includes(city);
                  return (
                    <button
                      key={city}
                      type="button"
                      onClick={() => {
                        if (city === "ALL") {
                          setEditingAccount({ ...editingAccount, allowed_cities: ["ALL"] });
                          return;
                        }
                        const withoutAll = editingAccount.allowed_cities.filter((c) => c !== "ALL");
                        const next = withoutAll.includes(city)
                          ? withoutAll.filter((c) => c !== city)
                          : [...withoutAll, city];
                        setEditingAccount({
                          ...editingAccount,
                          allowed_cities: next.length ? next : ["ALL"],
                        });
                      }}
                      className={`px-3 py-1 rounded-lg text-xs font-bold border ${
                        selected
                          ? "bg-violet-700 text-white border-violet-700"
                          : "bg-white text-slate-700 border-slate-300"
                      }`}
                    >
                      {city}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setEditingAccount(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-bold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-5 py-2 rounded-xl bg-violet-700 hover:bg-violet-800 text-white text-xs font-extrabold disabled:opacity-60"
              >
                {saving ? "Saving..." : "Save Permissions"}
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
