import { useMemo, useState } from "react";
import {
  closestCorners, DndContext, DragOverlay, KeyboardSensor, PointerSensor, useDroppable, useSensor, useSensors,
  type DragEndEvent, type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Plus } from "lucide-react";
import { computeMove, type Columns } from "@/lib/board";
import { cn } from "@/lib/utils";
import { STATUSES, type Task, type TaskStatus } from "@/lib/types";
import { TaskCard } from "./TaskCard";

function SortableCard({ task, projectKey, onOpen }: { task: Task; projectKey: string; onOpen: (id: string) => void }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: task.id, data: { status: task.status } });
  return (
    <div
      ref={setNodeRef} {...attributes} {...listeners}
      style={{ transform: CSS.Transform.toString(transform), transition, opacity: isDragging ? 0.35 : 1 }}
    >
      <TaskCard task={task} projectKey={projectKey} onOpen={() => onOpen(task.id)} />
    </div>
  );
}

function Column({
  status, label, tasks, projectKey, onOpen, onAdd, canEdit,
}: { status: TaskStatus; label: string; tasks: Task[]; projectKey: string; onOpen: (id: string) => void; onAdd: (s: TaskStatus) => void; canEdit: boolean }) {
  const { setNodeRef, isOver } = useDroppable({ id: `col:${status}`, data: { status } });
  return (
    <section aria-label={label} data-testid={`column-${status}`} className="flex min-w-[15rem] flex-1 flex-col rounded-lg bg-muted/60">
      <header className="flex items-center justify-between px-3 py-2.5">
        <h3 className="text-sm font-semibold">{label} <span className="ml-1 font-normal text-muted-foreground">{tasks.length}</span></h3>
        {canEdit && (
          <button aria-label={`Add task to ${label}`} className="rounded p-1 text-muted-foreground hover:bg-card hover:text-foreground" onClick={() => onAdd(status)}>
            <Plus className="h-4 w-4" />
          </button>
        )}
      </header>
      <div ref={setNodeRef} className={cn("flex min-h-[120px] flex-1 flex-col gap-2 rounded-b-lg px-2 pb-2 transition-colors", isOver && "bg-accent/60")}>
        <SortableContext items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
          {tasks.map((t) => <SortableCard key={t.id} task={t} projectKey={projectKey} onOpen={onOpen} />)}
        </SortableContext>
        {tasks.length === 0 && <p className="py-6 text-center text-xs text-muted-foreground">No tasks</p>}
      </div>
    </section>
  );
}

export function KanbanBoard({
  columns, projectKey, canEdit, onOpen, onAdd, onMove, disabledDrag,
}: {
  columns: Columns; projectKey: string; canEdit: boolean; disabledDrag?: boolean;
  onOpen: (id: string) => void; onAdd: (s: TaskStatus) => void;
  onMove: (taskId: string, status: TaskStatus, before: string | null, after: string | null, next: Columns) => void;
}) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const [activeId, setActiveId] = useState<string | null>(null);
  const active = useMemo(() => Object.values(columns).flat().find((t) => t.id === activeId), [columns, activeId]);

  const onDragStart = (e: DragStartEvent) => setActiveId(String(e.active.id));
  const onDragEnd = (e: DragEndEvent) => {
    setActiveId(null);
    const { active: a, over } = e;
    if (!over || !canEdit || disabledDrag) return;
    const overId = String(over.id);
    let target: TaskStatus;
    let index: number;
    if (overId.startsWith("col:")) {
      target = overId.slice(4) as TaskStatus;
      index = (columns[target] ?? []).filter((t) => t.id !== a.id).length; // dropped on empty space → bottom
    } else {
      const overTask = Object.values(columns).flat().find((t) => t.id === overId);
      if (!overTask) return;
      target = overTask.status;
      // Insert before the hovered card (also correct for downward moves, since the dragged card is removed first).
      index = Math.max(0, (columns[target] ?? []).findIndex((t) => t.id === overId));
    }
    const res = computeMove(columns, String(a.id), target, index);
    if (res?.changed) onMove(String(a.id), res.status, res.before_id, res.after_id, res.columns);
  };

  return (
    <DndContext sensors={sensors} collisionDetection={closestCorners} onDragStart={onDragStart} onDragEnd={onDragEnd} onDragCancel={() => setActiveId(null)}>
      <div className="flex gap-3 overflow-x-auto pb-4">
        {STATUSES.map((s) => (
          <Column key={s.id} status={s.id} label={s.label} tasks={columns[s.id] ?? []} projectKey={projectKey} onOpen={onOpen} onAdd={onAdd} canEdit={canEdit} />
        ))}
      </div>
      <DragOverlay>{active ? <TaskCard task={active} projectKey={projectKey} dragging /> : null}</DragOverlay>
    </DndContext>
  );
}
