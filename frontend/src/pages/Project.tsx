import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2, UserPlus, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { Avatar, Badge, Card, EmptyState, PriorityBadge, Skeleton } from "@/components/ui/misc";
import { CreateTaskDialog } from "@/components/task/CreateTaskDialog";
import { KanbanBoard } from "@/components/task/KanbanBoard";
import { TaskDrawer } from "@/components/task/TaskDrawer";
import { TaskTable } from "@/components/task/TaskTable";
import { useActivity, useBoard, useLabels, useMembers, useProject, useProjectTasks } from "@/hooks/queries";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { api, errorMessage } from "@/lib/api";
import { applyFilters, emptyColumns, type Columns } from "@/lib/board";
import { socket } from "@/lib/socket";
import { cn, formatDate, label, timeAgo } from "@/lib/utils";
import { PRIORITIES, STATUSES, type TaskStatus } from "@/lib/types";
import { ProjectFormDialog } from "./Projects";

type Tab = "board" | "list" | "overview" | "activity";

export default function ProjectPage() {
  const { projectId } = useParams();
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { workspace, canManage } = useCurrentWorkspace();
  const wsId = workspace?.id;
  const project = useProject(wsId, projectId);
  const board = useBoard(wsId, projectId);
  const members = useMembers(wsId);
  const labels = useLabels(wsId);

  const [tab, setTab] = useState<Tab>("board");
  const [filters, setFilters] = useState({ q: "", assignee: "", priority: "", label: "" });
  const [createIn, setCreateIn] = useState<TaskStatus | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [online, setOnline] = useState<string[]>([]);
  const openTask = params.get("task");

  // Join the project's realtime room (live board sync + presence).
  useEffect(() => {
    if (!projectId) return;
    const leave = socket.subscribe(projectId);
    const off = socket.on((e) => {
      // Only one project room is subscribed at a time on this page, so presence events are ours.
      if (e.type === "subscribed" && e.presence) setOnline(e.presence);
      else if (e.type === "presence.update") setOnline((e.data as { users?: string[] } | undefined)?.users ?? []);
    });
    return () => { leave(); off(); };
  }, [projectId]);

  const columns: Columns = board.data ?? emptyColumns();
  const filtered = useMemo(() => applyFilters(columns, filters), [columns, filters]); // eslint-disable-line react-hooks/exhaustive-deps
  const allTasks = Object.values(columns).flat();
  const filtersActive = !!(filters.q || filters.assignee || filters.priority || filters.label);

  const move = useMutation({
    mutationFn: (v: { id: string; status: TaskStatus; before: string | null; after: string | null; next: Columns }) =>
      api.post(`/tasks/${v.id}/move`, { status: v.status, before_id: v.before, after_id: v.after }),
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: ["board", projectId] });
      const prev = qc.getQueryData<Columns>(["board", projectId]);
      qc.setQueryData(["board", projectId], v.next); // optimistic
      return { prev };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(["board", projectId], ctx.prev); // roll back
      toast.error(errorMessage(e, "Couldn't move task"));
    },
    onSettled: () => {
      for (const k of [["board", projectId], ["project", projectId], ["dashboard"], ["ws-tasks"], ["project-tasks"]]) qc.invalidateQueries({ queryKey: k });
    },
  });

  const del = useMutation({
    mutationFn: () => api.delete(`/workspaces/${wsId}/projects/${projectId}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["projects"] }); toast.success("Project deleted"); nav("/projects"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const addMember = useMutation({
    mutationFn: (userId: string) => api.post(`/workspaces/${wsId}/projects/${projectId}/members`, { user_id: userId }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["project", projectId] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const removeMember = useMutation({
    mutationFn: (userId: string) => api.delete(`/workspaces/${wsId}/projects/${projectId}/members/${userId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["project", projectId] }),
    onError: (e) => toast.error(errorMessage(e)),
  });

  const setTask = (id: string | null) => {
    const next = new URLSearchParams(params);
    if (id) next.set("task", id); else next.delete("task");
    setParams(next, { replace: true });
  };

  if (project.isError) return <EmptyState title="Project not found" description="It may have been deleted, or you may not have access." />;
  const p = project.data;
  if (!p || !wsId) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-96" /></div>;

  const pct = p.total_tasks ? Math.round((p.done_tasks / p.total_tasks) * 100) : 0;
  const memberUsers = members.data ?? [];
  const nonMembers = memberUsers.filter((m) => !p.members.some((pm) => pm.user.id === m.user.id));

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">{p.key}</span>
            <h1 className="text-2xl font-semibold tracking-tight">{p.name}</h1>
            <Badge>{label(p.status)}</Badge><PriorityBadge priority={p.priority} />
          </div>
          {p.description && <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{p.description}</p>}
        </div>
        <div className="flex items-center gap-2">
          <div className="mr-2 flex -space-x-2" aria-label="Online now">
            {memberUsers.filter((m) => online.includes(m.user.id)).map((m) => (
              <span key={m.user.id} className="relative" title={`${m.user.full_name} (online)`}>
                <Avatar user={m.user} size={28} /><span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-emerald-500 ring-2 ring-card" />
              </span>
            ))}
          </div>
          {canManage && <Button variant="outline" size="sm" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" /> Edit</Button>}
          {canManage && <Button variant="outline" size="sm" aria-label="Delete project" onClick={() => setConfirmDelete(true)}><Trash2 className="h-4 w-4" /></Button>}
          <Button size="sm" onClick={() => setCreateIn("todo")}><Plus className="h-4 w-4" /> New task</Button>
        </div>
      </div>

      <div role="tablist" className="mb-4 flex gap-1 border-b">
        {(["board", "list", "overview", "activity"] as Tab[]).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm font-medium capitalize", tab === t ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {t}
          </button>
        ))}
      </div>

      {(tab === "board" || tab === "list") && (
        <div className="mb-4 flex flex-wrap gap-2">
          <Input className="w-56" placeholder="Filter tasks…" aria-label="Filter tasks" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
          <Select className="w-40" aria-label="Filter by assignee" value={filters.assignee} onChange={(e) => setFilters({ ...filters, assignee: e.target.value })}>
            <option value="">All assignees</option><option value="none">Unassigned</option>
            {memberUsers.map((m) => <option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}
          </Select>
          <Select className="w-36" aria-label="Filter by priority" value={filters.priority} onChange={(e) => setFilters({ ...filters, priority: e.target.value })}>
            <option value="">All priorities</option>{PRIORITIES.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </Select>
          <Select className="w-36" aria-label="Filter by label" value={filters.label} onChange={(e) => setFilters({ ...filters, label: e.target.value })}>
            <option value="">All labels</option>{labels.data?.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </Select>
          {filtersActive && <Button variant="ghost" size="sm" onClick={() => setFilters({ q: "", assignee: "", priority: "", label: "" })}>Clear</Button>}
        </div>
      )}

      {tab === "board" && (board.isLoading ? (
        <div className="flex gap-3">{STATUSES.map((s) => <Skeleton key={s.id} className="h-80 w-72 shrink-0" />)}</div>
      ) : (
        <KanbanBoard
          columns={filtered} projectKey={p.key} canEdit disabledDrag={filtersActive}
          onOpen={setTask} onAdd={setCreateIn}
          onMove={(id, status, before, after, next) => move.mutate({ id, status, before, after, next })}
        />
      ))}
      {tab === "board" && filtersActive && <p className="text-xs text-muted-foreground">Drag-and-drop is paused while filters are active.</p>}

      {tab === "list" && <ListView wsId={wsId} projectId={p.id} projectKey={p.key} filters={filters} onOpen={setTask} />}

      {tab === "overview" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="p-4 lg:col-span-2">
            <h2 className="mb-3 font-semibold">Progress</h2>
            <div className="mb-1 flex justify-between text-sm"><span>{p.done_tasks} of {p.total_tasks} tasks done</span><span>{pct}%</span></div>
            <div className="h-2.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} /></div>
            <div className="mt-5 grid grid-cols-5 gap-2 text-center">
              {STATUSES.map((s) => (
                <div key={s.id} className="rounded-md bg-muted/60 p-2"><p className="text-lg font-semibold">{columns[s.id]?.length ?? 0}</p><p className="text-xs text-muted-foreground">{s.label}</p></div>
              ))}
            </div>
            <dl className="mt-5 grid grid-cols-2 gap-3 text-sm">
              <div><dt className="text-muted-foreground">Deadline</dt><dd>{formatDate(p.deadline)}</dd></div>
              <div><dt className="text-muted-foreground">Created</dt><dd>{formatDate(p.created_at)}</dd></div>
            </dl>
          </Card>
          <Card className="p-4">
            <h2 className="mb-3 font-semibold">Project members</h2>
            <ul className="space-y-2">
              {p.members.map((m) => (
                <li key={m.id} className="flex items-center gap-2 text-sm">
                  <Avatar user={m.user} size={24} /><span className="flex-1 truncate">{m.user.full_name}</span>
                  {canManage && <button aria-label={`Remove ${m.user.full_name}`} className="text-muted-foreground hover:text-destructive" onClick={() => removeMember.mutate(m.user.id)}><X className="h-4 w-4" /></button>}
                </li>
              ))}
              {!p.members.length && <p className="text-sm text-muted-foreground">No members assigned.</p>}
            </ul>
            {canManage && nonMembers.length > 0 && (
              <div className="mt-3 flex items-center gap-2">
                <UserPlus className="h-4 w-4 text-muted-foreground" />
                <Select aria-label="Add project member" value="" onChange={(e) => e.target.value && addMember.mutate(e.target.value)}>
                  <option value="">Add member…</option>
                  {nonMembers.map((m) => <option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}
                </Select>
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === "activity" && <ActivityTab wsId={wsId} projectId={p.id} />}

      {createIn && <CreateTaskDialog open onClose={() => setCreateIn(null)} workspaceId={wsId} projectId={p.id} initialStatus={createIn} />}
      {openTask && <TaskDrawer taskId={openTask} workspaceId={wsId} projectKey={p.key} projectTasks={allTasks} onClose={() => setTask(null)} />}
      {editing && <ProjectFormDialog open onClose={() => setEditing(false)} workspaceId={wsId} project={p} />}
      <ConfirmDialog open={confirmDelete} onClose={() => setConfirmDelete(false)} loading={del.isPending} title={`Delete “${p.name}”?`} description="All tasks, comments and attachments in this project will be permanently deleted." onConfirm={() => del.mutate()} />
    </div>
  );
}

function ListView({ wsId, projectId, projectKey, filters, onOpen }: {
  wsId: string; projectId: string; projectKey: string;
  filters: { q: string; assignee: string; priority: string; label: string }; onOpen: (id: string) => void;
}) {
  const [sort, setSort] = useState("position");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const params = {
    page, page_size: 15, sort, order, q: filters.q || undefined,
    assignee_id: filters.assignee && filters.assignee !== "none" ? filters.assignee : undefined,
    unassigned: filters.assignee === "none" || undefined,
    priority: filters.priority || undefined, label_id: filters.label || undefined,
  };
  useEffect(() => setPage(1), [filters.q, filters.assignee, filters.priority, filters.label]);
  const q = useProjectTasks(wsId, projectId, params);
  if (q.isLoading) return <Skeleton className="h-64" />;
  if (!q.data?.items.length) return <EmptyState title="No tasks match" description="Try clearing the filters or create a new task." />;
  const pages = Math.ceil(q.data.total / q.data.page_size);
  return (
    <div className="space-y-3">
      <TaskTable
        tasks={q.data.items} keyOf={(t) => `${projectKey}-${t.number}`} onOpen={(t) => onOpen(t.id)} sort={sort} order={order}
        onSort={(f) => { if (f === sort) setOrder(order === "asc" ? "desc" : "asc"); else { setSort(f); setOrder("asc"); } }}
      />
      <div className="flex items-center justify-between text-sm text-muted-foreground">
        <span>{q.data.total} tasks</span>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      </div>
    </div>
  );
}

function ActivityTab({ wsId, projectId }: { wsId: string; projectId: string }) {
  const a = useActivity(wsId, projectId);
  if (a.isLoading) return <Skeleton className="h-64" />;
  if (!a.data?.items.length) return <EmptyState title="No activity yet" />;
  return (
    <Card className="divide-y">
      {a.data.items.map((x) => (
        <div key={x.id} className="flex items-center gap-3 px-4 py-3 text-sm">
          {x.actor && <Avatar user={x.actor} size={24} />}
          <span className="flex-1">{x.summary}</span>
          <span className="text-xs text-muted-foreground">{timeAgo(x.created_at)}</span>
        </div>
      ))}
    </Card>
  );
}
