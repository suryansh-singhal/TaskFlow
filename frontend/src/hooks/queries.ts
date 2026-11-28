import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type {
  Activity, Attachment, Comment, Dashboard, Invitation, Label, Member, Notification, Page,
  Project, SearchResults, Task, TaskDetail, Workspace,
} from "@/lib/types";

const get = <T,>(url: string, params?: object) => api.get<T>(url, { params }).then((r) => r.data);

export const workspacesQ = () => ({ queryKey: ["workspaces"], queryFn: () => get<Workspace[]>("/workspaces") });
export const useWorkspaces = () => useQuery(workspacesQ());

export const useMembers = (ws?: string) =>
  useQuery({ queryKey: ["members", ws], queryFn: () => get<Member[]>(`/workspaces/${ws}/members`), enabled: !!ws });
export const useInvitations = (ws?: string, enabled = true) =>
  useQuery({ queryKey: ["invitations", ws], queryFn: () => get<Invitation[]>(`/workspaces/${ws}/invitations`), enabled: !!ws && enabled });
export const useLabels = (ws?: string) =>
  useQuery({ queryKey: ["labels", ws], queryFn: () => get<Label[]>(`/workspaces/${ws}/labels`), enabled: !!ws });

export const useProjects = (ws?: string, params: object = {}) =>
  useQuery({
    queryKey: ["projects", ws, params],
    queryFn: () => get<Page<Project>>(`/workspaces/${ws}/projects`, { page_size: 100, ...params }),
    enabled: !!ws,
  });
export const useProject = (ws?: string, id?: string) =>
  useQuery({ queryKey: ["project", id], queryFn: () => get<Project>(`/workspaces/${ws}/projects/${id}`), enabled: !!ws && !!id });

export const useBoard = (ws?: string, id?: string) =>
  useQuery({
    queryKey: ["board", id],
    queryFn: () => get<Record<string, Task[]>>(`/workspaces/${ws}/projects/${id}/board`),
    enabled: !!ws && !!id,
  });

export const useProjectTasks = (ws: string | undefined, id: string | undefined, params: object) =>
  useQuery({
    queryKey: ["project-tasks", id, params],
    queryFn: () => get<Page<Task>>(`/workspaces/${ws}/projects/${id}/tasks`, params),
    enabled: !!ws && !!id,
    placeholderData: keepPreviousData,
  });

export const useWorkspaceTasks = (ws: string | undefined, params: object) =>
  useQuery({
    queryKey: ["ws-tasks", ws, params],
    queryFn: () => get<Page<Task>>(`/workspaces/${ws}/tasks`, params),
    enabled: !!ws,
    placeholderData: keepPreviousData,
  });

export const useTask = (id?: string) =>
  useQuery({ queryKey: ["task", id], queryFn: () => get<TaskDetail>(`/tasks/${id}`), enabled: !!id });
export const useComments = (id?: string) =>
  useQuery({ queryKey: ["comments", id], queryFn: () => get<Comment[]>(`/tasks/${id}/comments`), enabled: !!id });
export const useAttachments = (id?: string) =>
  useQuery({ queryKey: ["attachments", id], queryFn: () => get<Attachment[]>(`/tasks/${id}/attachments`), enabled: !!id });

export const useDashboard = (ws?: string, projectId?: string) =>
  useQuery({
    queryKey: ["dashboard", ws, projectId],
    queryFn: () => get<Dashboard>(`/workspaces/${ws}/dashboard`, projectId ? { project_id: projectId } : undefined),
    enabled: !!ws,
  });

export const useActivity = (ws?: string, projectId?: string) =>
  useQuery({
    queryKey: ["activity", ws, projectId],
    queryFn: () =>
      get<Page<Activity>>(
        projectId ? `/workspaces/${ws}/projects/${projectId}/activity` : `/workspaces/${ws}/activity`,
        { page_size: 30 },
      ),
    enabled: !!ws,
  });

export const useNotifications = () =>
  useQuery({ queryKey: ["notifications"], queryFn: () => get<Page<Notification>>("/notifications", { page_size: 30 }) });
export const useUnreadCount = () =>
  useQuery({
    queryKey: ["unread-count"],
    queryFn: () => get<{ count: number }>("/notifications/unread-count"),
    refetchInterval: 60_000,
  });

export const useSearch = (ws: string | undefined, q: string) =>
  useQuery({
    queryKey: ["search", ws, q],
    queryFn: () => get<SearchResults>(`/workspaces/${ws}/search`, { q }),
    enabled: !!ws && q.trim().length >= 2,
  });
