import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { useMembers } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { PRIORITIES, STATUSES, type Priority, type Task, type TaskStatus } from "@/lib/types";

export function CreateTaskDialog({
  open, onClose, workspaceId, projectId, initialStatus,
}: { open: boolean; onClose: () => void; workspaceId: string; projectId: string; initialStatus: TaskStatus }) {
  const qc = useQueryClient();
  const members = useMembers(workspaceId);
  const [f, setF] = useState({ title: "", description: "", priority: "medium" as Priority, due_date: "", assignee_id: "", status: initialStatus });
  const [prevStatus, setPrevStatus] = useState(initialStatus);
  if (prevStatus !== initialStatus) { setPrevStatus(initialStatus); setF((x) => ({ ...x, status: initialStatus })); }

  const m = useMutation({
    mutationFn: () =>
      api.post<Task>(`/workspaces/${workspaceId}/projects/${projectId}/tasks`, {
        title: f.title.trim(), description: f.description || null, priority: f.priority, status: f.status,
        due_date: f.due_date || null, assignee_id: f.assignee_id || null,
      }),
    onSuccess: () => {
      for (const k of ["board", "project-tasks", "ws-tasks", "dashboard", "projects", "project"]) qc.invalidateQueries({ queryKey: [k] });
      toast.success("Task created");
      setF({ title: "", description: "", priority: "medium", due_date: "", assignee_id: "", status: initialStatus });
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <Dialog open={open} onClose={onClose} title="Create task">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (f.title.trim()) m.mutate(); }}>
        <Field label="Title"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} maxLength={300} required placeholder="What needs to be done?" /></Field>
        <Field label="Description (Markdown)"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Column"><Select value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as TaskStatus })}>{STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
          <Field label="Priority"><Select value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value as Priority })}>{PRIORITIES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</Select></Field>
          <Field label="Assignee">
            <Select value={f.assignee_id} onChange={(e) => setF({ ...f, assignee_id: e.target.value })}>
              <option value="">Unassigned</option>
              {members.data?.map((mm) => <option key={mm.user.id} value={mm.user.id}>{mm.user.full_name}</option>)}
            </Select>
          </Field>
          <Field label="Due date"><Input type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!f.title.trim() || m.isPending}>Create task</Button>
        </div>
      </form>
    </Dialog>
  );
}
