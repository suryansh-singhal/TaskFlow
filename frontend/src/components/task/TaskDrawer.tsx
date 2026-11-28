import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, Paperclip, Plus, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Avatar, Skeleton } from "@/components/ui/misc";
import { useAttachments, useComments, useLabels, useMembers, useTask } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { cn, formatDate, timeAgo } from "@/lib/utils";
import { useAuthStore } from "@/store/auth";
import { PRIORITIES, STATUSES, type Priority, type TaskBrief, type TaskDetail, type TaskStatus } from "@/lib/types";

function Section({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section className="border-t px-5 py-4">
      <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">{title}</h3>{action}</div>
      {children}
    </section>
  );
}

export function TaskDrawer({
  taskId, workspaceId, projectKey, projectTasks, onClose,
}: { taskId: string; workspaceId: string; projectKey: string; projectTasks: TaskBrief[]; onClose: () => void }) {
  const qc = useQueryClient();
  const me = useAuthStore((s) => s.user);
  const task = useTask(taskId);
  const comments = useComments(taskId);
  const attachments = useAttachments(taskId);
  const members = useMembers(workspaceId);
  const labels = useLabels(workspaceId);
  const [title, setTitle] = useState("");
  const [desc, setDesc] = useState("");
  const [editingDesc, setEditingDesc] = useState(false);
  const [newSub, setNewSub] = useState("");
  const [comment, setComment] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (task.data) { setTitle(task.data.title); setDesc(task.data.description ?? ""); }
  }, [task.data?.id, task.data?.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !confirmDelete && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose, confirmDelete]);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["task", taskId] });
    qc.invalidateQueries({ queryKey: ["board"] });
    qc.invalidateQueries({ queryKey: ["project-tasks"] });
    qc.invalidateQueries({ queryKey: ["ws-tasks"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
    qc.invalidateQueries({ queryKey: ["projects"] });
  };
  const onError = (e: unknown) => toast.error(errorMessage(e));

  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch<TaskDetail>(`/tasks/${taskId}`, body),
    onSuccess: refresh, onError,
  });
  const move = useMutation({
    mutationFn: (status: TaskStatus) => api.post(`/tasks/${taskId}/move`, { status, before_id: null, after_id: null }),
    onSuccess: refresh, onError,
  });
  const del = useMutation({
    mutationFn: () => api.delete(`/tasks/${taskId}`),
    onSuccess: () => { refresh(); toast.success("Task deleted"); onClose(); }, onError,
  });
  const addSub = useMutation({
    mutationFn: (t: string) => api.post(`/tasks/${taskId}/subtasks`, { title: t }),
    onSuccess: () => { setNewSub(""); refresh(); }, onError,
  });
  const toggleSub = useMutation({
    mutationFn: ({ id, is_done }: { id: string; is_done: boolean }) => api.patch(`/tasks/${taskId}/subtasks/${id}`, { is_done }),
    onSuccess: refresh, onError,
  });
  const delSub = useMutation({ mutationFn: (id: string) => api.delete(`/tasks/${taskId}/subtasks/${id}`), onSuccess: refresh, onError });
  const addDep = useMutation({
    mutationFn: (id: string) => api.post(`/tasks/${taskId}/dependencies`, { depends_on_id: id }),
    onSuccess: refresh, onError,
  });
  const delDep = useMutation({ mutationFn: (id: string) => api.delete(`/tasks/${taskId}/dependencies/${id}`), onSuccess: refresh, onError });
  const addComment = useMutation({
    mutationFn: (body: string) => api.post(`/tasks/${taskId}/comments`, { body }),
    onSuccess: () => { setComment(""); qc.invalidateQueries({ queryKey: ["comments", taskId] }); refresh(); }, onError,
  });
  const delComment = useMutation({
    mutationFn: (id: string) => api.delete(`/tasks/${taskId}/comments/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["comments", taskId] }); refresh(); }, onError,
  });
  const upload = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return api.post(`/tasks/${taskId}/attachments`, fd);
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["attachments", taskId] }); toast.success("File uploaded"); }, onError,
  });
  const delAtt = useMutation({
    mutationFn: (id: string) => api.delete(`/tasks/${taskId}/attachments/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attachments", taskId] }), onError,
  });

  const download = async (id: string, filename: string) => {
    try {
      const res = await api.get(`/tasks/${taskId}/attachments/${id}/download`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url; a.download = filename; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { onError(e); }
  };

  const t = task.data;
  const depCandidates = projectTasks.filter(
    (p) => p.id !== taskId && !t?.blocked_by.some((b) => b.id === p.id),
  );

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/40" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside role="dialog" aria-label="Task details" className="flex h-full w-full max-w-2xl flex-col overflow-y-auto border-l bg-card shadow-2xl">
        {!t ? (
          <div className="space-y-3 p-5"><Skeleton className="h-8 w-2/3" /><Skeleton className="h-24" /><Skeleton className="h-40" /></div>
        ) : (
          <>
            <header className="flex items-start gap-3 px-5 py-4">
              <div className="min-w-0 flex-1">
                <p className="mb-1 font-mono text-xs text-muted-foreground">{projectKey}-{t.number}</p>
                <input
                  aria-label="Task title"
                  className="w-full rounded bg-transparent text-xl font-semibold focus:outline-none focus:ring-2 focus:ring-ring"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  onBlur={() => title.trim() && title !== t.title && patch.mutate({ title: title.trim() })}
                  onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                />
              </div>
              <Button variant="ghost" size="icon" aria-label="Delete task" onClick={() => setConfirmDelete(true)}><Trash2 className="h-4 w-4" /></Button>
              <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}><X className="h-4 w-4" /></Button>
            </header>

            <div className="grid grid-cols-2 gap-3 px-5 pb-4">
              <Field label="Status">
                <Select value={t.status} onChange={(e) => move.mutate(e.target.value as TaskStatus)}>
                  {STATUSES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </Select>
              </Field>
              <Field label="Priority">
                <Select value={t.priority} onChange={(e) => patch.mutate({ priority: e.target.value as Priority })}>
                  {PRIORITIES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </Select>
              </Field>
              <Field label="Assignee">
                <Select value={t.assignee?.id ?? ""} onChange={(e) => patch.mutate({ assignee_id: e.target.value || null })}>
                  <option value="">Unassigned</option>
                  {members.data?.map((m) => <option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}
                </Select>
              </Field>
              <Field label="Due date">
                <Input type="date" value={t.due_date ?? ""} onChange={(e) => patch.mutate({ due_date: e.target.value || null })} />
              </Field>
            </div>
            {t.is_blocked && (
              <p className="mx-5 mb-3 rounded-md bg-amber-500/10 px-3 py-2 text-sm text-amber-600 dark:text-amber-400">
                Blocked: this task depends on unfinished work and can't be moved to Done yet.
              </p>
            )}

            <Section title="Labels">
              <div className="flex flex-wrap gap-1.5">
                {labels.data?.map((l) => {
                  const on = t.labels.some((x) => x.id === l.id);
                  return (
                    <button
                      key={l.id} aria-pressed={on}
                      className={cn("rounded px-2 py-0.5 text-xs font-medium transition-opacity", on ? "text-white" : "opacity-40 hover:opacity-70")}
                      style={{ background: l.color, color: on ? undefined : "#fff" }}
                      onClick={() => patch.mutate({ label_ids: on ? t.labels.filter((x) => x.id !== l.id).map((x) => x.id) : [...t.labels.map((x) => x.id), l.id] })}
                    >{l.name}</button>
                  );
                })}
                {!labels.data?.length && <p className="text-sm text-muted-foreground">No labels in this workspace.</p>}
              </div>
            </Section>

            <Section
              title="Description"
              action={<Button variant="ghost" size="sm" onClick={() => {
                if (editingDesc && desc !== (t.description ?? "")) patch.mutate({ description: desc || null });
                setEditingDesc(!editingDesc);
              }}>{editingDesc ? "Save" : "Edit"}</Button>}
            >
              {editingDesc ? (
                <Textarea aria-label="Description" className="min-h-[140px] font-mono text-xs" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Supports **Markdown**" />
              ) : t.description ? (
                <div className="markdown text-sm"><ReactMarkdown skipHtml>{t.description}</ReactMarkdown></div>
              ) : <p className="text-sm text-muted-foreground">No description.</p>}
            </Section>

            <Section title={`Checklist ${t.subtasks.length ? `(${t.subtasks.filter((s) => s.is_done).length}/${t.subtasks.length})` : ""}`}>
              <ul className="space-y-1">
                {t.subtasks.map((s) => (
                  <li key={s.id} className="group flex items-center gap-2 text-sm">
                    <input type="checkbox" aria-label={s.title} checked={s.is_done} onChange={(e) => toggleSub.mutate({ id: s.id, is_done: e.target.checked })} className="h-4 w-4 accent-[hsl(var(--primary))]" />
                    <span className={cn("flex-1", s.is_done && "text-muted-foreground line-through")}>{s.title}</span>
                    <button aria-label={`Delete ${s.title}`} className="opacity-0 group-hover:opacity-100" onClick={() => delSub.mutate(s.id)}><X className="h-3.5 w-3.5" /></button>
                  </li>
                ))}
              </ul>
              <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newSub.trim()) addSub.mutate(newSub.trim()); }}>
                <Input aria-label="New checklist item" placeholder="Add an item…" value={newSub} onChange={(e) => setNewSub(e.target.value)} />
                <Button type="submit" variant="outline" size="icon" aria-label="Add item"><Plus className="h-4 w-4" /></Button>
              </form>
            </Section>

            <Section title="Dependencies">
              {t.blocked_by.length > 0 && <p className="mb-1 text-xs text-muted-foreground">Blocked by</p>}
              <ul className="space-y-1">
                {t.blocked_by.map((b) => (
                  <li key={b.id} className="flex items-center gap-2 text-sm">
                    <span className="font-mono text-xs text-muted-foreground">{projectKey}-{b.number}</span>
                    <span className={cn("flex-1 truncate", b.status === "done" && "line-through text-muted-foreground")}>{b.title}</span>
                    <button aria-label={`Remove dependency ${b.title}`} onClick={() => delDep.mutate(b.id)}><X className="h-3.5 w-3.5" /></button>
                  </li>
                ))}
              </ul>
              {t.blocking.length > 0 && <p className="mb-1 mt-2 text-xs text-muted-foreground">Blocking</p>}
              <ul className="space-y-1">
                {t.blocking.map((b) => (
                  <li key={b.id} className="text-sm"><span className="font-mono text-xs text-muted-foreground">{projectKey}-{b.number}</span> {b.title}</li>
                ))}
              </ul>
              <Select aria-label="Add dependency" className="mt-2" value="" onChange={(e) => e.target.value && addDep.mutate(e.target.value)}>
                <option value="">+ Add “blocked by” task…</option>
                {depCandidates.map((p) => <option key={p.id} value={p.id}>{projectKey}-{p.number} {p.title}</option>)}
              </Select>
            </Section>

            <Section
              title={`Attachments (${attachments.data?.length ?? 0})`}
              action={<>
                <input ref={fileRef} type="file" hidden accept="image/png,image/jpeg,image/gif,application/pdf,text/plain"
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
                <Button variant="ghost" size="sm" onClick={() => fileRef.current?.click()} disabled={upload.isPending}><Paperclip className="h-4 w-4" /> Upload</Button>
              </>}
            >
              <ul className="space-y-1">
                {attachments.data?.map((a) => (
                  <li key={a.id} className="flex items-center gap-2 text-sm">
                    <span className="flex-1 truncate">{a.filename}</span>
                    <span className="text-xs text-muted-foreground">{(a.size_bytes / 1024).toFixed(1)} KB</span>
                    <button aria-label={`Download ${a.filename}`} onClick={() => download(a.id, a.filename)}><Download className="h-4 w-4" /></button>
                    <button aria-label={`Delete ${a.filename}`} onClick={() => delAtt.mutate(a.id)}><Trash2 className="h-4 w-4" /></button>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-xs text-muted-foreground">PNG, JPEG, GIF, PDF or text · max 5 MB</p>
            </Section>

            <Section title={`Comments (${comments.data?.length ?? 0})`}>
              <ul className="space-y-3">
                {comments.data?.map((c) => (
                  <li key={c.id} className={cn("flex gap-2", c.parent_id && "ml-8")}>
                    <Avatar user={c.author} size={26} />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs"><b>{c.author.full_name}</b> <span className="text-muted-foreground">{timeAgo(c.created_at)}</span></p>
                      <p className="whitespace-pre-wrap break-words text-sm">{c.body}</p>
                      <div className="mt-0.5 flex gap-3 text-xs text-muted-foreground">
                        {c.author.id === me?.id && <button className="hover:text-destructive" onClick={() => delComment.mutate(c.id)}>Delete</button>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
              <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); if (comment.trim()) addComment.mutate(comment.trim()); }}>
                <Textarea aria-label="Write a comment" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Write a comment… use @name (email prefix) to mention a teammate" />
                <div className="flex justify-end"><Button type="submit" size="sm" disabled={!comment.trim() || addComment.isPending}>Comment</Button></div>
              </form>
            </Section>

            <footer className="mt-auto border-t px-5 py-3 text-xs text-muted-foreground">
              Created {formatDate(t.created_at)} by {t.reporter.full_name} · Updated {timeAgo(t.updated_at)}
            </footer>
          </>
        )}
      </aside>
      <ConfirmDialog
        open={confirmDelete} onClose={() => setConfirmDelete(false)} loading={del.isPending}
        title="Delete this task?" description="This permanently removes the task, its comments and attachments." onConfirm={() => del.mutate()}
      />
    </div>
  );
}
