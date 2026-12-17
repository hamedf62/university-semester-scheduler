export const API_BASE =
  import.meta.env.VITE_API_BASE ?? `${import.meta.env.BASE_URL}api`.replace(/\/{2,}/g, "/");

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}
export interface Term {
  id: number; code: string; year: number; semester: number;
  semester_label?: string;
  start_date: string; end_date: string;
  start_date_jalali: string; end_date_jalali: string;
  total_weeks: number; is_active: boolean;
}
export interface TermInput {
  code: string; year?: number; semester?: number;
  start_date_jalali: string; end_date_jalali: string;
  total_weeks: number; is_active: boolean;
}
export interface Faculty { id: number; name: string; code: string }
export interface Program {
  id: number; name: string; code: string; faculty_id: number;
  degree: string; duration_semesters: number;
}
export interface Course {
  id: number; code: string; name: string; units: number; units_practical: number;
  required_room_type: string; min_population: number; max_population: number;
  department?: string; department_code?: string; degree_level?: string;
  course_type?: string; course_mode?: string; is_active?: boolean; is_schedulable?: boolean;
  faculty_id: number | null;
}
export interface Classroom {
  id: number; name: string; code: string; building: string; capacity: number;
  type: string; faculty_id: number | null; is_active: boolean;
}
export interface Teacher {
  id: number; first_name: string; last_name: string; name: string;
  code: string | null; national_code: string | null; department?: string | null;
  faculty_id: number | null;
  rank?: string | null; employment?: string | null;
  email?: string | null; mobile?: string | null;
  max_sessions_per_week: number; is_active: boolean;
}
export interface TeacherInput {
  first_name: string; last_name: string; code?: string | null;
  national_code?: string | null; department?: string | null; faculty_id?: number | null;
  rank?: string | null; employment?: string | null;
  email?: string | null; mobile?: string | null;
  max_sessions_per_week?: number; is_active?: boolean;
}
export interface GolestanStatus {
  configured: boolean; url: string; sec_configured: boolean;
  proxy: string | null; teachers_in_database: number; hint: string;
}
export interface GolestanCounts {
  creates: number; updates: number; unchanged: number; sources: number; conflicts: number;
  deactivations?: number;
}
export interface GolestanResult {
  created: number; updated: number; unchanged: number;
  deactivated?: number; skipped: number; conflicts: number;
  created_names?: string[]; updated_names?: string[];
  deactivated_names?: string[];
}
export interface GolestanCatalogCounts {
  courses_creates: number; courses_updates: number; courses_unchanged: number;
  rooms_creates: number; rooms_updates: number; rooms_unchanged: number;
  conflicts: number;
}
export interface GolestanCatalogResult {
  courses_created: number; courses_updated: number;
  rooms_created: number; rooms_updated: number; conflicts: number;
  created_courses?: string[]; created_rooms?: string[];
}
export interface GolestanSync {
  mode: "preview" | "apply"; fetched: number;
  plan: GolestanCounts | null;
  result: GolestanResult | null;
  accounts: { created: number; existing: number; conflicts: string[] } | null;
  catalog_plan: GolestanCatalogCounts | null;
  catalog_result: GolestanCatalogResult | null;
  conflicts: string[]; skipped: string[];
}
/** گزارش ۱۱۳۱ چند دقیقه طول می‌کشد؛ کار در پس‌زمینه اجرا و این وضعیت خوانده می‌شود. */
export interface GolestanJob extends GolestanSync {
  job_id?: string;
  status: "queued" | "running" | "done" | "failed";
  started_at: string; finished_at: string | null; message: string;
  stage: string; progress: number; catalog: boolean;
}
export interface GolestanSyncRequest {
  apply: boolean;
  catalog?: boolean;
  term?: string;
  faculty?: string;
  department?: string;
}
export interface TeacherOverview extends Teacher {
  course_ids: number[]; temporary_code: boolean; sections: number; terms: number;
  availability_windows?: number;
}
export interface ProjectTeacher extends Teacher {
  windows: number; sections: number; max_sessions_override: number | null;
}
export interface Readiness {
  teachers: number; teachers_with_hours: number; cohort_courses: number;
  cohort_courses_without_teacher: number; sections: number; sections_without_teacher: number;
}
export interface CohortCourseRow {
  group_id: number; course_id: number; course_name: string; units: number;
  teacher_id: number | null; teacher_name: string; population: number;
}
export interface Group {
  id: number; name: string; code: string; program_id: number; entry_year: number;
  entry_semester: number; current_semester: number; population: number;
  allowed_days: string | null;
}
export interface Section {
  id: number; project_id: number; course_id: number; teacher_id: number | null;
  code: string; population: number; meetings_override: number | null;
  required_room_type: string | null; week_parity: string; notes: string;
  group_ids: number[];
}
export interface AvailabilityWindow { day_of_week: number; start_ordinal: number; end_ordinal: number }
export interface TimeSlot {
  id: number; day_of_week: number; ordinal: number;
  start_time: string; end_time: string; weight: number;
}
export interface Project { id: number; name: string; term_id: number; faculty_id?: number | null; description: string; is_active: boolean }
export interface GroupBreakdown {
  group_id: number; group_name: string; program_name: string;
  entry_year: number | null; entry_semester: number | null;
  population: number; presence_days: number; day_gaps: number;
  gap_hours: number; active_days: number[];
}
export interface Goal { name: string; value: number | null; status: string }
export interface Metrics {
  room_fill_pct?: number|null;
  total_sessions: number; scheduled_sessions: number; unassigned_sessions: number;
  teacher_gap_hours: number; student_gap_hours: number;
  teacher_presence_days: number; student_presence_days: number; student_day_gaps?: number;
  room_waste_seats: number; sessions_by_ordinal: Record<string, number>;
}
export interface ScheduleRow {
  day: number; day_name: string; ordinal: number; start_time: string; end_time: string;
  course_code: string; course_name: string; section_code: string; teacher_name: string;
  group_names: string; room_name: string; room_capacity: number; population: number;
  meeting_index: number; weeks: number[]; week_parity: string;
  course_id?: number; section_id?: number; department?: string; notes?: string;
}
export interface ReportSummary {
  sessions: number; unassigned: number; teachers: number; rooms_used: number;
  departments: number; per_day: Record<string, number>; per_ordinal: Record<string, number>;
}
export interface Report {
  policy?: PlanningPolicy|null; status?:string|null;
  run_id: string; schedule: ScheduleRow[];
  unassigned: { section_id: number; meeting_index: number; reason: string; course_name: string }[];
  by_teacher: Record<string, ScheduleRow[]>;
  by_group: Record<string, ScheduleRow[]>;
  by_room: Record<string, ScheduleRow[]>;
  by_department?: Record<string, ScheduleRow[]>;
  summary?: ReportSummary;
}
export interface RunSummary {
  run_id: string; status: string; metrics: Partial<Metrics>;
  started_at: string | null; finished_at: string | null;
}
export interface SectionRow {
  id: number; code: string; course_code: string; course_name: string; units: number;
  degree: string; department: string; teacher_id: number | null; teacher_name: string;
  population: number; meetings: number; week_parity: string;
  required_room_type: string | null; notes: string;
}
export interface RunStatus { status: string; progress: number; stage: string; error?: string; level?: string }
export interface PrecheckItem { severity: string; code: string; message: string; section_id: number | null }
export interface Me {
  id: number; username: string; display_name: string; role: string; faculty_id: number | null;
  department?: string | null; teacher_id?: number | null; must_change_password?: boolean;
}
export interface AdminUser {
  id: number; username: string; display_name: string; role: string;
  faculty_id: number | null; teacher_id: number | null; teacher_name: string;
  program_ids: number[]; is_active: boolean;
}
export interface AdminUserInput {
  username?: string; password?: string; display_name?: string; role?: string;
  teacher_id?: number | null; program_ids?: number[]; is_active?: boolean;
}
export interface Offering {
  course_id: number; code: string; name: string; units: number; department: string;
  program_id: number; program: string; semester_no: number; is_required: boolean;
  selected: boolean;
  base_room_type?: string; required_room_type?: string|null;
}
export interface ManageableTeacher { id: number; name: string; department: string; is_self: boolean }
export interface ProgressDepartment {
  department: string; teachers: number; with_availability: number; with_courses: number;
  complete: number; percent: number; experts: string[];
}
export interface ProgressTeacher {
  id: number; name: string; code: string | null; national_code: string | null;
  department: string; faculty_id: number | null; is_active: boolean;
  has_availability: boolean; courses: number; sections: number; in_term: boolean;
  issues: string[];
}
export interface ProjectProgress {
  project_id: number; project_name: string; department: string | null; percent: number;
  ready: boolean;
  totals: {
    teachers: number; with_availability: number; with_courses: number; complete: number;
    rooms: number; rooms_inactive: number; groups: number; groups_with_population: number;
    cohort_rows: number; sections: number; sections_missing_teacher: number;
    cohort_missing_teacher: number;
  };
  departments: ProgressDepartment[];
  teachers: ProgressTeacher[];
  blockers: string[];
}
export interface TermRoom {
  id: number; name: string; code: string; capacity: number; type: string;
  faculty_id: number | null; is_active: boolean; in_term_active: boolean; note: string;
}
export interface TermCohort {
  id: number; name: string; code: string; program_id: number; program: string;
  entry_year: number; current_semester: number; default_population: number;
  population: number; is_overridden: boolean; note: string;
}

let _onUnauthorized: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  _onUnauthorized = handler;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init
  });
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login" && path !== "/auth/me") {
      _onUnauthorized?.();
    }
    let detail = `HTTP ${response.status}`;
    const raw = await response.text();
    if (raw) {
      try {
        const body = JSON.parse(raw);
        if (typeof body?.detail === "string" && body.detail.trim()) {
          detail = body.detail;
        } else if (body?.detail && typeof body.detail === "object") {
          detail =
            typeof body.detail.message === "string" && body.detail.message.trim()
              ? body.detail.message
              : JSON.stringify(body.detail);
        } else {
          detail = raw;
        }
      } catch {
        detail = raw;
      }
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export interface PlanningPolicy {
  enabled_goals: string[];
  max_sessions_per_day_per_section: number;
  max_section_population?: number;
  max_general_section_population?: number;
  minimize_room_waste: boolean;
}
export interface RoomKind { code: string; label: string; is_active: boolean }

export const api = {
  policy: (id:number) => request<{policy:PlanningPolicy; hard_constraints:{code:string;label:string;source:string}[];available_goals:string[]}>(`/projects/${id}/policy`),
  setPolicy: (id:number,policy:PlanningPolicy) => request<unknown>(`/projects/${id}/policy`,{method:'PUT',body:JSON.stringify(policy)}),
  offeringKind: (pid:number,cid:number,kind:string|null) => request<void>(`/admin/terms/${pid}/offerings/${cid}/room-kind`,{method:'PUT',body:JSON.stringify({required_room_type:kind})}),
  roomKinds: () => request<RoomKind[]>("/room-kinds"),
  patchRoomKind: (code: string, body: Partial<Omit<RoomKind, "code">>) => request<RoomKind>(`/room-kinds/${encodeURIComponent(code)}`, {method: "PATCH", body: JSON.stringify(body)}),
  list: <T>(resource: string, params: Record<string, string | number> = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString();
    return request<Page<T>>(`/${resource}${query ? `?${query}` : ""}`);
  },
  /** همهٔ رکوردها را می‌گیرد، نه فقط صفحهٔ اول.
   *
   *  سقفِ `size` در API یک هزار است؛ صفحه‌هایی که به تمام فهرست نیاز دارند
   *  (مثل جدول دروس یا انتخاب استاد) نباید بی‌صدا بریده شوند. بعد از
   *  همگام‌سازی گلستان ۱٬۹۲۴ درس و ۳٬۳۵۶ استاد داریم.
   */
  listAll: async <T>(resource: string, params: Record<string, string | number> = {}) => {
    const size = 1000;
    const first = await api.list<T>(resource, { ...params, page: 1, size });
    const items = [...first.items];
    for (let page = 2; page <= Math.ceil(first.total / size); page += 1) {
      const next = await api.list<T>(resource, { ...params, page, size });
      if (next.items.length === 0) break;
      items.push(...next.items);
    }
    return { items, total: first.total, page: 1, size: items.length };
  },
  importCoursesExcel: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const response = await fetch(`${API_BASE}/courses/import-excel`, {
      method: "POST",
      credentials: "include",
      body: form
    });
    const raw = await response.text();
    if (!response.ok) {
      let msg = `HTTP ${response.status}`;
      try {
        const parsed = JSON.parse(raw);
        if (typeof parsed?.detail === "string") msg = parsed.detail;
      } catch {
        if (raw) msg = raw;
      }
      throw new Error(msg);
    }
    return JSON.parse(raw) as {
      created: number; updated: number; skipped: number;
      faculties_created: number; programs_created: number; departments: string[];
    };
  },
  create: <T>(resource: string, body: unknown, params = "") =>
    request<T>(`/${resource}${params}`, { method: "POST", body: JSON.stringify(body) }),
  update: <T>(resource: string, id: number, body: unknown, params = "") =>
    request<T>(`/${resource}/${id}${params}`, { method: "PUT", body: JSON.stringify(body) }),
  remove: (resource: string, id: number) =>
    request<void>(`/${resource}/${id}`, { method: "DELETE" }),

  login: (username: string, password: string) =>
    request<Me>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  changePassword: (current_password: string, new_password: string) =>
    request<Me>("/auth/change-password", {
      method: "POST", body: JSON.stringify({ current_password, new_password })
    }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<Me>("/auth/me"),

  terms: () => request<Term[]>("/terms"),
  projects: () => request<Project[]>("/projects"),
  activateProject: (id: number) => request<Project>(`/projects/${id}/activate`, { method: "POST" }),
  createTerm: (body: TermInput) => request<Term>("/terms", { method: "POST", body: JSON.stringify(body) }),
  timeslots: () => request<TimeSlot[]>("/timeslots"),

  availability: (teacherId: number, projectId: number) =>
    request<AvailabilityWindow[]>(`/teachers/${teacherId}/availability?project_id=${projectId}`),
  setAvailability: (teacherId: number, projectId: number, windows: AvailabilityWindow[]) =>
    request<void>(`/teachers/${teacherId}/availability?project_id=${projectId}`, {
      method: "PUT", body: JSON.stringify(windows)
    }),
  parseAvailability: (teacherId: number, projectId: number, text: string) =>
    request<AvailabilityWindow[]>(`/teachers/${teacherId}/availability:parse?project_id=${projectId}`, {
      method: "POST", body: JSON.stringify({ text })
    }),
  teacherCourses: (teacherId: number, projectId: number) =>
    request<number[]>(`/teachers/${teacherId}/courses?project_id=${projectId}`),
  setTeacherCourses: (teacherId: number, projectId: number, courseIds: number[]) =>
    request<void>(`/teachers/${teacherId}/courses?project_id=${projectId}`, {
      method: "PUT", body: JSON.stringify(courseIds)
    }),
  progress: (projectId: number, department?: string) =>
    request<ProjectProgress>(
      `/progress/${projectId}${department ? `?department=${encodeURIComponent(department)}` : ""}`
    ),
  termRooms: (projectId: number) => request<TermRoom[]>(`/terms/${projectId}/rooms`),
  setTermRoom: (projectId: number, roomId: number, isActive: boolean, note = "") =>
    request<void>(`/terms/${projectId}/rooms/${roomId}`, {
      method: "PUT", body: JSON.stringify({ is_active: isActive, note })
    }),
  termCohorts: (projectId: number) => request<TermCohort[]>(`/terms/${projectId}/cohorts`),
  setTermCohorts: (
    projectId: number,
    rows: { group_id: number; population: number; note?: string }[]
  ) =>
    request<void>(`/terms/${projectId}/cohorts`, {
      method: "PUT", body: JSON.stringify({ rows })
    }),
  setCourseTeachers: (projectId: number, courseId: number, teacherIds: number[]) =>
    request<void>(`/terms/${projectId}/courses/${courseId}/teachers`, {
      method: "PUT", body: JSON.stringify({ teacher_ids: teacherIds })
    }),
  teacherOverview: (params: { q?: string; project_id?: number; active?: boolean } = {}) => {
    const search = new URLSearchParams();
    if (params.q) search.set("q", params.q);
    if (params.project_id) search.set("project_id", String(params.project_id));
    if (params.active !== undefined) search.set("active", String(params.active));
    const qs = search.toString();
    return request<TeacherOverview[]>(`/teachers/overview${qs ? `?${qs}` : ""}`);
  },
  createTeacher: (body: TeacherInput) =>
    request<Teacher>("/teachers", { method: "POST", body: JSON.stringify(body) }),
  updateTeacher: (id: number, body: TeacherInput) =>
    request<Teacher>(`/teachers/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteTeacher: (id: number) => request<void>(`/teachers/${id}`, { method: "DELETE" }),
  golestanStatus: () => request<GolestanStatus>("/teachers/golestan/status"),
  syncGolestan: (body: GolestanSyncRequest) =>
    request<GolestanSync | GolestanJob>("/teachers/golestan/sync", {
      method: "POST", body: JSON.stringify({ ...body, background: true })
    }),
  golestanJob: (jobId?: string) =>
    request<GolestanJob>(`/teachers/golestan/sync${jobId ? `/${jobId}` : ""}`),

  projectTeachers: (projectId: number) =>
    request<ProjectTeacher[]>(`/projects/${projectId}/teachers`),
  addProjectTeachers: (projectId: number, teacherIds: number[]) =>
    request<{ added: number; total: number }>(`/projects/${projectId}/teachers`, {
      method: "POST", body: JSON.stringify({ teacher_ids: teacherIds })
    }),
  removeProjectTeacher: (projectId: number, teacherId: number) =>
    request<void>(`/projects/${projectId}/teachers/${teacherId}`, { method: "DELETE" }),
  readiness: (projectId: number) => request<Readiness>(`/projects/${projectId}/readiness`),
  cohortCourses: (projectId: number, programId: number) =>
    request<CohortCourseRow[]>(
      `/expert/cohort-courses?project_id=${projectId}&program_id=${programId}`
    ),
  saveCohortCourses: (
    projectId: number,
    programId: number,
    rows: { group_id: number; course_id: number; teacher_id: number; population: number }[]
  ) =>
    request<{ saved: number }>("/expert/cohort-courses", {
      method: "PUT", body: JSON.stringify({ project_id: projectId, program_id: programId, rows })
    }),

  cohorts: (programId: number) => request<Group[]>(`/cohorts?program_id=${programId}`),
  bulkCohorts: (programId: number, rows: { entry_year: number; entry_semester: number; population: number }[]) =>
    request<Group[]>("/cohorts/bulk", {
      method: "PUT", body: JSON.stringify({ program_id: programId, rows })
    }),

  sections: (projectId: number) => request<Section[]>(`/sections?project_id=${projectId}`),
  createSection: (projectId: number, body: Omit<Section, "id" | "project_id">) =>
    request<Section>(`/sections?project_id=${projectId}`, { method: "POST", body: JSON.stringify(body) }),
  deleteSection: (id: number) => request<void>(`/sections/${id}`, { method: "DELETE" }),

  generateSections: (projectId: number, programId: number | null, replace = false) =>
    request<{ created: number }>("/expert/sections:generate", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, program_id: programId, replace })
    }),
  autoAssignTeachers: (projectId: number) =>
    request<{ assigned: number }>("/expert/teachers:assign", {
      method: "POST", body: JSON.stringify({ project_id: projectId })
    }),
  adminUsers: () => request<AdminUser[]>("/admin/users"),
  createAdminUser: (body: AdminUserInput) =>
    request<AdminUser>("/admin/users", { method: "POST", body: JSON.stringify(body) }),
  updateAdminUser: (id: number, body: AdminUserInput) =>
    request<AdminUser>(`/admin/users/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  offerings: (projectId: number, programId?: number) =>
    request<Offering[]>(
      `/admin/terms/${projectId}/offerings${programId ? `?program_id=${programId}` : ""}`
    ),
  setOfferings: (projectId: number, courseIds: number[], programId?: number) =>
    request<{ ok: boolean; count: number }>(`/admin/terms/${projectId}/offerings`, {
      method: "PUT", body: JSON.stringify({ course_ids: courseIds, program_id: programId ?? null })
    }),
  manageableTeachers: () => request<ManageableTeacher[]>("/admin/manageable-teachers"),
  termSchedule: (projectId: number) =>
    request<{ run_id: string | null; schedule: ScheduleRow[] }>(`/admin/terms/${projectId}/schedule`),
  precheck: (projectId: number) => request<PrecheckItem[]>(`/projects/${projectId}/precheck`),
  latestRun: (projectId: number) =>
    request<{ run_id: string; metrics: Metrics; finished_at: string | null } | null>(
      `/projects/${projectId}/latest-run`
    ),
  runs: (projectId: number) => request<RunSummary[]>(`/runs/by-project/${projectId}`),
  sectionsView: (projectId: number, params: { q?: string; department?: string; page?: number; size?: number } = {}) => {
    const query = new URLSearchParams({ project_id: String(projectId) });
    if (params.q) query.set("q", params.q);
    if (params.department) query.set("department", params.department);
    query.set("page", String(params.page ?? 1));
    query.set("size", String(params.size ?? 50));
    return request<{ items: SectionRow[]; total: number; page: number; size: number }>(
      `/sections/view?${query.toString()}`
    );
  },
  startRun: (projectId: number, body: Record<string, unknown> = {}) =>
    request<{ run_id: string; enabled_goals?: string[] }>("/runs", {
      method: "POST", body: JSON.stringify({ project_id: projectId, ...body })
    }),
  runStatus: (runId: string) => request<RunStatus>(`/runs/${runId}/status`),
  runGoals: (runId: string) => request<{ goals: Goal[]; metrics: Metrics; group_breakdown?: GroupBreakdown[] }>(`/runs/${runId}/goals`),
  report: (runId: string) => request<Report>(`/runs/${runId}/assignments`),
  exportUrl: (runId: string) => `${API_BASE}/exports/${runId}.xlsx`
};
