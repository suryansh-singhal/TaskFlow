export type WorkspaceRole = "owner" | "admin" | "member";
export type Priority = "low" | "medium" | "high" | "critical";
export type TaskStatus = "backlog" | "todo" | "in_progress" | "in_review" | "done";
export type ProjectStatus = "planning" | "active" | "on_hold" | "completed" | "archived";

export interface UserBrief { id: string; full_name: string; email: string; avatar_color: string }
export interface User extends UserBrief { job_title: string | null; created_at: string }
export interface TokenPair { access_token: string; refresh_token: string; token_type: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface Workspace {
  id: string; name: string; slug: string; description: string | null; owner_id: string;
  created_at: string; my_role: WorkspaceRole | null;
}
export interface Member { id: string; user: UserBrief; role: WorkspaceRole; joined_at: string }
export interface Invitation {
  id: string; email: string; role: WorkspaceRole; expires_at: string; accepted_at: string | null;
  created_at: string; invite_link?: string;
}
export interface Label { id: string; name: string; color: string }
export interface Project {
  id: string; workspace_id: string; name: string; key: string; description: string | null;
  status: ProjectStatus; priority: Priority; deadline: string | null; created_at: string;
  members: { id: string; user: UserBrief }[]; total_tasks: number; done_tasks: number;
}
export interface TaskBrief { id: string; project_id: string; number: number; title: string; status: TaskStatus; priority: Priority }
export interface Task {
  id: string; workspace_id: string; project_id: string; number: number; title: string;
  description: string | null; status: TaskStatus; priority: Priority; due_date: string | null;
  position: number; assignee: UserBrief | null; reporter: UserBrief; labels: Label[];
  subtasks_total: number; subtasks_done: number; comment_count: number; is_blocked: boolean;
  completed_at: string | null; created_at: string; updated_at: string;
}
export interface Subtask { id: string; title: string; is_done: boolean; position: number }
export interface TaskDetail extends Task { subtasks: Subtask[]; blocked_by: TaskBrief[]; blocking: TaskBrief[] }
export interface Comment {
  id: string; task_id: string; parent_id: string | null; body: string; author: UserBrief;
  created_at: string; updated_at: string;
}
export interface Attachment {
  id: string; task_id: string; filename: string; content_type: string; size_bytes: number;
  uploaded_by: string; created_at: string;
}
export interface Activity {
  id: string; action: string; summary: string; task_id: string | null; project_id: string | null;
  actor: UserBrief | null; created_at: string;
}
export interface Notification {
  id: string; type: string; title: string; body: string | null; task_id: string | null;
  project_id: string | null; workspace_id: string | null; is_read: boolean; created_at: string;
}
export interface Dashboard {
  total_projects: number; total_tasks: number; completed_tasks: number; pending_tasks: number;
  overdue_tasks: number;
  by_priority: { key: string; count: number }[];
  by_status: { key: string; count: number }[];
  project_progress: { project_id: string; name: string; key: string; total: number; done: number; percent: number }[];
  team: { user_id: string; full_name: string; assigned: number; completed: number }[];
  completed_last_7_days: { key: string; count: number }[];
}
export interface SearchResults {
  tasks: TaskBrief[]; projects: { id: string; name: string; key: string }[]; members: UserBrief[];
}

export const STATUSES: { id: TaskStatus; label: string }[] = [
  { id: "backlog", label: "Backlog" },
  { id: "todo", label: "To Do" },
  { id: "in_progress", label: "In Progress" },
  { id: "in_review", label: "In Review" },
  { id: "done", label: "Done" },
];
export const PRIORITIES: { id: Priority; label: string }[] = [
  { id: "low", label: "Low" }, { id: "medium", label: "Medium" },
  { id: "high", label: "High" }, { id: "critical", label: "Critical" },
];
export const PROJECT_STATUSES: { id: ProjectStatus; label: string }[] = [
  { id: "planning", label: "Planning" }, { id: "active", label: "Active" },
  { id: "on_hold", label: "On hold" }, { id: "completed", label: "Completed" },
  { id: "archived", label: "Archived" },
];
