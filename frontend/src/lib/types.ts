export type RoleName =
  | "Super Administrator"
  | "College Administrator"
  | "Examination Controller"
  | "Department HOD"
  | "Faculty"
  | "Student"
  | "Guardian"
  | "Auditor";

export type ThemePreference = "light" | "dark" | "system";

export interface PageMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  unread_count?: number;
}

export interface ApiEnvelope<T> {
  data: T;
  meta?: PageMeta;
}

export interface ApiErrorDetail {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
  [key: string]: unknown;
}

export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[] | Record<string, unknown>;
  };
  request_id?: string;
}

export interface CurrentUser {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  institution_id?: string | null;
  status: "ACTIVE" | "INACTIVE" | "SUSPENDED" | string;
  email_verified: boolean;
  preferred_theme: ThemePreference;
  avatar_file_id?: string | null;
  roles: string[];
  role_slugs: string[];
  permissions: string[];
  hod_department_ids: string[];
  faculty_id?: string | null;
  student_id?: string | null;
  guardian_student_ids: string[];
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: CurrentUser;
}

export interface RegisterResponse {
  user: CurrentUser;
  email_verification_required: boolean;
  message: string;
}

export interface UserRoleAssignment {
  user_role_id: string;
  role_id: string;
  role_name: string;
  role_slug: string;
  institution_id?: string | null;
  department_id?: string | null;
  is_active: boolean;
}

export interface AdminUser {
  id: string;
  institution_id?: string | null;
  email: string;
  full_name: string;
  phone?: string | null;
  status: "ACTIVE" | "INACTIVE" | "SUSPENDED";
  email_verified: boolean;
  preferred_theme: ThemePreference;
  created_at?: string | null;
  updated_at?: string | null;
  roles: UserRoleAssignment[];
}

export interface RoleItem {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  is_system: boolean;
}

export interface PermissionItem {
  id: string;
  code: string;
  module: string;
  description?: string | null;
}

export interface ErpModuleItem {
  code: string;
  name: string;
  category: "CORE" | "ERP_EXTENSION" | string;
  status: "ACTIVE" | "PLANNED_EXTENSION" | string;
  description: string;
  version: string;
  base_path?: string | null;
}

export interface AuditLogItem {
  id: string;
  actor_profile_id?: string | null;
  actor_email?: string | null;
  actor_role?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  department_id?: string | null;
  status: "SUCCESS" | "DENIED" | "ERROR" | string;
  metadata: Record<string, unknown>;
  ip_address?: string | null;
  user_agent?: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  recipient_profile_id: string;
  title: string;
  message: string;
  category: "RESULT" | "MARKS" | "REVALUATION" | "SYSTEM" | "EXAM" | string;
  link_url?: string | null;
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
}

// Academic Structure
export interface Institution {
  id: string;
  code: string;
  name: string;
  short_name?: string | null;
  address?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  website?: string | null;
  grading_policy_notes?: string | null;
  is_active: boolean;
  created_at?: string;
}

export interface Department {
  id: string;
  institution_id: string;
  code: string;
  name: string;
  hod_profile_id?: string | null;
  hod_name?: string | null;
  is_active: boolean;
  created_at?: string;
}

export interface Program {
  id: string;
  institution_id: string;
  department_id: string;
  department_name?: string | null;
  code: string;
  name: string;
  degree_type: "UG" | "PG" | "DIPLOMA" | "PHD";
  duration_semesters: number;
  total_credits: number | string;
  is_active: boolean;
}

export interface AcademicYear {
  id: string;
  institution_id: string;
  name: string;
  code: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
  is_active: boolean;
}

export interface Semester {
  id: string;
  institution_id: string;
  academic_year_id: string;
  academic_year_name?: string | null;
  program_id?: string | null;
  program_name?: string | null;
  semester_number: number;
  name: string;
  start_date?: string | null;
  end_date?: string | null;
  status: "PLANNED" | "ACTIVE" | "CLOSED";
}

export interface Batch {
  id: string;
  institution_id: string;
  program_id: string;
  program_name?: string | null;
  name: string;
  admission_year: number;
  is_active: boolean;
}

export interface Section {
  id: string;
  batch_id: string;
  batch_name?: string | null;
  name: string;
  capacity?: number | null;
  is_active: boolean;
}

export interface Course {
  id: string;
  institution_id: string;
  department_id: string;
  department_name?: string | null;
  code: string;
  title: string;
  credits: number | string;
  course_type: "CORE" | "ELECTIVE" | "LAB" | "PROJECT";
  max_marks: number | string;
  passing_percentage: number | string;
  is_active: boolean;
}

export interface CourseOffering {
  id: string;
  institution_id: string;
  course_id: string;
  course_code?: string | null;
  course_title?: string | null;
  department_id: string;
  department_name?: string | null;
  program_id: string;
  program_name?: string | null;
  academic_year_id: string;
  academic_year_name?: string | null;
  semester_id: string;
  semester_name?: string | null;
  batch_id: string;
  batch_name?: string | null;
  section_id?: string | null;
  section_name?: string | null;
  faculty_id?: string | null;
  faculty_name?: string | null;
  grade_scheme_id?: string | null;
  is_active: boolean;
}

// Students & Faculty
export interface Student {
  id: string;
  institution_id: string;
  profile_id?: string | null;
  student_uid: string;
  registration_number: string;
  roll_number: string;
  full_name: string;
  email: string;
  phone?: string | null;
  date_of_birth?: string | null;
  gender?: string | null;
  photo_file_id?: string | null;
  department_id: string;
  department_name?: string | null;
  department_code?: string | null;
  program_id: string;
  program_name?: string | null;
  academic_year_id: string;
  academic_year_name?: string | null;
  current_semester_id: string;
  semester_name?: string | null;
  batch_id: string;
  batch_name?: string | null;
  section_id?: string | null;
  section_name?: string | null;
  enrollment_status: "ACTIVE" | "PROBATION" | "GRADUATED" | "SUSPENDED" | "ARCHIVED";
  admission_date?: string | null;
  is_archived: boolean;
  created_at?: string;
}

export interface StudentGuardian {
  id: string;
  student_id: string;
  guardian_profile_id: string;
  guardian_name?: string | null;
  guardian_email?: string | null;
  guardian_phone?: string | null;
  relationship: "FATHER" | "MOTHER" | "GUARDIAN";
  is_verified: boolean;
  created_at?: string;
}

export interface StudentAcademicHistoryItem {
  id: string;
  student_id: string;
  academic_year_id: string;
  academic_year_name?: string | null;
  semester_id: string;
  semester_name?: string | null;
  program_id: string;
  program_name?: string | null;
  batch_id: string;
  batch_name?: string | null;
  section_id?: string | null;
  section_name?: string | null;
  progression_status: "ENROLLED" | "PROMOTED" | "DETAINED" | "GRADUATED" | "WITHDRAWN";
  remarks?: string | null;
  created_at?: string;
}

export interface FacultyMember {
  id: string;
  institution_id: string;
  profile_id?: string | null;
  faculty_code: string;
  full_name: string;
  email: string;
  phone?: string | null;
  department_id: string;
  department_name?: string | null;
  department_code?: string | null;
  designation: string;
  qualification?: string | null;
  account_status: "ACTIVE" | "INACTIVE" | "ARCHIVED";
  is_archived: boolean;
  created_at?: string;
}

// Dashboard & Global Search
export interface DashboardKpi {
  label: string;
  value: string | number;
  subtitle?: string | null;
  trend?: string | null;
}

export interface DashboardChartSeries {
  key: string;
  title: string;
  chart_type: "bar" | "line" | "pie" | "area" | string;
  data: Array<Record<string, string | number>>;
}

export interface DashboardSummary {
  role?: string;
  role_view?: string;
  kpis: DashboardKpi[];
  charts: DashboardChartSeries[] | Record<string, Array<Record<string, string | number>>>;
  pending_actions?: Array<{
    title: string;
    description?: string;
    href: string;
    count?: number;
  }>;
  recent_items?: Array<Record<string, unknown>>;
  unread_notifications?: number;
  [key: string]: unknown;
}

export interface GlobalSearchResultItem {
  type: "student" | "course" | "exam" | "result" | "faculty" | string;
  id: string;
  title: string;
  subtitle?: string | null;
  href: string;
}

export interface GlobalSearchResponse {
  query: string;
  total?: number;
  items?: GlobalSearchResultItem[];
  results?: GlobalSearchResultItem[];
  groups?: Record<string, GlobalSearchResultItem[]>;
}
