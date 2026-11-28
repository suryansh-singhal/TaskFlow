import type { Task, TaskStatus } from "./types";
import { STATUSES } from "./types";

export type Columns = Record<string, Task[]>;

export const emptyColumns = (): Columns => Object.fromEntries(STATUSES.map((s) => [s.id, [] as Task[]]));

export interface MoveResult {
  columns: Columns;
  status: TaskStatus;
  before_id: string | null;
  after_id: string | null;
  changed: boolean;
}

/**
 * Pure helper behind drag-and-drop. Moves `taskId` to `index` of column `target`
 * and returns the new columns plus the neighbour ids the API needs for fractional
 * indexing (`before_id` = card above, `after_id` = card below).
 */
export function computeMove(columns: Columns, taskId: string, target: TaskStatus, index: number): MoveResult | null {
  let task: Task | undefined;
  let from: string | undefined;
  for (const [status, list] of Object.entries(columns)) {
    const found = list.find((t) => t.id === taskId);
    if (found) { task = found; from = status; break; }
  }
  if (!task || !from) return null;

  const next: Columns = Object.fromEntries(Object.entries(columns).map(([k, v]) => [k, v.filter((t) => t.id !== taskId)]));
  const dest = next[target] ?? [];
  const at = Math.max(0, Math.min(index, dest.length));
  const originalIndex = columns[from]!.findIndex((t) => t.id === taskId);
  dest.splice(at, 0, { ...task, status: target });
  next[target] = dest;

  return {
    columns: next,
    status: target,
    before_id: dest[at - 1]?.id ?? null,
    after_id: dest[at + 1]?.id ?? null,
    changed: from !== target || originalIndex !== at,
  };
}

export function applyFilters(columns: Columns, f: { q: string; assignee: string; priority: string; label: string }): Columns {
  const q = f.q.trim().toLowerCase();
  return Object.fromEntries(
    Object.entries(columns).map(([k, list]) => [
      k,
      list.filter(
        (t) =>
          (!q || t.title.toLowerCase().includes(q)) &&
          (!f.priority || t.priority === f.priority) &&
          (!f.assignee || (f.assignee === "none" ? !t.assignee : t.assignee?.id === f.assignee)) &&
          (!f.label || t.labels.some((l) => l.id === f.label)),
      ),
    ]),
  );
}
