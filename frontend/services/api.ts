import {
  AuthResponse,
  DoctorProfile,
  Hospital,
  HospitalDiscoveryResponse,
  PatientProfile,
  SearchHospitalsResponse,
  User,
  DoctorSummary,
  DoctorAvailability,
  AppointmentSlot,
  Appointment,
  DoctorAppointment,
  DoctorDashboardData,
  AdminDoctor,
  AdminAppointment,
  AuditLog,
  EmergencyCase,
  HelpChatResponse,
  ConvertedPrescriptionResult,
  DoctorPrescriptionAssist,
} from "@/types";
import { clearAuthSession, getStoredToken } from "@/lib/auth";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api";

class ApiError extends Error {
  status: number;
  data: any;

  constructor(status: number, message: string, data?: any) {
    super(message);
    this.status = status;
    this.data = data;
    this.name = "ApiError";
  }
}

async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };

  const token = getStoredToken();
  if (token && !headers["Authorization"]) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const method = (options.method || "GET").toUpperCase();
  const maxAttempts = method === "GET" ? 2 : 1;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const response = await fetch(url, {
        ...options,
        headers,
      });

      const contentType = response.headers.get("content-type");
      let data: any = null;
      if (contentType && contentType.includes("application/json")) {
        data = await response.json();
      } else {
        data = await response.text();
      }

      if (!response.ok) {
        if (response.status === 401 && typeof window !== "undefined" && !endpoint.startsWith("/auth/")) {
          const path = window.location.pathname || "";
          clearAuthSession();
          if (path.startsWith("/admin") && !path.startsWith("/admin/login")) {
            window.location.replace("/admin/login");
          } else if (path.startsWith("/doctor") && !path.startsWith("/doctor/login")) {
            window.location.replace("/doctor/login");
          } else if (path.startsWith("/receptionist") && !path.startsWith("/receptionist/login")) {
            window.location.replace("/receptionist/login");
          }
        }
        const errorMsg =
          (data && typeof data === "object" && (data.detail || data.message)) ||
          `HTTP error ${response.status}`;
        throw new ApiError(response.status, errorMsg, data);
      }

      return data as T;
    } catch (err: any) {
      if (err instanceof ApiError) {
        throw err;
      }
      if (attempt < maxAttempts) {
        await new Promise((resolve) => setTimeout(resolve, 450));
        continue;
      }
      throw new ApiError(0, err.message || "Network connection to backend API failed. Please try again.", null);
    }
  }
  throw new ApiError(0, "Network connection to backend API failed. Please try again.", null);
}

export const api = {
  // Authentication
  registerPatient: (payload: {
    username: string;
    mobile_number: string;
    password: string;
    confirm_password: string;
    full_name?: string;
  }) =>
    apiRequest<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),


  login: (payload: { username: string; password: string; role?: string }) =>
    apiRequest<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  hospitalLogin: (payload: { username: string; password: string; role?: string }) =>
    apiRequest<AuthResponse>("/auth/hospital/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logout: () =>
    apiRequest<{ message: string }>("/auth/logout", {
      method: "POST",
    }),

  getCurrentUser: () => apiRequest<User>("/auth/me"),

  // Patient
  getPatientProfile: () => apiRequest<PatientProfile>("/patients/me"),

  updatePatientProfile: (updates: Partial<PatientProfile>) =>
    apiRequest<PatientProfile>("/patients/me", {
      method: "PUT",
      body: JSON.stringify(updates),
    }),

  // Location
  updateLocation: (payload: {
    latitude: number;
    longitude: number;
    address?: string;
    city?: string;
    accuracy?: number;
    timestamp?: number;
  }) =>
    apiRequest<{ success: boolean; message: string; latitude: number; longitude: number; location_name: string }>(
      "/location",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  // Hospitals
  getHospitals: (limit: number = 50) =>
    apiRequest<Hospital[]>(`/hospitals?limit=${limit}`),

  getNearbyHospitals: (lat?: number, lon?: number, emergencyOnly: boolean = false) => {
    const params = new URLSearchParams();
    if (lat !== undefined && lat !== null) params.append("lat", lat.toString());
    if (lon !== undefined && lon !== null) params.append("lon", lon.toString());
    if (emergencyOnly) params.append("emergency_only", "true");
    return apiRequest<Hospital[]>(`/hospitals/nearby?${params.toString()}`);
  },

  discoverHospitals: (lat: number, lon: number, radiusMeters: number = 10000) =>
    apiRequest<HospitalDiscoveryResponse>(
      `/hospitals/discover?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}&radius_meters=${encodeURIComponent(radiusMeters)}`
    ),

  geocodeLocation: (address: string) =>
    apiRequest<{ address: string; latitude: number; longitude: number }>(
      "/hospitals/geocode",
      { method: "POST", body: JSON.stringify({ address }) }
    ),

  autocompleteLocation: (input: string) =>
    apiRequest<{ provider: string; suggestions: Array<{ place_id: string; text: string }> }>(
      `/hospitals/autocomplete?input=${encodeURIComponent(input)}`
    ),

  getHospitalById: (id: number, lat?: number, lon?: number) => {
    const params = new URLSearchParams();
    if (lat != null) params.set("lat", String(lat));
    if (lon != null) params.set("lon", String(lon));
    return apiRequest<Hospital>(`/hospitals/${id}${params.size ? `?${params.toString()}` : ""}`);
  },

  getHospitalDoctors: (hospitalId: number, department?: string, targetDate?: string) => {
    const sp = new URLSearchParams();
    if (department) sp.set("department", department);
    if (targetDate) sp.set("target_date", targetDate);
    const qs = sp.toString();
    return apiRequest<DoctorSummary[]>(`/hospitals/${hospitalId}/doctors${qs ? `?${qs}` : ""}`);
  },

  ensureBookableHospital: (hospital: Partial<Hospital> & { name: string }) =>
    apiRequest<Hospital>("/hospitals/ensure-bookable", {
      method: "POST",
      body: JSON.stringify({
        id: hospital.id,
        place_id: hospital.place_id,
        name: hospital.name,
        address: hospital.address,
        city: hospital.city,
        state: hospital.state,
        latitude: hospital.latitude,
        longitude: hospital.longitude,
        hospital_type: hospital.hospital_type || hospital.primary_type,
        phone: hospital.phone,
      }),
    }),

  searchHospitalsByProblem: (payload: {
    query: string;
    latitude?: number;
    longitude?: number;
    city?: string;
  }) =>
    apiRequest<SearchHospitalsResponse>("/hospitals/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Doctor
  getDoctorProfile: () => apiRequest<DoctorProfile>("/doctors/me"),
  getDoctorDashboard: async (targetDate?: string) => {
    const url = targetDate ? `/doctors/dashboard?target_date=${encodeURIComponent(targetDate)}` : "/doctors/dashboard";
    const data = await apiRequest<any>(url);
    return {
      ...data,
      status: data.current_status,
      today_appointments: data.stats?.total_today ?? 0,
      waiting_patients: data.stats?.waiting ?? 0,
      in_consultation: data.currently_in_consultation ? 1 : 0,
      completed_consultations: data.stats?.completed ?? 0,
      remaining_appointments: data.stats?.waiting ?? 0,
      queue: data.active_queue ?? [],
    } as DoctorDashboardData;
  },
  getDoctorAppointments: async (selectedDate?: string) => {
    const data = await api.getDoctorDashboard(selectedDate);
    return (data.queue || []).map((item: any) => ({
      ...item,
      department: item.appointment_type || "Consultation",
      requirement: item.symptoms,
      scheduled_at: item.scheduled_at || new Date().toISOString(),
      appointment_code: item.appointment_code,
    })) as DoctorAppointment[];
  },
  getDoctorEmergencyPatients: async () => {
    try {
      const profile = await api.getDoctorProfile();
      const cases = await api.getActiveEmergencies(profile.hospital_id);
      return (cases || []).map((emergency) => ({
        id: emergency.id,
        case_id: emergency.case_id,
        appointment_code: emergency.case_id,
        patient_name: emergency.patient_name,
        patient_id: 0,
        department: "Emergency care",
        requirement: emergency.patient_symptoms,
        scheduled_at: emergency.created_at,
        status: "WAITING" as const,
        token: emergency.case_id,
        estimated_wait_minutes: 0,
      })) as DoctorAppointment[];
    } catch {
      return [] as DoctorAppointment[];
    }
  },
  updateDoctorAppointmentStatus: async (appointmentId: number, status: "WAITING" | "IN_CONSULTATION" | "COMPLETED" | "NO_SHOW") => {
    const action = status === "IN_CONSULTATION" ? "START_CONSULTATION" : status === "COMPLETED" ? "COMPLETE" : status === "NO_SHOW" ? "MARK_NO_SHOW" : "CALL_NEXT";
    return apiRequest<any>("/doctors/queue/action", { method: "POST", body: JSON.stringify({ action, appointment_id: appointmentId }) });
  },
  callNextPatient: () => apiRequest<any>("/doctors/queue/action", { method: "POST", body: JSON.stringify({ action: "CALL_NEXT" }) }),
  getDoctorPrescriptionAssist: (query: string, symptoms?: string) =>
    apiRequest<DoctorPrescriptionAssist>(
      `/doctors/prescription-assist?query=${encodeURIComponent(query)}${symptoms ? `&symptoms=${encodeURIComponent(symptoms)}` : ""}`
    ),
  // 12-Module Doctors Portal Suite
  getDoctorPortalDashboard: (targetDate?: string) =>
    apiRequest<any>(`/doctors/portal/dashboard${targetDate ? `?target_date=${encodeURIComponent(targetDate)}` : ""}`),
  getDoctorPatients: (q?: string, filterStatus: string = "ALL") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (filterStatus) params.set("filter_status", filterStatus);
    return apiRequest<{ total: number; patients: any[] }>(`/doctors/portal/patients?${params.toString()}`);
  },
  getDoctorPatientDetail: (patientId: number) =>
    apiRequest<any>(`/doctors/portal/patients/${patientId}`),
  addDoctorPatientRecord: (patientId: number, payload: {
    record_type: string;
    title: string;
    summary?: string;
    data?: Record<string, any>;
    appointment_id?: number;
    is_critical?: boolean;
  }) =>
    apiRequest<{ success: boolean; id: number; message: string }>(`/doctors/portal/patients/${patientId}/records`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDoctorPortalAppointments: (params?: { targetDate?: string; statusFilter?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.targetDate) qs.set("target_date", params.targetDate);
    if (params?.statusFilter) qs.set("status_filter", params.statusFilter);
    if (params?.search) qs.set("search", params.search);
    return apiRequest<{ total: number; appointments: any[] }>(`/doctors/portal/appointments?${qs.toString()}`);
  },
  performDoctorAppointmentAction: (
    appointmentId: number,
    payload: { action: string; reason?: string; priority_level?: string; instructions?: string }
  ) =>
    apiRequest<any>(`/doctors/portal/appointments/${appointmentId}/action`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  rescheduleDoctorAppointment: (
    appointmentId: number,
    payload: { target_date: string; start_time: string; reason?: string }
  ) =>
    apiRequest<any>(`/doctors/portal/appointments/${appointmentId}/reschedule`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  createWalkInAppointment: (payload: {
    patient_id?: number;
    patient_name?: string;
    patient_phone?: string;
    appointment_type?: string;
    symptoms: string;
    priority_level?: string;
    is_emergency?: boolean;
  }) =>
    apiRequest<any>("/doctors/portal/appointments/walk-in", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  scheduleDoctorFollowUp: (payload: {
    patient_id: number;
    source_appointment_id?: number;
    target_date: string;
    start_time: string;
    notes?: string;
  }) =>
    apiRequest<any>("/doctors/portal/appointments/follow-up", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDoctorScheduleCalendar: (startDate?: string, days: number = 30) => {
    const qs = new URLSearchParams({ days: String(days) });
    if (startDate) qs.set("start_date", startDate);
    return apiRequest<any>(`/doctors/portal/schedule/calendar?${qs.toString()}`);
  },
  addDoctorHoliday: (payload: { holiday_date: string; title: string; notes?: string }) =>
    apiRequest<any>("/doctors/portal/schedule/holidays", { method: "POST", body: JSON.stringify(payload) }),
  deleteDoctorHoliday: (holidayId: number) =>
    apiRequest<any>(`/doctors/portal/schedule/holidays/${holidayId}`, { method: "DELETE" }),
  getDoctorAIWaitingTime: (preferredModel: string = "HYBRID_ENSEMBLE") =>
    apiRequest<any>(`/doctors/portal/ai/waiting-time?preferred_model=${encodeURIComponent(preferredModel)}`),
  recalculateDoctorQueueAI: (reason: string, notifyPatients: boolean = true) =>
    apiRequest<any>(`/doctors/portal/ai/recalculate?reason=${encodeURIComponent(reason)}&notify_patients=${notifyPatients}`, {
      method: "POST",
    }),
  getDoctorEmergenciesPortal: (includeHistory: boolean = true) =>
    apiRequest<any>(`/doctors/portal/emergencies?include_history=${includeHistory}`),
  intakeDoctorEmergency: (payload: {
    patient_name: string;
    patient_phone: string;
    patient_symptoms: string;
    priority?: string;
    vital_signs?: Record<string, string>;
    medical_history?: string;
    allergies?: string;
    triage_assessment?: string;
    specialist_coordination?: string;
    recalculate_queue?: boolean;
  }) =>
    apiRequest<any>("/doctors/portal/emergencies/intake", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateDoctorEmergencyStatus: (
    emergencyId: number,
    payload: {
      arrival_status: string;
      priority?: string;
      vital_signs?: Record<string, string>;
      medical_history?: string;
      allergies?: string;
      triage_assessment?: string;
      specialist_coordination?: string;
      resolution_notes?: string;
      recalculate_queue?: boolean;
    }
  ) =>
    apiRequest<any>(`/doctors/portal/emergencies/${emergencyId}/status`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getDoctorPrescriptionsPortal: (q?: string) =>
    apiRequest<any>(`/doctors/portal/prescriptions${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  validateDoctorPrescriptionSafety: (payload: { patient_id?: number; medications: any[] }) =>
    apiRequest<any>("/doctors/portal/prescriptions/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  renewDoctorPrescription: (appointmentId: number, targetAppointmentId?: number) =>
    apiRequest<any>(`/doctors/portal/prescriptions/renew/${appointmentId}`, {
      method: "POST",
      body: JSON.stringify({ target_appointment_id: targetAppointmentId }),
    }),
  askDoctorAICopilot: (payload: {
    query: string;
    mode?: string;
    patient_id?: number;
    appointment_id?: number;
  }) =>
    apiRequest<any>("/doctors/portal/ai/assistant", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDoctorAnalytics: (period: string = "MONTHLY", startDate?: string, endDate?: string) => {
    const qs = new URLSearchParams({ period });
    if (startDate) qs.set("start_date", startDate);
    if (endDate) qs.set("end_date", endDate);
    return apiRequest<any>(`/doctors/portal/analytics?${qs.toString()}`);
  },
  getDoctorNotifications: (category: string = "ALL", unreadOnly: boolean = false) =>
    apiRequest<any>(`/doctors/portal/notifications?category=${encodeURIComponent(category)}&unread_only=${unreadOnly}`),
  markDoctorNotificationRead: (id: number) =>
    apiRequest<any>(`/doctors/portal/notifications/${id}/read`, { method: "PUT" }),
  markAllDoctorNotificationsRead: () =>
    apiRequest<any>("/doctors/portal/notifications/read-all", { method: "PUT" }),
  getDoctorFullProfile: () => apiRequest<any>("/doctors/portal/profile"),
  updateDoctorFullProfile: (payload: Record<string, any>) =>
    apiRequest<any>("/doctors/portal/profile", { method: "PUT", body: JSON.stringify(payload) }),
  getDoctorSettings: () => apiRequest<any>("/doctors/portal/settings"),
  updateDoctorSettings: (payload: Record<string, any>) =>
    apiRequest<any>("/doctors/portal/settings", { method: "PUT", body: JSON.stringify(payload) }),
  changeDoctorPassword: (payload: { current_password: string; new_password: string }) =>
    apiRequest<any>("/doctors/portal/settings/change-password", { method: "POST", body: JSON.stringify(payload) }),
  uploadDoctorPrescription: (
    appointmentId: number,
    payload: {
      diagnosis: string;
      patient_plain_summary?: string;
      clinical_advice?: string;
      follow_up_date?: string;
      cautions?: string;
      when_to_seek_help?: string;
      vitals?: Record<string, string>;
      medications: any[];
      mark_completed?: boolean;
      source?: string;
      uploaded_scan_name?: string;
    }
  ) =>
    apiRequest<{
      success: boolean;
      message: string;
      appointment_id: number;
      prescription_id: string;
      prescription: any;
    }>(`/doctors/appointments/${appointmentId}/prescription`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMyAvailability: (_selectedDate: string, payload: { status: string; consultation_minutes: number; reason?: string }) => {
    let backendStatus = payload.status;
    if (backendStatus === "ACTIVE") backendStatus = "AVAILABLE";
    if (backendStatus === "INACTIVE") backendStatus = "UNAVAILABLE";
    return apiRequest<any>("/doctors/status", { method: "POST", body: JSON.stringify({ status: backendStatus, reason: payload.reason }) });
  },
  getDoctorAvailability: async (doctorId: number) => {
    const dates = Array.from({ length: 7 }, (_, offset) => {
      const next = new Date(); next.setDate(next.getDate() + offset);
      return next.toISOString().slice(0, 10);
    });
    const schedules = await Promise.all(dates.map(async (date) => ({
      date,
      slots: await apiRequest<any[]>(`/appointments/doctor/${doctorId}/slots?target_date=${date}`),
    })));
    return schedules.map(({ date, slots }) => ({
      date,
      status: "ACTIVE",
      slots: slots.map((slot) => ({ ...slot, remaining_capacity: Math.max(0, slot.capacity - slot.booked_count) })),
    })) as DoctorAvailability[];
  },
  getDoctorSlots: async (doctorId: number, date: string, appointmentType?: string) => {
    const sp = new URLSearchParams({ target_date: date });
    if (appointmentType) sp.set("appointment_type", appointmentType);
    const slots = await apiRequest<any[]>(`/appointments/doctor/${doctorId}/slots?${sp.toString()}`);
    return slots.map((slot) => ({ ...slot, remaining_capacity: Math.max(0, slot.capacity - slot.booked_count) })) as AppointmentSlot[];
  },
  recommendAppointment: async (doctor_id: number, hospital_id?: number, requirement?: string) => {
    const result = await apiRequest<any>("/appointments/recommend", { method: "POST", body: JSON.stringify({ doctor_id, hospital_id, department_name: requirement }) });
    if (!result.found || !result.recommendation) return null;
    const item = result.recommendation;
    return {
      doctor_id,
      estimated_wait_minutes: item.estimated_wait_minutes,
      rationale: item.why_this_slot?.join(". ") || "Earliest suitable available slot.",
      slot: { id: item.slot_id, starts_at: new Date(`${item.date}T${item.start_time}`).toISOString(), capacity: 1, booked_count: 0, remaining_capacity: 1, status: "AVAILABLE" as const },
    };
  },
  createAppointment: (payload: {
    hospital_id?: number;
    doctor_id?: number;
    slot_id: number;
    department?: string;
    appointment_type?: string;
    requirement?: string;
    symptoms?: string;
  }) =>
    apiRequest<Appointment>("/appointments/book", {
      method: "POST",
      body: JSON.stringify({
        slot_id: payload.slot_id,
        appointment_type: payload.appointment_type || "General Consultation",
        requirement: payload.requirement,
        symptoms: payload.symptoms || payload.requirement,
      }),
    }),
  getMyAppointments: async (status?: string) => {
    const appointments = await apiRequest<Appointment[]>("/appointments/my");
    return status ? appointments.filter((appointment) => appointment.status === status) : appointments;
  },
  getLiveQueueOverview: (city?: string) =>
    apiRequest<{
      dataset_records: number;
      overall_avg_time: number;
      hospitals: Array<{
        hospital_id: number;
        hospital_name: string;
        city: string;
        area: string;
        doctor_name: string;
        department: string;
        waiting_time: number;
        avg_time: number;
        patients_ahead: number;
        status_label: string;
      }>;
    }>(`/appointments/live-queue-overview${city ? `?city=${encodeURIComponent(city)}` : ""}`),
  cancelAppointment: (appointmentId: number) => apiRequest<{ success: boolean; message: string }>(`/appointments/${appointmentId}/cancel`, { method: "PUT" }),
  rescheduleAppointment: (appointmentId: number, slot_id: number) => apiRequest<Appointment>(`/appointments/${appointmentId}/reschedule`, { method: "PUT", body: JSON.stringify({ slot_id }) }),
  getHelpTopics: () => apiRequest<{ id: string; title: string; answer: string }[]>("/help/topics"),
  requestHelp: (topic: string, message: string) => apiRequest<{ id: number; status: string; message: string }>("/help/request-human", { method: "POST", body: JSON.stringify({ topic, message, category: "GENERAL", priority: "MEDIUM" }) }),
  askHelpDesk: (message: string) => apiRequest<HelpChatResponse>("/help/chat", { method: "POST", body: JSON.stringify({ message }) }),

  // Emergency operations — separate from normal scheduling and never blocked by appointment logic.
  getEmergencyHospitals: (lat?: number, lon?: number) => apiRequest<Hospital[]>(`/emergency/hospitals?${lat != null && lon != null ? `lat=${lat}&lon=${lon}` : ""}`),
  getActiveEmergencies: (hospitalId?: number) => apiRequest<EmergencyCase[]>(`/emergency/active${hospitalId ? `?hospital_id=${hospitalId}` : ""}`),
  triggerEmergency: (payload: { hospital_id: number; patient_name: string; patient_phone: string; patient_symptoms: string; latitude?: number; longitude?: number; location_address?: string; priority?: string }) => apiRequest<EmergencyCase>("/emergency/trigger", { method: "POST", body: JSON.stringify(payload) }),
  acknowledgeEmergency: (caseId: string) => apiRequest<{ success: boolean; message: string; arrival_status: string }>(`/emergency/acknowledge/${encodeURIComponent(caseId)}`, { method: "POST" }),

  // Admin
  getAdminDashboard: () => apiRequest<any>("/admin/dashboard"),
  getMyAdminPermissions: () => apiRequest<any>("/admin/permissions/me"),
  getAdminPermissionUsers: () => apiRequest<any[]>("/admin/permissions/users"),
  createAdminAccount: (payload: {
    username: string;
    password: string;
    access_level: string;
    permissions?: string[];
    allowed_cities?: string[];
    mobile_number?: string;
  }) => apiRequest<any>("/admin/permissions/users", { method: "POST", body: JSON.stringify(payload) }),
  updateAdminAccountPermissions: (
    adminId: number,
    payload: { access_level?: string; permissions?: string[]; allowed_cities?: string[]; is_active?: boolean }
  ) => apiRequest<any>(`/admin/permissions/users/${adminId}`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminHospitals: (params?: { city?: string; state?: string; verification_status?: string; search?: string }) => {
    const query = new URLSearchParams();
    if (params?.city && params.city !== "ALL") query.set("city", params.city);
    if (params?.state && params.state !== "ALL") query.set("state", params.state);
    if (params?.verification_status && params.verification_status !== "ALL") query.set("verification_status", params.verification_status);
    if (params?.search) query.set("search", params.search);
    const qs = query.toString();
    return apiRequest<any[]>(`/admin/hospitals${qs ? `?${qs}` : ""}`);
  },
  createAdminHospital: (payload: any) => apiRequest<{ success: boolean; message: string; hospital_id: number; hospital?: any }>("/admin/hospitals", { method: "POST", body: JSON.stringify(payload) }),
  updateAdminHospital: (hospitalId: number, payload: any) =>
    apiRequest<{ success: boolean; message: string; hospital?: any }>(`/admin/hospitals/${hospitalId}`, { method: "PUT", body: JSON.stringify(payload) }),
  verifyAdminHospital: (hospitalId: number, statusValue: string) => apiRequest<{ success: boolean; message: string }>(`/admin/hospitals/${hospitalId}/verify?status_value=${encodeURIComponent(statusValue)}`, { method: "PUT" }),
  excludeAdminHospital: (hospitalId: number) => apiRequest<{ success: boolean; message: string }>(`/admin/hospitals/${hospitalId}/exclude`, { method: "POST" }),
  suspendAdminHospital: (hospitalId: number) => apiRequest<{ success: boolean; message: string }>(`/admin/hospitals/${hospitalId}/suspend`, { method: "POST" }),
  getAdminEmergencies: () => apiRequest<EmergencyCase[]>("/admin/emergency-cases"),
  getAdminFeedbackTelemetry: () => apiRequest<any>("/admin/feedback/telemetry"),
  getAdminDoctors: () => apiRequest<AdminDoctor[]>("/admin/doctors"),
  createAdminDoctor: (payload: { username: string; password: string; doctor_id: string; full_name: string; specialization: string; hospital_id: number; mobile_number?: string }) =>
    apiRequest<AdminDoctor>("/admin/doctors", { method: "POST", body: JSON.stringify(payload) }),
  updateAdminDoctor: (doctorId: number, payload: Partial<Pick<AdminDoctor, "full_name" | "specialization" | "hospital_id" | "is_active">>) =>
    apiRequest<AdminDoctor>(`/admin/doctors/${doctorId}`, { method: "PUT", body: JSON.stringify(payload) }),
  updateAdminDoctorAvailability: (doctorId: number, selectedDate: string, payload: { status: string; consultation_minutes: number; reason?: string }) =>
    apiRequest<{ doctor_id: number; date: string; status: string }>(`/admin/doctors/${doctorId}/availability/${selectedDate}`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminAppointments: (appointmentStatus?: string) => apiRequest<AdminAppointment[]>(`/admin/appointments${appointmentStatus ? `?appointment_status=${appointmentStatus}` : ""}`),
  updateAdminAppointmentStatus: (appointmentId: number, status: "WAITING" | "IN_CONSULTATION" | "COMPLETED" | "NO_SHOW", note?: string) =>
    apiRequest<Appointment>(`/admin/appointments/${appointmentId}/status`, { method: "PUT", body: JSON.stringify({ status, note }) }),
  getAuditLogs: () => apiRequest<AuditLog[]>("/admin/audit-logs"),
  // 16-Module Independent Admin Portal Suite
  getAdminPortalDashboard: (params?: { dateRange?: string; city?: string; hospitalId?: number; department?: string }) => {
    const qs = new URLSearchParams();
    if (params?.dateRange) qs.set("date_range", params.dateRange);
    if (params?.city && params.city !== "ALL") qs.set("city", params.city);
    if (params?.hospitalId) qs.set("hospital_id", String(params.hospitalId));
    if (params?.department && params.department !== "ALL") qs.set("department", params.department);
    return apiRequest<any>(`/admin/portal/dashboard?${qs.toString()}`);
  },
  getAdminHospitalSummary: (hospitalId: number) =>
    apiRequest<any>(`/admin/portal/hospitals/${hospitalId}/summary`),
  addAdminHospitalFacility: (hospitalId: number, payload: { name: string; description?: string }) =>
    apiRequest<any>(`/admin/portal/hospitals/${hospitalId}/facilities`, { method: "POST", body: JSON.stringify(payload) }),
  addAdminHospitalImage: (hospitalId: number, payload: { image_url: string; image_type?: string; caption?: string }) =>
    apiRequest<any>(`/admin/portal/hospitals/${hospitalId}/images`, { method: "POST", body: JSON.stringify(payload) }),
  getAdminPortalDoctors: (params?: { search?: string; hospitalId?: number; verificationStatus?: string; activeFilter?: string }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.hospitalId) qs.set("hospital_id", String(params.hospitalId));
    if (params?.verificationStatus) qs.set("verification_status", params.verificationStatus);
    if (params?.activeFilter) qs.set("active_filter", params.activeFilter);
    return apiRequest<{ total: number; doctors: any[] }>(`/admin/portal/doctors?${qs.toString()}`);
  },
  verifyAdminDoctor: (doctorId: number, payload: { verification_status: string; verification_note?: string }) =>
    apiRequest<any>(`/admin/portal/doctors/${doctorId}/verify`, { method: "PUT", body: JSON.stringify(payload) }),
  editAdminDoctorProfile: (doctorId: number, payload: Record<string, any>) =>
    apiRequest<any>(`/admin/portal/doctors/${doctorId}/profile`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminDoctorWorkload: (doctorId: number) =>
    apiRequest<any>(`/admin/portal/doctors/${doctorId}/workload`),
  getAdminPortalPatients: (params?: { search?: string; statusFilter?: string; duplicatesOnly?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.statusFilter) qs.set("status_filter", params.statusFilter);
    if (params?.duplicatesOnly) qs.set("duplicates_only", "true");
    return apiRequest<any>(`/admin/portal/patients?${qs.toString()}`);
  },
  toggleAdminPatientStatus: (patientId: number, isActive: boolean, reason?: string) =>
    apiRequest<any>(`/admin/portal/patients/${patientId}/status?is_active=${isActive}${reason ? `&reason=${encodeURIComponent(reason)}` : ""}`, {
      method: "PUT",
    }),
  getAdminPortalAppointments: (params?: { appointmentCode?: string; hospitalId?: number; doctorId?: number; patientQuery?: string; targetDate?: string; statusFilter?: string }) => {
    const qs = new URLSearchParams();
    if (params?.appointmentCode) qs.set("appointment_code", params.appointmentCode);
    if (params?.hospitalId) qs.set("hospital_id", String(params.hospitalId));
    if (params?.doctorId) qs.set("doctor_id", String(params.doctorId));
    if (params?.patientQuery) qs.set("patient_query", params.patientQuery);
    if (params?.targetDate) qs.set("target_date", params.targetDate);
    if (params?.statusFilter) qs.set("status_filter", params.statusFilter);
    return apiRequest<any>(`/admin/portal/appointments?${qs.toString()}`);
  },
  correctAdminAppointment: (appointmentId: number, payload: { status: string; note?: string }) =>
    apiRequest<any>(`/admin/portal/appointments/${appointmentId}/correct`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminDepartments: (hospitalId?: number, search?: string) => {
    const qs = new URLSearchParams();
    if (hospitalId) qs.set("hospital_id", String(hospitalId));
    if (search) qs.set("search", search);
    return apiRequest<{ total: number; departments: any[] }>(`/admin/portal/departments?${qs.toString()}`);
  },
  createAdminDepartment: (payload: { hospital_id: number; name: string; specialty_category?: string; description?: string; available?: boolean; emergency_available?: boolean }) =>
    apiRequest<any>("/admin/portal/departments", { method: "POST", body: JSON.stringify(payload) }),
  updateAdminDepartment: (departmentId: number, payload: Record<string, any>) =>
    apiRequest<any>(`/admin/portal/departments/${departmentId}`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminAIMonitoring: () => apiRequest<any>("/admin/portal/ai-monitoring"),
  getAdminPortalEmergencies: (statusFilter: string = "ALL") =>
    apiRequest<any>(`/admin/portal/emergencies?status_filter=${encodeURIComponent(statusFilter)}`),
  notifyAdminEmergencyStaff: (emergencyId: number, note?: string) =>
    apiRequest<any>(`/admin/portal/emergencies/${emergencyId}/notify-staff${note ? `?note=${encodeURIComponent(note)}` : ""}`, { method: "POST" }),
  getAdminReports: (params?: { period?: string; hospitalId?: number; department?: string }) => {
    const qs = new URLSearchParams();
    if (params?.period) qs.set("period", params.period);
    if (params?.hospitalId) qs.set("hospital_id", String(params.hospitalId));
    if (params?.department && params.department !== "ALL") qs.set("department", params.department);
    return apiRequest<any>(`/admin/portal/reports?${qs.toString()}`);
  },
  getAdminFinancials: () => apiRequest<any>("/admin/portal/financials"),
  getAdminNotificationsConsole: () => apiRequest<any>("/admin/portal/notifications"),
  dispatchAdminAnnouncement: (payload: { title: string; message: string; target_scope: string; target_hospital_id?: number; channel?: string; template_key?: string }) =>
    apiRequest<any>("/admin/portal/notifications/dispatch", { method: "POST", body: JSON.stringify(payload) }),
  getAdminComplaints: (sourceRole: string = "ALL", statusFilter: string = "ALL") =>
    apiRequest<any>(`/admin/portal/complaints?source_role=${encodeURIComponent(sourceRole)}&status_filter=${encodeURIComponent(statusFilter)}`),
  createAdminComplaint: (payload: { source_role: string; hospital_id?: number; category?: string; subject: string; description: string; priority?: string }) =>
    apiRequest<any>("/admin/portal/complaints", { method: "POST", body: JSON.stringify(payload) }),
  resolveAdminComplaint: (id: number, kind: string, payload: { status: string; assigned_staff?: string; resolution_note?: string }) =>
    apiRequest<any>(`/admin/portal/complaints/${id}/resolve?kind=${encodeURIComponent(kind)}`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminSecurityOverview: () => apiRequest<any>("/admin/portal/security/overview"),
  getAdminSystemSettings: () => apiRequest<any>("/admin/portal/settings"),
  updateAdminSystemSettings: (payload: Record<string, any>) =>
    apiRequest<any>("/admin/portal/settings", { method: "PUT", body: JSON.stringify(payload) }),
  getAdminVerificationQueue: (statusFilter: string = "ALL") =>
    apiRequest<any>(`/admin/portal/verification?status_filter=${encodeURIComponent(statusFilter)}`),
  addAdminVerificationDocument: (hospitalId: number, payload: { document_type: string; license_number?: string; issuer?: string; issued_date?: string; expiry_date?: string; document_url?: string; reviewer_note?: string }) =>
    apiRequest<any>(`/admin/portal/verification/${hospitalId}/documents`, { method: "POST", body: JSON.stringify(payload) }),
  reviewAdminVerificationDocument: (docId: number, payload: { status: string; reviewer_note?: string }) =>
    apiRequest<any>(`/admin/portal/verification/documents/${docId}`, { method: "PUT", body: JSON.stringify(payload) }),
  getAdminPortalAuditLogs: (params?: { adminUsername?: string; action?: string; module?: string; actionStatus?: string; startDate?: string; endDate?: string }) => {
    const qs = new URLSearchParams();
    if (params?.adminUsername) qs.set("admin_username", params.adminUsername);
    if (params?.action) qs.set("action", params.action);
    if (params?.module && params.module !== "ALL") qs.set("module", params.module);
    if (params?.actionStatus && params.actionStatus !== "ALL") qs.set("action_status", params.actionStatus);
    if (params?.startDate) qs.set("start_date", params.startDate);
    if (params?.endDate) qs.set("end_date", params.endDate);
    return apiRequest<any>(`/admin/portal/audit-logs?${qs.toString()}`);
  },
  updateDoctorSchedule: (payload: any) =>
    apiRequest<any>("/doctors/schedule", { method: "POST", body: JSON.stringify(payload) }),

  // Dynamic Waiting-Time, Queue Events & AI Assistance
  getSupportedLanguages: () =>
    apiRequest<{ total: number; languages: Array<{ code: string; name: string; native_name: string; region: string }> }>("/ai/languages"),
  translateUI: (targetLanguage: string, texts: string[]) =>
    apiRequest<{
      confirmed: boolean;
      language: string;
      language_name: string;
      language_native: string;
      live_translated: boolean;
      translations: Record<string, string>;
    }>("/ai/translate-ui", {
      method: "POST",
      body: JSON.stringify({ target_language: targetLanguage, texts }),
    }),
  chatWithAICareAssistant: (message: string, history?: any[], context?: any, language?: string) =>
    apiRequest<{
      reply: string;
      is_emergency: boolean;
      suggested_actions: string[];
      detected_intent: string;
      language?: string;
      language_name?: string;
      language_native?: string;
      provider?: string;
      openai_status?: string;
    }>(
      "/ai/chat",
      {
        method: "POST",
        body: JSON.stringify({
          message,
          history,
          language: language || context?.language,
          context,
        }),
      }
    ),
  getAppointmentWaitingTime: (id: number, preferredModel: string = "HYBRID_ENSEMBLE") =>
    apiRequest<any>(`/appointments/${id}/waiting-time?preferred_model=${encodeURIComponent(preferredModel)}`),
  triggerQueueEvent: (eventType: string, doctorId: number, appointmentId?: number, payload?: any) =>
    apiRequest<any>("/appointments/events", { method: "POST", body: JSON.stringify({ event_type: eventType, doctor_id: doctorId, appointment_id: appointmentId, payload: payload || {} }) }),
  understandPatientRequest: (message: string, appointmentId?: number) =>
    apiRequest<any>("/ai/understand-patient-request", { method: "POST", body: JSON.stringify({ message, appointment_id: appointmentId }) }),
  explainWaitingTime: (appointmentId: number, userQuestion?: string) =>
    apiRequest<any>("/ai/explain-waiting-time", { method: "POST", body: JSON.stringify({ appointment_id: appointmentId, user_question: userQuestion }) }),
  getAIModelComparison: () => apiRequest<any>("/ai/models/comparison"),
  trainAIModels: (epochsDl: number = 20) =>
    apiRequest<any>("/ai/models/train", { method: "POST", body: JSON.stringify({ use_synthetic_data: true, epochs_dl: epochsDl }) }),
  getClinicalEngineMetrics: () => apiRequest<any>("/ai/clinical/metrics"),
  trainClinicalEngine: (rebuildAssignments: boolean = true) =>
    apiRequest<any>(`/ai/clinical/train?rebuild_assignments=${rebuildAssignments}`, { method: "POST" }),
  getAIMonitoringTelemetry: () => apiRequest<any>("/ai/monitoring"),
  submitPatientFeedback: (payload: {
    appointment_id: number;
    hospital_id?: number;
    doctor_id?: number;
    rating: number;
    wait_time_rating?: number;
    category?: string;
    comment: string;
  }) =>
    apiRequest<{
      success: boolean;
      message: string;
      id: number;
      sentiment: string;
      feedback?: any;
      doctor_rating?: number;
      doctor_review_count?: number;
    }>(
      "/patients/feedback",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  getPatientFeedbackAnalysis: () =>
    apiRequest<any>("/patients/feedback/analysis"),
  getPrescriptionOCRMetrics: () =>
    apiRequest<{
      model_name: string;
      base_architecture: string;
      is_fine_tuned: boolean;
      datasets_count: number;
      total_train_samples?: number;
      total_test_samples?: number;
      cer?: number;
      wer?: number;
      char_accuracy_pct?: number;
      datasets?: Array<{ id: string; domain: string }>;
    }>("/ai/prescription-ocr/metrics"),
  convertPrescription: (payload: {
    image_data?: string;
    file_name?: string;
    text_content?: string;
    patient_name?: string;
  }) =>
    apiRequest<ConvertedPrescriptionResult>(
      "/ai/convert-prescription",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  saveConvertedPrescription: (payload: {
    doctor_name?: string;
    hospital_name?: string;
    specialization?: string;
    diagnosis?: string;
    patient_plain_summary?: string;
    clinical_advice?: string;
    follow_up?: string;
    cautions?: string;
    when_to_seek_help?: string;
    safety_note?: string;
    medications?: any[];
    daily_schedule?: any[];
    vitals?: Record<string, string>;
    date?: string;
  }) =>
    apiRequest<{
      success: boolean;
      message: string;
      appointment_id: number;
      prescription_code: string;
      prescription: any;
    }>(
      "/patients/prescriptions/save-converted",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  // Patient Emergency Assistance System
  getEmergencyCategories: () =>
    apiRequest<{
      helpline_national: string;
      helpline_ambulance: string;
      disclaimer: string;
      severity_note: string;
      statuses: string[];
      categories: any[];
    }>("/emergency/categories"),
  discoverEmergencyHospitals: (lat?: number, lon?: number, category?: string, radiusMeters: number = 30000) => {
    const params = new URLSearchParams();
    if (lat != null) params.set("lat", String(lat));
    if (lon != null) params.set("lon", String(lon));
    if (category) params.set("category", category);
    params.set("radius_meters", String(radiusMeters));
    return apiRequest<any>(`/emergency/nearby-hospitals?${params.toString()}`);
  },
  submitEmergencyRequest: (payload: {
    hospital_id: number;
    patient_name: string;
    patient_phone: string;
    emergency_category: string;
    patient_symptoms: string;
    latitude?: number;
    longitude?: number;
    location_address?: string;
    medical_history?: string;
    allergies?: string;
    uploaded_documents?: Array<{ name: string; content_type: string; size_bytes: number; summary_note?: string }>;
  }) =>
    apiRequest<any>("/emergency/requests", { method: "POST", body: JSON.stringify(payload) }),
  getMyEmergencyRequests: () => apiRequest<any[]>("/emergency/my"),
  trackEmergencyRequest: (caseId: string) => apiRequest<any>(`/emergency/requests/${encodeURIComponent(caseId)}`),
  escalateEmergencyRequest: (caseId: string) =>
    apiRequest<any>(`/emergency/requests/${encodeURIComponent(caseId)}/escalate`, { method: "POST" }),
  cancelEmergencyRequest: (caseId: string, reason?: string) =>
    apiRequest<any>(`/emergency/requests/${encodeURIComponent(caseId)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "Cancelled by patient" }),
    }),

  // Doctor Emergency + Urgent Approval Extensions
  getDoctorEmergencyTransferDoctors: () =>
    apiRequest<{
      hospital_id: number | null;
      hospital_name: string | null;
      doctors: Array<{
        id: number;
        full_name: string;
        specialization: string;
        qualification: string;
        status: string;
        is_available: boolean;
        experience_years: number;
      }>;
    }>("/doctors/portal/emergencies/hospital-doctors"),
  performDoctorEmergencyAction: (
    emergencyId: number,
    payload: {
      action: string;
      reason?: string;
      target_doctor_id?: number;
      triage_assessment?: string;
      specialist_coordination?: string;
      transfer_notes?: string;
      resolution_notes?: string;
      priority?: string;
      recalculate_queue?: boolean;
    }
  ) =>
    apiRequest<any>(`/doctors/portal/emergencies/${emergencyId}/action`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDoctorUrgentRequests: () => apiRequest<any>("/doctors/portal/urgent-requests"),
  reviewDoctorUrgentRequest: (requestId: number, payload: { approve: boolean; assigned_slot_id?: number; review_note?: string }) =>
    apiRequest<any>(`/doctors/portal/urgent-requests/${requestId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Admin Staff Receptionist Management
  getAdminReceptionists: () => apiRequest<any[]>("/admin/portal/receptionists"),
  createAdminReceptionist: (payload: {
    username: string;
    password: string;
    receptionist_id: string;
    full_name: string;
    hospital_id: number;
    department?: string;
    shift?: string;
    counter_number?: string;
    mobile_number?: string;
    email?: string;
  }) =>
    apiRequest<any>("/admin/portal/receptionists", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  toggleAdminReceptionistStatus: (recId: number, active: boolean) =>
    apiRequest<any>(`/admin/portal/receptionists/${recId}/status?active=${active}`, {
      method: "PUT",
    }),

  // Receptionist Portal Suite
  getReceptionistDashboard: () => apiRequest<any>("/receptionist/dashboard"),
  searchReceptionistPatients: (q?: string) =>
    apiRequest<any>(`/receptionist/patients${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  registerReceptionistPatient: (payload: {
    full_name: string;
    mobile_number: string;
    date_of_birth?: string;
    age?: number;
    gender?: string;
    email?: string;
    address?: string;
    blood_group?: string;
    emergency_contact?: string;
  }) =>
    apiRequest<any>("/receptionist/patients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateReceptionistPatient: (patientId: number, payload: Record<string, any>) =>
    apiRequest<any>(`/receptionist/patients/${patientId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getReceptionistPatientHistory: (patientId: number) =>
    apiRequest<any>(`/receptionist/patients/${patientId}/history`),
  getReceptionistAppointments: (params: { source?: string; status?: string; doctorId?: number; targetDate?: string; q?: string } = {}) => {
    const sp = new URLSearchParams();
    if (params.source && params.source !== "ALL") sp.set("source", params.source);
    if (params.status && params.status !== "ALL") sp.set("status_filter", params.status);
    if (params.doctorId) sp.set("doctor_id", String(params.doctorId));
    if (params.targetDate) sp.set("target_date", params.targetDate);
    if (params.q) sp.set("q", params.q);
    return apiRequest<any>(`/receptionist/appointments?${sp.toString()}`);
  },
  performReceptionistAppointmentAction: (appointmentId: number, payload: { action: string; reason?: string }) =>
    apiRequest<any>(`/receptionist/appointments/${appointmentId}/action`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rescheduleReceptionistAppointment: (appointmentId: number, payload: { new_slot_id: number; reason?: string }) =>
    apiRequest<any>(`/receptionist/appointments/${appointmentId}/reschedule`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  bookReceptionistOfflineAppointment: (payload: {
    patient_id: number;
    doctor_id: number;
    slot_id: number;
    appointment_type?: string;
    symptoms?: string;
    auto_check_in?: boolean;
  }) =>
    apiRequest<any>("/receptionist/appointments/offline", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  bookReceptionistWalkInAppointment: (payload: {
    patient_id: number;
    doctor_id: number;
    slot_id?: number;
    appointment_type?: string;
    symptoms?: string;
  }) =>
    apiRequest<any>("/receptionist/appointments/walk-in", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReceptionistUrgentRequests: () => apiRequest<any>("/receptionist/urgent-requests"),
  createReceptionistUrgentRequest: (payload: {
    patient_id: number;
    doctor_id: number;
    department?: string;
    reason: string;
    requested_slot_id?: number;
  }) =>
    apiRequest<any>("/receptionist/urgent-requests", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReceptionistDoctorAvailability: (targetDate?: string, department?: string) => {
    const sp = new URLSearchParams();
    if (targetDate) sp.set("target_date", targetDate);
    if (department && department !== "ALL") sp.set("department", department);
    return apiRequest<any>(`/receptionist/doctors/availability?${sp.toString()}`);
  },
  getReceptionistQueue: (doctorId?: number) =>
    apiRequest<any>(`/receptionist/queue${doctorId ? `?doctor_id=${doctorId}` : ""}`),
  updateReceptionistQueueStatus: (appointmentId: number, payload: { action: string; note?: string }) =>
    apiRequest<any>(`/receptionist/queue/${appointmentId}/status`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReceptionistEmergencies: () => apiRequest<any>("/receptionist/emergencies"),
  notifyReceptionistEmergencyStaff: (emergencyId: number, note?: string) =>
    apiRequest<any>(`/receptionist/emergencies/${emergencyId}/notify-staff`, {
      method: "POST",
      body: JSON.stringify({ note: note || "Front desk alerted emergency medical team of arrival." }),
    }),
  updateReceptionistEmergencyCoordination: (emergencyId: number, payload: { reception_notes: string }) =>
    apiRequest<any>(`/receptionist/emergencies/${emergencyId}/coordinate`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getReceptionistNotifications: () => apiRequest<any>("/receptionist/notifications"),
  sendReceptionistPatientNotification: (payload: {
    patient_id?: number;
    appointment_id?: number;
    title: string;
    message: string;
    category?: string;
  }) =>
    apiRequest<any>("/receptionist/notifications/send", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getReceptionistBillingFees: (params?: string | { q?: string; paymentMode?: string; verificationStatus?: string }) => {
    const sp = new URLSearchParams();
    if (typeof params === "string") {
      if (params) sp.set("q", params);
    } else if (params) {
      if (params.q) sp.set("q", params.q);
      if (params.paymentMode && params.paymentMode !== "ALL") sp.set("payment_mode", params.paymentMode);
      if (params.verificationStatus && params.verificationStatus !== "ALL") {
        sp.set("verification_status", params.verificationStatus);
      }
    }
    const qs = sp.toString();
    return apiRequest<any>(`/receptionist/billing${qs ? `?${qs}` : ""}`);
  },
  getReceptionistReports: (params: { startDate?: string; endDate?: string; department?: string; doctorId?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.startDate) sp.set("start_date", params.startDate);
    if (params.endDate) sp.set("end_date", params.endDate);
    if (params.department && params.department !== "ALL") sp.set("department", params.department);
    if (params.doctorId) sp.set("doctor_id", String(params.doctorId));
    return apiRequest<any>(`/receptionist/reports?${sp.toString()}`);
  },
  getReceptionistProfile: () => apiRequest<any>("/receptionist/profile"),
  updateReceptionistProfile: (payload: { full_name?: string; shift?: string; counter_number?: string; notification_prefs?: Record<string, any> }) =>
    apiRequest<any>("/receptionist/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  changeReceptionistPassword: (payload: { current_password: string; new_password: string }) =>
    apiRequest<any>("/receptionist/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyReceptionistOfflinePayment: (transactionId: number, paymentMethod = "CASH_AT_HOSPITAL") =>
    apiRequest<any>(`/receptionist/billing/${transactionId}/collect`, {
      method: "POST",
      body: JSON.stringify({ payment_method: paymentMethod }),
    }),
  verifyReceptionistOnlinePayment: (transactionId: number, note?: string) =>
    apiRequest<any>(`/receptionist/billing/${transactionId}/verify-online`, {
      method: "POST",
      body: JSON.stringify({ note: note || "Online receipt verified at reception desk" }),
    }),

  // Patient Auth Security
  changePassword: (payload: { current_password: string; new_password: string }) =>
    apiRequest<any>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resetPasswordWithOtp: (payload: { mobile_number: string; otp: string; new_password: string }) =>
    apiRequest<any>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Global Doctor Directory
  getDoctorsDirectory: (params: {
    q?: string;
    hospital_id?: number;
    specialization?: string;
    available_only?: boolean;
    target_date?: string;
  } = {}) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.hospital_id) sp.set("hospital_id", String(params.hospital_id));
    if (params.specialization && params.specialization !== "ALL") sp.set("specialization", params.specialization);
    if (params.available_only) sp.set("available_only", "true");
    if (params.target_date) sp.set("target_date", params.target_date);
    return apiRequest<any>(`/doctors/directory?${sp.toString()}`);
  },

  // Patient Notifications & Chronological Medical Records
  getPatientNotifications: (category?: string, unreadOnly = false) => {
    const sp = new URLSearchParams();
    if (category && category !== "ALL") sp.set("category", category);
    if (unreadOnly) sp.set("unread_only", "true");
    return apiRequest<any>(`/patients/notifications?${sp.toString()}`);
  },
  markPatientNotificationRead: (notificationId: number) =>
    apiRequest<any>(`/patients/notifications/${notificationId}/read`, { method: "PUT" }),
  markAllPatientNotificationsRead: () =>
    apiRequest<any>("/patients/notifications/read-all", { method: "PUT" }),
  getPatientMedicalRecords: (recordType?: string) =>
    apiRequest<any>(`/patients/medical-records${recordType && recordType !== "ALL" ? `?record_type=${encodeURIComponent(recordType)}` : ""}`),
  addPatientMedicalRecord: (payload: { record_type: string; title: string; summary?: string; data?: Record<string, any>; is_critical?: boolean }) =>
    apiRequest<any>("/patients/medical-records", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sharePatientMedicalRecord: (recordId: number, doctorId: number) =>
    apiRequest<any>(`/patients/medical-records/${recordId}/share`, {
      method: "POST",
      body: JSON.stringify({ doctor_id: doctorId }),
    }),
  getPatientComplaints: () =>
    apiRequest<{
      total: number;
      open_count: number;
      resolved_count: number;
      items: Array<{
        id: number;
        ticket_code: string;
        category: string;
        subject: string;
        description: string;
        priority: string;
        status: string;
        hospital_id: number | null;
        hospital_name: string;
        appointment_id: number | null;
        assigned_staff: string | null;
        resolution_note: string | null;
        created_at: string | null;
        updated_at: string | null;
      }>;
    }>("/patients/complaints"),
  submitPatientComplaint: (payload: {
    category: string;
    subject: string;
    description: string;
    priority: string;
    hospital_id?: number;
    appointment_id?: number;
  }) =>
    apiRequest<{
      success: boolean;
      id: number;
      ticket_code: string;
      status: string;
      message: string;
    }>("/patients/complaints", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Live Queue Check-in & Reschedule
  checkInAppointmentOnline: (appointmentId: number) =>
    apiRequest<any>(`/appointments/${appointmentId}/check-in`, { method: "POST" }),
  reschedulePatientAppointment: (appointmentId: number, newSlotId: number, reason?: string) =>
    apiRequest<any>(`/appointments/${appointmentId}/reschedule`, {
      method: "PUT",
      body: JSON.stringify({ new_slot_id: newSlotId, reason: reason || "Rescheduled by patient" }),
    }),

  // Online Appointment Payment System
  getPaymentConfig: () => apiRequest<any>("/payments/config"),
  getPaymentQuote: (params: { hospital_id: number; doctor_id: number; slot_id?: number; appointment_type?: string }) => {
    const sp = new URLSearchParams({
      hospital_id: String(params.hospital_id),
      doctor_id: String(params.doctor_id),
    });
    if (params.slot_id) sp.set("slot_id", String(params.slot_id));
    if (params.appointment_type) sp.set("appointment_type", params.appointment_type);
    return apiRequest<any>(`/payments/quote?${sp.toString()}`);
  },
  createPaymentOrder: (payload: {
    hospital_id: number;
    doctor_id: number;
    slot_id: number;
    appointment_type?: string;
    symptoms?: string;
    requirement?: string;
    payment_mode: "ONLINE" | "PAY_AT_HOSPITAL";
    payment_method?: string;
    use_sandbox?: boolean;
  }) =>
    apiRequest<any>("/payments/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  completeSandboxPayment: (payload: {
    order_code: string;
    payment_method: string;
    payment_reference?: string;
  }) =>
    apiRequest<any>("/payments/sandbox/complete", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyOnlinePayment: (payload: { gateway_order_id: string; gateway_payment_id: string; gateway_signature: string }) =>
    apiRequest<any>("/payments/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPaymentHistory: () => apiRequest<any>("/payments/history"),
  getPaymentReceipt: (transactionId: number) => apiRequest<any>(`/payments/receipt/${transactionId}`),
  requestPaymentRefund: (payload: { transaction_id: number; reason: string; cancel_appointment_too?: boolean }) =>
    apiRequest<any>("/payments/refund", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // AI Medical Report Analyzer
  getMedicalReports: (category?: string) =>
    apiRequest<any>(`/reports${category && category !== "ALL" ? `?category=${encodeURIComponent(category)}` : ""}`),
  uploadMedicalReport: (payload: {
    title: string;
    category: string;
    report_date?: string;
    file_name: string;
    file_mime?: string;
    file_data_b64: string;
    pasted_text?: string;
    attached_appointment_id?: number;
  }) =>
    apiRequest<any>("/reports/upload", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMedicalReportDetail: (reportId: number) => apiRequest<any>(`/reports/${reportId}`),
  compareMedicalReports: (reportIds: number[]) =>
    apiRequest<any>("/reports/compare", {
      method: "POST",
      body: JSON.stringify({ report_ids: reportIds }),
    }),
  shareMedicalReportWithDoctor: (reportId: number, doctorId: number, appointmentId?: number) =>
    apiRequest<any>(`/reports/${reportId}/share`, {
      method: "POST",
      body: JSON.stringify({ doctor_id: doctorId, appointment_id: appointmentId }),
    }),
  deleteMedicalReport: (reportId: number) => apiRequest<any>(`/reports/${reportId}`, { method: "DELETE" }),

  // AI Personal Health Assistant
  getAssistantConversations: () => apiRequest<any>("/patient-assistant/conversations"),
  createAssistantConversation: (title?: string, language = "en", usePatientContext = false) =>
    apiRequest<any>(
      `/patient-assistant/conversations?title=${encodeURIComponent(title || "Health Chat")}&language=${encodeURIComponent(language)}&use_patient_context=${usePatientContext}`,
      { method: "POST" }
    ),
  getAssistantConversationDetail: (conversationId: number) =>
    apiRequest<any>(`/patient-assistant/conversations/${conversationId}`),
  deleteAssistantConversation: (conversationId: number) =>
    apiRequest<any>(`/patient-assistant/conversations/${conversationId}`, { method: "DELETE" }),
  sendPersonalAssistantMessage: (payload: {
    conversation_id?: number;
    message: string;
    language?: string;
    use_patient_context?: boolean;
  }) =>
    apiRequest<any>("/patient-assistant/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  prepareConsultationSummary: (payload: { reported_concerns?: string; conversation_id?: number; share_with_doctor_id?: number }) =>
    apiRequest<any>("/patient-assistant/prepare-consultation", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
