export type UserRole = "patient" | "doctor" | "admin" | "receptionist";

export interface User {
  id: number;
  username: string;
  role: UserRole;
  mobile_number?: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
  username: string;
  user_id: number;
  full_name?: string;
  mobile_number?: string;
  is_location_set: boolean;
  hospital_id?: number;
  hospital_name?: string;
  receptionist_id?: string;
}

export interface PatientProfile {
  id: number;
  user_id: number;
  username: string;
  mobile_number?: string;
  full_name?: string;
  age?: number;
  area?: string;
  blood_group?: string;
  date_of_birth?: string;
  gender?: string;
  location?: string;
  latitude?: number;
  longitude?: number;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
  photo_url?: string;
  preferred_language?: string;
  allergies?: string;
  chronic_conditions?: string;
  past_surgeries?: string;
  notification_prefs?: Record<string, any>;
  privacy_prefs?: Record<string, any>;
  consent_ai_history?: boolean;
  consent_share_reports?: boolean;
}

export interface DoctorProfile {
  id: number;
  user_id: number;
  username: string;
  doctor_id: string;
  full_name: string;
  specialization: string;
  hospital_id?: number;
  hospital_name?: string;
}

export interface Department {
  id: number;
  hospital_id: number;
  name: string;
  description?: string;
}

export interface Hospital {
  id: number | string;
  hospital_code?: string;
  source?: "mednexora" | "openstreetmap" | "google_places";
  place_id?: string;
  name: string;
  hospital_type?: string;
  ownership_category?: string | null;
  specializations_text?: string | null;
  address: string;
  area?: string;
  city?: string;
  state?: string;
  country?: string;
  postal_code?: string;
  latitude: number;
  longitude: number;
  phone?: string | null;
  emergency_phone?: string;
  emergency_available?: boolean | null;
  verified_by_mednexora?: boolean;
  verification_status?: string;
  verification_note?: string | null;
  working_hours?: string;
  rating?: number | null;
  review_count?: number | null;
  image_url?: string;
  image_file_name?: string | null;
  image_status?: string | null;
  photo_search_url?: string | null;
  google_maps_photos_url?: string | null;
  dataset_hospital_id?: string | null;
  photo_attributions?: string[];
  map_uri?: string | null;
  google_maps_url?: string | null;
  website?: string | null;
  website_uri?: string | null;
  business_status?: string | null;
  open_now?: boolean | null;
  opening_hours?: string[];
  primary_type?: string | null;
  types?: string[];
  description?: string | null;
  pharmacy_available?: boolean;
  laboratory_available?: boolean;
  ambulance_available?: boolean;
  icu_available?: boolean;
  blood_bank_available?: boolean;
  diagnostic_facilities?: boolean;
  total_beds?: number | null;
  departments: Department[];
  distance_km?: number | null;
  travel_time_minutes?: number | null;
  location_precision?: "live" | "verified" | "directory_approximate" | string | null;
  matched_health_issue?: string | null;
  matched_treatment?: string | null;
  matched_department?: string | null;
  doctor_count?: number;
  available_doctor_count?: number;
  available_slot_count?: number;
  mednexora_status?: "MEDNEXORA_VERIFIED" | "EXTERNAL_ONLY" | "SUSPENDED" | "PRELIMINARY" | "PENDING";
  appointment_enabled?: boolean;
  facilities?: Array<string | { id: number; name: string; description?: string }>;
}

export interface HospitalDiscoveryResponse {
  provider: "google_places" | "openstreetmap" | "mednexora_fallback" | "hybrid" | "none";
  hospitals: Hospital[];
  notice?: string | null;
  live_discovery_available?: boolean;
  live_error?: string | null;
}

export interface DoctorSummary {
  id: number;
  doctor_id?: string;
  full_name: string;
  specialization: string;
  qualification?: string | null;
  experience_years?: number | null;
  registration_number?: string | null;
  department?: string | null;
  email?: string | null;
  mobile_number?: string | null;
  languages?: string | null;
  bio?: string | null;
  consultation_fee?: number;
  hospital_tier?: string;
  hospital_id?: number;
  status: "ACTIVE" | "INACTIVE" | "ON_LEAVE" | "FULLY_BOOKED" | "EMERGENCY_DUTY" | "SCHEDULE_PENDING" | string;
  status_reason?: string;
  total_slots: number;
  booked_slots: number;
  remaining_slots: number;
  rating?: number;
  review_count?: number;
  positive_percentage?: number;
}

export interface AppointmentSlot {
  id: number;
  slot_date?: string;
  start_time?: string;
  end_time?: string;
  duration_minutes?: number;
  starts_at: string;
  capacity: number;
  booked_count: number;
  remaining_capacity: number;
  status: "AVAILABLE" | "BOOKED" | "HELD" | "CANCELLED" | "UNAVAILABLE";
}

export interface DoctorAvailability { date: string; status: string; slots: AppointmentSlot[] }

export interface Appointment {
  id: number;
  appointment_code: string;
  status: "CONFIRMED" | "WAITING" | "IN_CONSULTATION" | "COMPLETED" | "CANCELLED" | "NO_SHOW" | "EMERGENCY_DELAYED" | string;
  department: string;
  hospital_id?: number;
  doctor_id?: number;
  appointment_type?: string;
  requirement?: string;
  symptoms?: string;
  scheduled_at: string;
  hospital_name?: string;
  doctor_name?: string;
  token?: string;
  queue_position?: number;
  patients_ahead?: number;
  estimated_wait_minutes: number;
  waiting_time?: number;
  avg_time?: number;
  total_time?: number;
  predicted_consultation_start?: string;
  confidence_interval_low?: number;
  confidence_interval_high?: number;
  model_type?: string;
  model_version?: string;
  top_factors?: string[];
  wait_disclaimer?: string;
  prescription?: string;
  diagnosis?: string;
  feedback_submitted?: boolean;
  feedback?: ConsultationFeedback | null;
  doctor_rating?: number;
  doctor_review_count?: number;
  patient_checked_in_online?: boolean;
  physical_arrival_verified?: boolean;
  queue_status?: string;
  priority_level?: string;
  patient_name?: string;
  patient_username?: string | null;
  hospital_address?: string | null;
  hospital_city?: string | null;
  hospital_phone?: string | null;
  hospital_type?: string | null;
  slot_start_time?: string | null;
  slot_end_time?: string | null;
  slot_duration_minutes?: number | null;
  payment_mode?: string;
  payment_status?: string;
  payment_method?: string | null;
  consultation_fee?: number | null;
}

export interface FeedbackAspectTag {
  aspect: string;
  tone: "positive" | "mixed" | "critical" | string;
}

export interface ConsultationFeedback {
  id: number;
  hospital_id: number;
  hospital_name: string;
  doctor_id?: number;
  doctor_name: string;
  doctor_specialization?: string;
  appointment_id?: number;
  appointment_code?: string;
  department?: string;
  rating: number;
  wait_time_rating: number;
  category: string;
  comment: string;
  sentiment: "POSITIVE" | "NEUTRAL" | "NEEDS_ATTENTION" | string;
  sentiment_score: number;
  sentiment_summary: string;
  aspect_tags: FeedbackAspectTag[];
  created_at: string;
}

export interface MLModelMetric {
  model_name: string;
  model_type: string;
  version: string;
  mae: number;
  rmse: number;
  r2: number;
  training_samples: number;
  is_active: boolean;
  trained_at?: string;
  is_synthetic?: boolean;
}

export interface DoctorAppointment extends Appointment {
  patient_name: string;
  patient_id: number;
  case_id?: string;
  scheduled_time?: string;
  has_prescription?: boolean;
}

export interface DoctorDashboardData {
  doctor_name: string;
  doctor_id: string;
  specialization: string;
  hospital_name: string;
  status: string;
  today_appointments: number;
  waiting_patients: number;
  in_consultation: number;
  completed_consultations: number;
  remaining_appointments: number;
  queue: DoctorAppointment[];
  rating?: number;
  review_count?: number;
  positive_percentage?: number;
  recent_reviews?: ConsultationFeedback[];
}

export interface AdminDoctor {
  id: number;
  doctor_id: string;
  username: string;
  full_name: string;
  specialization: string;
  hospital_id?: number;
  hospital_name?: string;
  is_active: boolean;
  rating?: number;
  review_count?: number;
  positive_percentage?: number;
}

export interface AdminAppointment extends DoctorAppointment {
  doctor_id: number;
}

export interface AuditLog {
  id: number;
  action: string;
  entity_type: string;
  entity_id?: string;
  detail?: string;
  created_at: string;
}

export interface AdminPermissionDef {
  key: string;
  label: string;
  description: string;
  category: string;
}

export interface AdminPermissionProfile {
  admin_id: number;
  user_id: number;
  username: string;
  access_level: string;
  permissions: string[];
  allowed_cities: string[];
  available_permissions: AdminPermissionDef[];
  role_presets: Record<string, { label: string; permissions: string[] }>;
}

export interface AdminAccountRecord {
  admin_id: number;
  user_id: number;
  username: string;
  mobile_number?: string | null;
  is_active: boolean;
  access_level: string;
  permissions: string[];
  allowed_cities: string[];
  created_at?: string;
}

export interface AdminHospitalRecord {
  id: number;
  hospital_code: string;
  name: string;
  hospital_type: string;
  ownership_category?: string | null;
  specializations_text?: string | null;
  description?: string | null;
  address: string;
  area?: string | null;
  city: string;
  district?: string | null;
  state: string;
  postal_code?: string | null;
  latitude: number;
  longitude: number;
  phone: string;
  emergency_phone?: string | null;
  website?: string | null;
  working_hours: string;
  total_beds: number;
  emergency_available: boolean;
  is_24x7: boolean;
  is_open: boolean;
  approved_for_listing: boolean;
  active: boolean;
  verified_by_mednexora: boolean;
  verification_status: string;
  verification_note?: string | null;
  department_count: number;
  doctor_count: number;
  mednexora_rating?: number | null;
  external_rating?: number | null;
  image_url?: string | null;
  image_file_name?: string | null;
  image_status?: string | null;
  photo_search_url?: string | null;
  google_maps_photos_url?: string | null;
}

export interface SearchHospitalsResponse {
  query: string;
  issue_no?: number;
  detected_specialty?: string;
  category?: string;
  urgency?: string;
  confidence?: number;
  latency_ms?: number;
  matched_condition?: string;
  possible_causes?: string;
  general_management?: string;
  initial_care?: string;
  usual_treatment?: string;
  when_to_seek_care?: string;
  safety_note?: string;
  explanation?: string;
  suggested_treatments?: string[];
  related_issues?: Array<{
    issue_no: number;
    health_issue: string;
    category: string;
    department: string;
    urgency: string;
  }>;
  is_emergency?: boolean;
  needs_follow_up?: boolean;
  follow_up_question?: string | null;
  crisis_alert?: boolean;
  crisis_helpline?: string | null;
  navigation_disclaimer?: string;
  total_results: number;
  hospitals: Hospital[];
}

export interface LocationData {
  latitude: number;
  longitude: number;
  address?: string;
  city?: string;
}

export interface EmergencyCase {
  id: number;
  case_id: string;
  hospital_id: number;
  hospital_name: string;
  patient_name: string;
  patient_phone?: string;
  patient_symptoms: string;
  location_address?: string;
  arrival_status: string;
  priority: string;
  created_at: string;
  acknowledged_at?: string | null;
  assigned_doctor_name?: string | null;
}

export interface HelpChatResponse {
  response: string;
  intent: string;
  suggest_human_handoff: boolean;
  quick_actions: { label: string; action: string }[];
}

export interface MedicationTiming {
  morning?: boolean;
  afternoon?: boolean;
  evening?: boolean;
  night?: boolean;
}

export interface ConvertedMedication {
  name: string;
  brand?: string;
  type: string;
  route?: string;
  dosage: string;
  frequency: string;
  duration: string;
  meal_relation: "BEFORE_FOOD" | "AFTER_FOOD" | "WITH_FOOD" | string;
  timing?: MedicationTiming;
  purpose?: string;
  patient_schedule_label?: string;
  instructions?: string;
}

export interface ScheduleItem {
  name: string;
  generic?: string;
  type: string;
  dosage: string;
  purpose?: string;
  instructions?: string;
  meal_relation: string;
}

export interface DailyScheduleSlot {
  slot_name: "Morning" | "Afternoon" | "Evening" | "Night";
  time_label: string;
  window: string;
  color: string;
  total_medicines: number;
  before_food: ScheduleItem[];
  after_food: ScheduleItem[];
}

export interface ConvertedPrescriptionResult {
  doctor_name: string;
  specialization: string;
  hospital_name: string;
  date: string;
  patient_name: string;
  diagnosis: string;
  patient_plain_summary?: string;
  clinical_advice: string;
  follow_up: string;
  cautions?: string;
  when_to_seek_help?: string;
  safety_note?: string;
  raw_ocr_text?: string;
  ocr_engine?: string;
  vitals?: Record<string, string>;
  medications: ConvertedMedication[];
  daily_schedule: DailyScheduleSlot[];
  audio_guidance_script?: string;
  confidence_score?: number;
  trocr_lines_detected?: number;
  trocr_latency_ms?: number;
  overall_report_summary?: {
    report_type?: string;
    doctor_and_clinic?: string;
    diagnosis?: string;
    total_medications?: number;
    active_time_slots?: string[];
    vitals_recorded?: Record<string, string>;
    ocr_model?: string;
  };
  prescription_code?: string;
  verified_signature?: boolean;
  category?: string;
  source?: string;
}

export interface DoctorPrescriptionAssist {
  issue_no: number;
  health_issue: string;
  category: string;
  urgency: string;
  predicted_medicine_category: string;
  medicine_category: string;
  common_examples: string;
  prescription_status: string;
  important_cautions: string;
  dose_guidance: string;
  record_fields_template: string;
  usual_treatment: string;
  initial_care: string;
  when_to_seek_help: string;
  safety_note: string;
  starter_medications: Array<{
    name: string;
    generic?: string;
    type: string;
    route: string;
    dosage: string;
    frequency: string;
    timing: MedicationTiming;
    meal_relation: string;
    duration: string;
    purpose: string;
    caution?: string;
    instructions: string;
  }>;
  related_matches: Array<{
    issue_no: number;
    health_issue: string;
    medicine_category: string;
    prescription_status: string;
  }>;
}

export interface EmergencyCategoryMeta {
  id: string;
  name: string;
  description: string;
  departments: string[];
  guidance: string;
}

export interface EmergencyStatusHistoryEntry {
  id: number;
  status: string;
  previous_status?: string | null;
  changed_by_role: string;
  note?: string | null;
  created_at?: string | null;
}

export interface EmergencyRequestRecord {
  id: number;
  case_id: string;
  patient_id?: number | null;
  hospital_id: number;
  hospital_name: string;
  hospital_address?: string | null;
  hospital_emergency_phone?: string | null;
  hospital_verified?: boolean;
  patient_name: string;
  patient_phone: string;
  emergency_category: string;
  relevant_departments: string[];
  patient_symptoms: string;
  latitude?: number | null;
  longitude?: number | null;
  location_address?: string | null;
  arrival_status: string;
  status: string;
  priority: string;
  assigned_doctor_id?: number | null;
  assigned_doctor_name?: string | null;
  acknowledged: boolean;
  acknowledged_at?: string | null;
  escalation_level: number;
  reception_notes?: string | null;
  transfer_notes?: string | null;
  decline_reason?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  status_history: EmergencyStatusHistoryEntry[];
  notifications_sent?: number;
}

export interface DirectoryDoctor {
  id: number;
  doctor_id: string;
  full_name: string;
  specialization: string;
  department: string;
  qualification: string;
  experience_years: number;
  hospital_id?: number;
  hospital_name: string;
  hospital_city?: string | null;
  consultation_fee: number;
  languages: string;
  bio?: string | null;
  photo_url?: string | null;
  available_hours_summary: string;
  is_available: boolean;
  availability_status: string;
  open_slots_today: number;
  upcoming_slots_7d: number;
  next_slots: Array<{ id: number; slot_date: string; start_time: string; end_time: string }>;
  rating: number;
  review_count: number;
}

export interface ReportParameter {
  test_name: string;
  measured_value: number | string;
  unit: string;
  reference_low?: number | null;
  reference_high?: number | null;
  reference_text?: string | null;
  classification:
    | "Within the supplied reference range"
    | "Below the supplied reference range"
    | "Above the supplied reference range"
    | "Unable to determine"
    | string;
  deviation_percent?: number | null;
  is_highlighted?: boolean;
  explanation: string;
  limitation: string;
}

export interface ReportHighlightPoint {
  test_name: string;
  measured_value: string;
  reference_text: string;
  direction: "ABOVE" | "BELOW" | "NORMAL" | "INFO" | string;
  deviation_percent?: number | null;
  severity: "HIGH_PRIORITY" | "ATTENTION" | "REASSURING" | "INFO" | string;
  summary: string;
  clinical_meaning?: string;
}

export interface ReportImportantDetails {
  report_code: string;
  saved_to_records: boolean;
  patient_name: string;
  report_date: string;
  lab_name: string;
  category: string;
  total_parameters: number;
  within_range_count: number;
  abnormal_count: number;
  undetermined_count: number;
  attention_level: string;
}

export interface MedicalReportItem {
  id: number;
  report_code: string;
  title: string;
  category: string;
  report_date?: string | null;
  file_name: string;
  file_mime: string;
  file_size: number;
  status: string;
  raw_ocr_text?: string | null;
  file_data_b64?: string;
  shared_doctor_ids: number[];
  attached_appointment_id?: number | null;
  created_at: string;
  analysis?: {
    id: number;
    extracted_patient_name?: string | null;
    extracted_report_date?: string | null;
    lab_name?: string | null;
    parameters: ReportParameter[];
    abnormal_count: number;
    summary_text: string;
    observations: string[];
    questions_for_doctor: string[];
    important_details?: ReportImportantDetails;
    highlighted_points?: ReportHighlightPoint[];
    follow_up_recommendation: string;
    ai_provider: string;
    doctor_verified: boolean;
    verified_note?: string | null;
    informational_disclaimer: string;
  } | null;
}

export interface PaymentTransactionItem {
  id: number;
  order_code: string;
  gateway: string;
  gateway_order_id?: string | null;
  gateway_payment_id?: string | null;
  appointment_id?: number | null;
  appointment_code?: string | null;
  hospital_id?: number | null;
  hospital_name?: string | null;
  doctor_id?: number | null;
  doctor_name?: string | null;
  payment_mode: string;
  payment_method: string;
  consultation_fee: number;
  service_charge: number;
  tax_amount: number;
  discount_amount: number;
  total_amount: number;
  currency: string;
  status: string;
  failure_reason?: string | null;
  verified_at?: string | null;
  created_at?: string | null;
  receipt_number?: string | null;
  receipt?: Record<string, any> | null;
  refund_eligibility?: {
    eligibility: string;
    eligible: boolean;
    refundable_amount: number;
    reason: string;
  };
  refunds?: Array<{
    refund_code: string;
    requested_amount: number;
    refunded_amount: number;
    eligibility_status: string;
    status: string;
    reason?: string;
    created_at?: string;
  }>;
}
