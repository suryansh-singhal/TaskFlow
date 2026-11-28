import { AlertOctagon, CalendarDays, CheckSquare, MessageSquare } from "lucide-react";
import { Avatar, PriorityBadge } from "@/components/ui/misc";
import { cn, formatDate, isOverdue } from "@/lib/utils";
import type { Task } from "@/lib/types";

export function TaskCard({ task, projectKey, onOpen, dragging }: { task: Task; projectKey: string; onOpen?: () => void; dragging?: boolean }) {
  const overdue = isOverdue(task.due_date, task.status);
  return (
    <div
      role="button" tabIndex={0} data-testid="task-card"
      onClick={onOpen}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onOpen?.()}
      className={cn(
        "cursor-grab rounded-lg border bg-card p-3 text-left shadow-sm transition-shadow hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        dragging && "rotate-1 shadow-lg ring-2 ring-primary/40",
      )}
    >
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-muted-foreground">{projectKey}-{task.number}</span>
        <PriorityBadge priority={task.priority} />
      </div>
      <p className="text-sm font-medium leading-snug">{task.title}</p>
      {task.labels.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {task.labels.map((l) => (
            <span key={l.id} className="rounded px-1.5 py-0.5 text-[11px] font-medium text-white" style={{ background: l.color }}>{l.name}</span>
          ))}
        </div>
      )}
      <div className="mt-3 flex items-center gap-3 text-xs text-muted-foreground">
        {task.due_date && (
          <span className={cn("flex items-center gap-1", overdue && "font-medium text-red-500")}>
            <CalendarDays className="h-3.5 w-3.5" />{formatDate(task.due_date)}
          </span>
        )}
        {task.subtasks_total > 0 && <span className="flex items-center gap-1"><CheckSquare className="h-3.5 w-3.5" />{task.subtasks_done}/{task.subtasks_total}</span>}
        {task.comment_count > 0 && <span className="flex items-center gap-1"><MessageSquare className="h-3.5 w-3.5" />{task.comment_count}</span>}
        {task.is_blocked && <span className="flex items-center gap-1 text-amber-500" title="Blocked by an unfinished task"><AlertOctagon className="h-3.5 w-3.5" />Blocked</span>}
        {task.assignee && <span className="ml-auto"><Avatar user={task.assignee} size={22} /></span>}
      </div>
    </div>
  );
}
