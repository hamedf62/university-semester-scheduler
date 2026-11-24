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
  start_date: string; end_date: string;
  start_date_jalali: string; end_date_jalali: string;
  total_weeks: number; is_active: boolean;
}
export interface TermInput {
  code: string; start_date_jalali: string; end_date_jalali: string;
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
  faculty_id: number | null;
}
export interface Classroom {
  id: number; name: string; code: string; building: string; capacity: number;
  type: string; faculty_id: number | null; is_active: boolean;
}
export interface Teacher {
  id: number; name: string; code: string; faculty_id: number | null;
  max_sessions_per_week: number; is_active: boolean;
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
export interface Project { id: number; name: string; term_id: number; description: string; is_active: boolean }
export interface Goal { name: string; value: number | null; status: string }
export interface Metrics {
  total_sessions: number; scheduled_sessions: number; unassigned_sessions: number;
  teacher_gap_hours: number; student_gap_hours: number;
  teacher_presence_days: number; student_presence_days: number;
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
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      detail = await response.text();
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  list: <T>(resource: string, params: Record<string, string | number> = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString();
    return request<Page<T>>(`/${resource}${query ? `?${query}` : ""}`);
  },
  create: <T>(resource: string, body: unknown, params = "") =>
    request<T>(`/${resource}${params}`, { method: "POST", body: JSON.stringify(body) }),
  update: <T>(resource: string, id: number, body: unknown, params = "") =>
    request<T>(`/${resource}/${id}${params}`, { method: "PUT", body: JSON.stringify(body) }),
  remove: (resource: string, id: number) =>
    request<void>(`/${resource}/${id}`, { method: "DELETE" }),

  login: (username: string, password: string) =>
    request<Me>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<Me>("/auth/me"),

  terms: () => request<Term[]>("/terms"),
  projects: () => request<Project[]>("/projects"),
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
  quickTeacher: (name: string, facultyId?: number | null) =>
    request<Teacher>("/teachers/quick", {
      method: "POST", body: JSON.stringify({ name, faculty_id: facultyId ?? null })
    }),
  teacherCourses: (teacherId: number) => request<number[]>(`/teachers/${teacherId}/courses`),
  setTeacherCourses: (teacherId: number, courseIds: number[]) =>
    request<void>(`/teachers/${teacherId}/courses`, { method: "PUT", body: JSON.stringify(courseIds) }),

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
    request<{ run_id: string }>("/runs", {
      method: "POST", body: JSON.stringify({ project_id: projectId, ...body })
    }),
  runStatus: (runId: string) => request<RunStatus>(`/runs/${runId}/status`),
  runGoals: (runId: string) => request<{ goals: Goal[]; metrics: Metrics }>(`/runs/${runId}/goals`),
  report: (runId: string) => request<Report>(`/runs/${runId}/assignments`),
  exportUrl: (runId: string) => `${API_BASE}/exports/${runId}.xlsx`
};
