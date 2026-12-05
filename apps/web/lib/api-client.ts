const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });

  if (!res.ok) {
    let message = res.statusText;
    try {
      const body = await res.json();
      message = body.detail || message;
    } catch {
      // response had no JSON body
    }
    throw new ApiError(res.status, message);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const apiClient = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: "POST",
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: body ? JSON.stringify(body) : undefined }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

export const API_BASE = API_BASE_URL;

export type Role = "admin" | "manager" | "employee" | "knowledge_editor" | "auditor";

export interface CurrentUser {
  id: string;
  email: string;
  full_name: string;
  title: string | null;
  is_active: boolean;
  roles: Role[];
  department_ids: string[];
  managed_department_ids: string[];
}

export interface SetupStatus {
  is_configured: boolean;
  organization_name: string | null;
  oidc_available: boolean;
}

export type Visibility = "org" | "department" | "private";
export type IngestionStatus = "uploaded" | "queued" | "processing" | "indexed" | "failed";

export interface DocumentVersion {
  id: string;
  version_number: number;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  status: IngestionStatus;
  error_message: string | null;
  uploaded_by: string;
  created_at: string;
  indexed_at: string | null;
}

export interface WorkLoomDocument {
  id: string;
  title: string;
  owner_id: string;
  department_id: string | null;
  visibility: Visibility;
  tags: string[];
  review_date: string | null;
  is_stale: boolean;
  created_at: string;
  updated_at: string;
  current_version: DocumentVersion | null;
  version_count: number;
}

export interface Citation {
  kind: "document" | "project_task";
  document_id: string | null;
  version_id: string | null;
  chunk_id: string | null;
  project_id: string | null;
  task_id: string | null;
  title: string;
  version_number: number | null;
  similarity: number | null;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  evidence_note: string | null;
  model_used: string | null;
  created_at: string;
  citations: Citation[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export type RequestStatus = "draft" | "pending_approval" | "approved" | "rejected" | "fulfilling" | "fulfilled" | "cancelled";

export interface WorkRequest {
  id: string;
  requester_id: string;
  requester_name: string;
  department_id: string | null;
  request_type: "equipment" | "access";
  title: string;
  details: string;
  status: RequestStatus;
  approver_id: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  fulfilled_by: string | null;
  fulfilled_at: string | null;
  fulfillment_note: string | null;
  created_at: string;
  updated_at: string;
  can_decide: boolean;
  can_fulfill: boolean;
}

export type TicketStatus = "open" | "awaiting_employee" | "in_progress" | "resolved" | "closed";

export interface TicketCommentItem {
  id: string;
  author_id: string;
  author_name: string;
  content: string;
  created_at: string;
}

export interface SupportTicket {
  id: string;
  requester_id: string;
  requester_name: string;
  subject: string;
  description: string;
  attempted_steps: string | null;
  status: TicketStatus;
  assigned_to: string | null;
  resolution_note: string | null;
  created_at: string;
  updated_at: string;
  comments: TicketCommentItem[];
}

export interface OnboardingTemplateTaskItem {
  id: string;
  title: string;
  description: string;
  order_index: number;
}

export interface OnboardingTemplateItem {
  id: string;
  name: string;
  description: string;
  created_at: string;
  tasks: OnboardingTemplateTaskItem[];
}

export interface OnboardingTaskItem {
  id: string;
  title: string;
  description: string;
  order_index: number;
  is_complete: boolean;
  completed_at: string | null;
}

export interface OnboardingAssignmentItem {
  id: string;
  template_id: string;
  template_name: string;
  employee_id: string;
  employee_name: string;
  assigned_by: string;
  created_at: string;
  tasks: OnboardingTaskItem[];
  progress_percent: number;
}

export interface NotificationItem {
  id: string;
  type: string;
  title: string;
  body: string;
  link: string | null;
  is_read: boolean;
  created_at: string;
}

export type ProjectStatus = "active" | "on_hold" | "completed";
export type TaskStatus = "todo" | "in_progress" | "blocked" | "done";

export interface ProjectTaskItem {
  id: string;
  title: string;
  description: string;
  assignee_id: string | null;
  assignee_name: string | null;
  status: TaskStatus;
  due_date: string | null;
  is_overdue: boolean;
  blocker_note: string | null;
  proposed: boolean;
  external_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  owner_id: string;
  owner_name: string;
  department_id: string | null;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
  task_count: number;
  done_count: number;
  blocked_count: number;
  overdue_count: number;
}

export interface ProjectDetailItem extends ProjectItem {
  tasks: ProjectTaskItem[];
}

export interface ProjectRef {
  id: string;
  name: string;
}

export interface PersonItem {
  id: string;
  full_name: string;
  email: string;
  title: string | null;
  department_names: string[];
  skills: string[];
  owned_projects: ProjectRef[];
  assigned_task_count: number;
}

export interface ExpertMatchItem {
  person: PersonItem;
  matched_skill: string;
}

export type AgentRunStatus = "pending" | "running" | "awaiting_approval" | "succeeded" | "failed" | "cancelled";

export interface ToolCallEntry {
  tool: string;
  detail: string;
  at: string;
}

export interface AgentRunItem {
  id: string;
  user_id: string;
  user_name: string;
  agent: string;
  task_summary: string;
  status: AgentRunStatus;
  tool_calls: ToolCallEntry[];
  conversation_id: string | null;
  model_used: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
  result_summary: string | null;
}

export interface ReviewIssueItem {
  id: string;
  issue_type: "stale_document" | "documentation_gap";
  document_id: string | null;
  document_title: string | null;
  title: string;
  detail: string;
  routed_to: string | null;
  routed_to_name: string | null;
  status: "open" | "dismissed" | "resolved";
  created_at: string;
  resolved_at: string | null;
}
