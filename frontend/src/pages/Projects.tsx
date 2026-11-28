import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FolderKanban, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Badge, Card, EmptyState, PageHeader, PriorityBadge, Skeleton } from "@/components/ui/misc";
import { useProjects } from "@/hooks/queries";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { api, errorMessage } from "@/lib/api";
import { formatDate, isOverdue, label } from "@/lib/utils";
import { PRIORITIES, PROJECT_STATUSES, type Priority, type Project, type ProjectStatus } from "@/lib/types";

export function ProjectFormDialog({
  open, onClose, workspaceId, project,
}: { open: boolean; onClose: () => void; workspaceId: string; project?: Project }) {
  const qc = useQueryClient();
  const blank = { name: "", description: "", priority: "medium" as Priority, status: "active" as ProjectStatus, deadline: "", key: "" };
  const [f, setF] = useState(
    project ? { name: project.name, description: project.description ?? "", priority: project.priority, status: project.status, deadline: project.deadline ?? "", key: project.key } : blank,
  );
  const m = useMutation({
    mutationFn: () => {
      const body = { name: f.name.trim(), description: f.description || null, priority: f.priority, status: f.status, deadline: f.deadline || null };
      return project
        ? api.patch<Project>(`/workspaces/${workspaceId}/projects/${project.id}`, body)
        : api.post<Project>(`/workspaces/${workspaceId}/projects`, { ...body, key: f.key || undefined });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["project"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(project ? "Project updated" : "Project created");
      if (!project) setF(blank);
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const nameErr = f.name && f.name.trim().length < 2 ? "At least 2 characters" : undefined;
  const keyErr = f.key && !/^[A-Za-z][A-Za-z0-9]{1,7}$/.test(f.key) ? "2–8 letters/digits, starting with a letter" : undefined;
  return (
    <Dialog open={open} onClose={onClose} title={project ? "Edit project" : "New project"}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (f.name.trim().length >= 2 && !keyErr) m.mutate(); }}>
        <Field label="Name" error={nameErr}><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></Field>
        {!project && (
          <Field label="Key" hint="Prefix for task ids, e.g. WEB → WEB-12. Auto-generated if blank." error={keyErr}>
            <Input value={f.key} onChange={(e) => setF({ ...f, key: e.target.value.toUpperCase() })} maxLength={8} />
          </Field>
        )}
        <Field label="Description"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Status"><Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as ProjectStatus })}>{PROJECT_STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
          <Field label="Priority"><Select value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value as Priority })}>{PRIORITIES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
        </div>
        <Field label="Deadline"><Input type="date" value={f.deadline} onChange={(e) => setF({ ...f, deadline: e.target.value })} /></Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={m.isPending || f.name.trim().length < 2 || !!keyErr}>{project ? "Save" : "Create project"}</Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function ProjectsPage() {
  const { workspace } = useCurrentWorkspace();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const projects = useProjects(workspace?.id, { q: q || undefined, status: status || undefined });

  return (
    <div>
      <PageHeader title="Projects" subtitle={workspace?.name} actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> New project</Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Input className="max-w-xs" placeholder="Search projects…" aria-label="Search projects" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="w-40" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {PROJECT_STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </Select>
      </div>
      {projects.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-40" />)}</div>
      ) : !projects.data?.items.length ? (
        <EmptyState icon={<FolderKanban className="h-9 w-9" />} title={q || status ? "No matching projects" : "No projects yet"} description="Projects hold your Kanban board, members and activity." action={<Button onClick={() => setCreating(true)}>Create a project</Button>} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {projects.data.items.map((p) => {
            const pct = p.total_tasks ? Math.round((p.done_tasks / p.total_tasks) * 100) : 0;
            return (
              <Link key={p.id} to={`/projects/${p.id}`}>
                <Card className="h-full p-4 transition-shadow hover:shadow-md">
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div><span className="font-mono text-xs text-muted-foreground">{p.key}</span><h3 className="font-semibold">{p.name}</h3></div>
                    <PriorityBadge priority={p.priority} />
                  </div>
                  <p className="mb-3 line-clamp-2 min-h-[2.5rem] text-sm text-muted-foreground">{p.description || "No description"}</p>
                  <div className="mb-1 flex justify-between text-xs text-muted-foreground"><span>{p.done_tasks}/{p.total_tasks} tasks</span><span>{pct}%</span></div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full bg-primary" style={{ width: `${pct}%` }} /></div>
                  <div className="mt-3 flex items-center justify-between text-xs">
                    <Badge>{label(p.status)}</Badge>
                    <span className={isOverdue(p.deadline) && p.status !== "completed" ? "text-red-500" : "text-muted-foreground"}>{p.deadline ? `Due ${formatDate(p.deadline)}` : "No deadline"}</span>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
      {workspace && <ProjectFormDialog open={creating} onClose={() => setCreating(false)} workspaceId={workspace.id} />}
    </div>
  );
}
