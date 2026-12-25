import json
from typing import Dict, List, Any, Optional

ADMIN_PERMISSION_DEFINITIONS: List[Dict[str, str]] = [
    {
        "key": "manage_hospitals",
        "label": "Manual Hospital Entry & Editing",
        "description": "Add new hospitals and edit addresses, phones, specialties, coordinates, facilities, and beds.",
        "category": "Directory",
    },
    {
        "key": "verify_hospitals",
        "label": "Hospital Verification & Quality Control",
        "description": "Review hospital licenses/documents, verify entries, approve listing, or suspend facilities.",
        "category": "Directory",
    },
    {
        "key": "manage_departments",
        "label": "Departments & Specializations",
        "description": "Create, edit, activate/deactivate departments and assign medical specialties across hospitals.",
        "category": "Directory",
    },
    {
        "key": "manage_doctors",
        "label": "Doctor Accounts & Licensing",
        "description": "Create, edit, approve/reject doctors, verify medical registration, and assign hospitals/departments.",
        "category": "Clinical",
    },
    {
        "key": "manage_patients",
        "label": "Patient Directory & Account Governance",
        "description": "View patient account directory, verify duplicates, and manage account activation/recovery without unrestricted EHR exposure.",
        "category": "Clinical",
    },
    {
        "key": "manage_appointments",
        "label": "Appointment Oversight & Overrides",
        "description": "Monitor appointments across hospitals and record authorized status corrections.",
        "category": "Clinical",
    },
    {
        "key": "manage_emergencies",
        "label": "Emergency Monitoring & Coordination",
        "description": "Monitor hospital emergency queues and dispatch operational staff notifications.",
        "category": "Operations",
    },
    {
        "key": "manage_help_desk",
        "label": "Complaints & Support Resolution",
        "description": "Manage patient, doctor, and hospital complaints plus support desk tickets.",
        "category": "Operations",
    },
    {
        "key": "manage_notifications",
        "label": "Announcements & Notification Dispatch",
        "description": "Publish platform announcements and targeted hospital/doctor/patient notices.",
        "category": "Operations",
    },
    {
        "key": "manage_ai_models",
        "label": "AI & ML Monitoring",
        "description": "Inspect trained waiting-time model performance, error distributions, and AI assistant usage.",
        "category": "Intelligence",
    },
    {
        "key": "manage_reports",
        "label": "Reports & Analytics Export",
        "description": "Generate hospital, doctor, appointment, and AI performance reports with Excel/PDF export.",
        "category": "Intelligence",
    },
    {
        "key": "view_financials",
        "label": "Fee Schedule & Financial Monitoring",
        "description": "View verified treatment fee schedules and supported transaction telemetry.",
        "category": "Operations",
    },
    {
        "key": "manage_settings",
        "label": "Platform System Settings",
        "description": "Configure branding, supported cities/states, appointment rules, maintenance mode, and backups.",
        "category": "Security",
    },
    {
        "key": "view_audit_logs",
        "label": "Tamper-Evident Audit Trail",
        "description": "Inspect chronological administrative activity logs across all modules.",
        "category": "Security",
    },
    {
        "key": "manage_admin_permissions",
        "label": "Admin Access & Permission Matrix",
        "description": "Create administrative accounts and configure role presets, permissions, and city scopes.",
        "category": "Security",
    },
]

ALL_PERMISSION_KEYS: List[str] = [p["key"] for p in ADMIN_PERMISSION_DEFINITIONS]

ADMIN_ROLE_PRESETS: Dict[str, Dict[str, Any]] = {
    "SUPER_ADMIN": {
        "label": "Super Admin (Platform-Wide Access)",
        "permissions": ALL_PERMISSION_KEYS,
    },
    "HOSPITAL_ADMIN": {
        "label": "Hospital Administrator",
        "permissions": [
            "manage_hospitals", "manage_departments", "manage_doctors",
            "manage_appointments", "manage_emergencies", "manage_reports", "view_audit_logs",
        ],
    },
    "VERIFICATION_OFFICER": {
        "label": "Verification Officer",
        "permissions": [
            "verify_hospitals", "manage_hospitals", "manage_doctors", "view_audit_logs",
        ],
    },
    "SUPPORT_ADMIN": {
        "label": "Support Administrator",
        "permissions": [
            "manage_help_desk", "manage_patients", "manage_appointments", "manage_notifications",
        ],
    },
    "ANALYTICS_ADMIN": {
        "label": "Analytics Administrator",
        "permissions": [
            "manage_reports", "manage_ai_models", "view_financials", "view_audit_logs",
        ],
    },
    "CLINICAL_OPS_ADMIN": {
        "label": "Clinical Operations Admin",
        "permissions": ["manage_doctors", "manage_appointments", "manage_emergencies", "view_audit_logs"],
    },
}


def parse_json_list(raw: Any, default: List[str]) -> List[str]:
    if not raw:
        return list(default)
    if isinstance(raw, list):
        return [str(x) for x in raw]
    try:
        parsed = json.loads(str(raw))
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except Exception:
        pass
    return list(default)


def get_admin_permissions(admin: Any) -> List[str]:
    access_level = getattr(admin, "access_level", "SUPER_ADMIN") or "SUPER_ADMIN"
    raw = getattr(admin, "permissions", None)
    if not raw:
        if access_level == "SUPER_ADMIN":
            return list(ALL_PERMISSION_KEYS)
        preset = ADMIN_ROLE_PRESETS.get(access_level)
        return list(preset["permissions"]) if preset else list(ALL_PERMISSION_KEYS)
    perms = parse_json_list(raw, ALL_PERMISSION_KEYS)
    if access_level == "SUPER_ADMIN" and len(perms) == 9:
        # Seamless upgrade for legacy SUPER_ADMIN accounts that saved all 9 prior permissions
        return list(ALL_PERMISSION_KEYS)
    return [p for p in perms if p in ALL_PERMISSION_KEYS]


def get_admin_allowed_cities(admin: Any) -> List[str]:
    raw = getattr(admin, "allowed_cities", None)
    cities = parse_json_list(raw, ["ALL"])
    return cities or ["ALL"]


def has_admin_permission(admin: Any, permission: str) -> bool:
    if (getattr(admin, "access_level", "") or "").upper() == "SUPER_ADMIN" and not getattr(admin, "permissions", None):
        return True
    return permission in get_admin_permissions(admin)


def admin_can_access_city(admin: Any, city: Optional[str]) -> bool:
    allowed = get_admin_allowed_cities(admin)
    if not allowed or any(str(c).upper() == "ALL" for c in allowed):
        return True
    if not city:
        return False
    city_l = city.strip().lower()
    return any(str(c).strip().lower() == city_l for c in allowed)
