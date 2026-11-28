import { describe, expect, it } from "vitest";
import { applyFilters, computeMove, emptyColumns } from "./board";
import type { Task } from "./types";

const mk = (id: string, status: Task["status"], over: Partial<Task> = {}): Task => ({
  id, workspace_id: "w", project_id: "p", number: 1, title: `Task ${id}`, description: null, status,
  priority: "medium", due_date: null, position: 0, assignee: null,
  reporter: { id: "u", full_name: "U", email: "u@x.io", avatar_color: "#000000" }, labels: [],
  subtasks_total: 0, subtasks_done: 0, comment_count: 0, is_blocked: false, completed_at: null,
  created_at: "", updated_at: "", ...over,
});

const board = () => ({
  ...emptyColumns(),
  todo: [mk("a", "todo"), mk("b", "todo"), mk("c", "todo")],
  done: [mk("d", "done")],
});

describe("computeMove", () => {
  it("moves across columns between two neighbours", () => {
    const r = computeMove(board(), "a", "done", 0)!;
    expect(r.status).toBe("done");
    expect(r.before_id).toBeNull();
    expect(r.after_id).toBe("d");
    expect(r.columns.todo!.map((t) => t.id)).toEqual(["b", "c"]);
    expect(r.columns.done![0]!.status).toBe("done");
  });

  it("appends to the bottom of a column", () => {
    const r = computeMove(board(), "a", "done", 5)!;
    expect(r.before_id).toBe("d");
    expect(r.after_id).toBeNull();
  });

  it("reorders downward inside a column", () => {
    const r = computeMove(board(), "a", "todo", 2)!; // after c
    expect(r.columns.todo!.map((t) => t.id)).toEqual(["b", "c", "a"]);
    expect(r.before_id).toBe("c");
    expect(r.after_id).toBeNull();
    expect(r.changed).toBe(true);
  });

  it("reorders upward inside a column", () => {
    const r = computeMove(board(), "c", "todo", 0)!;
    expect(r.columns.todo!.map((t) => t.id)).toEqual(["c", "a", "b"]);
    expect(r.before_id).toBeNull();
    expect(r.after_id).toBe("a");
  });

  it("reports no change when dropped where it was", () => {
    expect(computeMove(board(), "b", "todo", 1)!.changed).toBe(false);
  });

  it("returns null for an unknown task and never mutates its input", () => {
    const b = board();
    expect(computeMove(b, "zzz", "todo", 0)).toBeNull();
    computeMove(b, "a", "done", 0);
    expect(b.todo).toHaveLength(3);
  });
});

describe("applyFilters", () => {
  it("filters by text, priority and assignee", () => {
    const cols = {
      ...emptyColumns(),
      todo: [mk("a", "todo", { title: "Fix login", priority: "high" }), mk("b", "todo", { title: "Docs" })],
    };
    expect(applyFilters(cols, { q: "login", assignee: "", priority: "", label: "" }).todo).toHaveLength(1);
    expect(applyFilters(cols, { q: "", assignee: "", priority: "high", label: "" }).todo![0]!.id).toBe("a");
    expect(applyFilters(cols, { q: "", assignee: "none", priority: "", label: "" }).todo).toHaveLength(2);
  });
});
