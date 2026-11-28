import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Card, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { TaskTable } from "@/components/task/TaskTable";
import { useProjects, useWorkspaceTasks } from "@/hooks/queries";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { formatDate, isOverdue } from "@/lib/utils";
import { PRIORITIES, STATUSES } from "@/lib/types";

export default function MyTasksPage() {
  const { workspace } = useCurrentWorkspace();
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [overdue, setOverdue] = useState(false);
  const [sort, setSort] = useState("due_date");
  const [order, setOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  const projects = useProjects(workspace?.id);
  const keyOf = (id: string) => projects.data?.items.find((p) => p.id === id)?.key ?? "";

  const tasks = useWorkspaceTasks(workspace?.id, {
    assignee: "me", status: status || undefined, priority: priority || undefined, overdue: overdue || undefined,
    sort, order, page, page_size: 15,
  });
  const upcoming = useWorkspaceTasks(workspace?.id, { assignee: "me", status: ["backlog", "todo", "in_progress", "in_review"], sort: "due_date", order: "asc", page_size: 5 });
  const dueSoon = upcoming.data?.items.filter((t) => t.due_date) ?? [];

  const reset = (fn: () => void) => { fn(); setPage(1); };
  const pages = tasks.data ? Math.ceil(tasks.data.total / tasks.data.page_size) : 1;

  return (
    <div>
      <PageHeader title="My tasks" subtitle="Everything assigned to you across projects" />
      {dueSoon.length > 0 && (
        <Card className="mb-4 p-4">
          <h2 className="mb-2 font-semibold">Upcoming deadlines</h2>
          <ul className="divide-y text-sm">
            {dueSoon.map((t) => (
              <li key={t.id} className="flex cursor-pointer items-center justify-between gap-3 py-1.5 hover:text-primary" onClick={() => nav(`/projects/${t.project_id}?task=${t.id}`)}>
                <span className="truncate">{keyOf(t.project_id)}-{t.number} {t.title}</span>
                <span className={isOverdue(t.due_date, t.status) ? "shrink-0 font-medium text-red-500" : "shrink-0 text-muted-foreground"}>{formatDate(t.due_date)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Select className="w-40" aria-label="Filter by status" value={status} onChange={(e) => reset(() => setStatus(e.target.value))}>
          <option value="">All statuses</option>{STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </Select>
        <Select className="w-40" aria-label="Filter by priority" value={priority} onChange={(e) => reset(() => setPriority(e.target.value))}>
          <option value="">All priorities</option>{PRIORITIES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </Select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={overdue} onChange={(e) => reset(() => setOverdue(e.target.checked))} /> Overdue only</label>
      </div>
      {tasks.isLoading ? <Skeleton className="h-64" /> : !tasks.data?.items.length ? (
        <EmptyState title="Nothing assigned to you" description="Tasks assigned to you will show up here." />
      ) : (
        <div className="space-y-3">
          <TaskTable
            tasks={tasks.data.items} keyOf={(t) => `${keyOf(t.project_id)}-${t.number}`} onOpen={(t) => nav(`/projects/${t.project_id}?task=${t.id}`)}
            sort={sort} order={order} onSort={(f) => { if (f === sort) setOrder(order === "asc" ? "desc" : "asc"); else { setSort(f); setOrder("asc"); } }}
          />
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>{tasks.data.total} tasks</span>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
              <span>Page {page} of {pages}</span>
              <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
