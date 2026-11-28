import { ArrowDown, ArrowUp } from "lucide-react";
import { Avatar, PriorityBadge } from "@/components/ui/misc";
import { cn, formatDate, isOverdue, label } from "@/lib/utils";
import type { Task } from "@/lib/types";

export function TaskTable({
  tasks, keyOf, onOpen, sort, order, onSort,
}: {
  tasks: Task[]; keyOf: (t: Task) => string; onOpen: (t: Task) => void;
  sort?: string; order?: string; onSort?: (field: string) => void;
}) {
  const Th = ({ field, children, className }: { field?: string; children: React.ReactNode; className?: string }) => (
    <th scope="col" className={cn("px-3 py-2 text-left text-xs font-medium uppercase text-muted-foreground", className)}>
      {field && onSort ? (
        <button className="inline-flex items-center gap-1 hover:text-foreground" onClick={() => onSort(field)}>
          {children}{sort === field && (order === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
        </button>
      ) : children}
    </th>
  );
  return (
    <div className="overflow-x-auto rounded-lg border bg-card">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/50">
          <tr><Th>Key</Th><Th field="title">Title</Th><Th>Status</Th><Th field="priority">Priority</Th><Th>Assignee</Th><Th field="due_date">Due</Th></tr>
        </thead>
        <tbody className="divide-y">
          {tasks.map((t) => (
            <tr key={t.id} className="cursor-pointer hover:bg-muted/40" onClick={() => onOpen(t)} data-testid="task-row">
              <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-muted-foreground">{keyOf(t)}</td>
              <td className="px-3 py-2 font-medium">{t.title}</td>
              <td className="whitespace-nowrap px-3 py-2">{label(t.status)}</td>
              <td className="px-3 py-2"><PriorityBadge priority={t.priority} /></td>
              <td className="px-3 py-2">{t.assignee ? <span className="flex items-center gap-2"><Avatar user={t.assignee} size={20} />{t.assignee.full_name}</span> : <span className="text-muted-foreground">—</span>}</td>
              <td className={cn("whitespace-nowrap px-3 py-2", isOverdue(t.due_date, t.status) && "font-medium text-red-500")}>{formatDate(t.due_date)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
