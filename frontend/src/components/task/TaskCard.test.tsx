import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ConfirmDialog } from "@/components/ui/dialog";
import { TaskCard } from "./TaskCard";
import type { Task } from "@/lib/types";

const task = {
  id: "1", workspace_id: "w", project_id: "p", number: 7, title: "Ship the release", description: null,
  status: "todo", priority: "critical", due_date: "2000-01-01", position: 1,
  assignee: { id: "u", full_name: "Alice Johnson", email: "a@x.io", avatar_color: "#6366f1" },
  reporter: { id: "u", full_name: "Alice Johnson", email: "a@x.io", avatar_color: "#6366f1" },
  labels: [{ id: "l", name: "bug", color: "#ef4444" }], subtasks_total: 4, subtasks_done: 1,
  comment_count: 2, is_blocked: true, completed_at: null, created_at: "", updated_at: "",
} as Task;

describe("TaskCard", () => {
  it("shows key, priority, labels, progress, overdue date and blocked state", () => {
    render(<TaskCard task={task} projectKey="WEB" />);
    expect(screen.getByText("WEB-7")).toBeInTheDocument();
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("bug")).toBeInTheDocument();
    expect(screen.getByText("1/4")).toBeInTheDocument();
    expect(screen.getByText("Blocked")).toBeInTheDocument();
    expect(screen.getByText(/2000/).className).toMatch(/text-red-500/);
  });

  it("opens on click and on Enter", async () => {
    const onOpen = vi.fn();
    render(<TaskCard task={task} projectKey="WEB" onOpen={onOpen} />);
    await userEvent.click(screen.getByRole("button"));
    screen.getByRole("button").focus();
    await userEvent.keyboard("{Enter}");
    expect(onOpen).toHaveBeenCalledTimes(2);
  });
});

describe("ConfirmDialog", () => {
  it("confirms, cancels and closes on Escape", async () => {
    const onConfirm = vi.fn(), onClose = vi.fn();
    render(<ConfirmDialog open onClose={onClose} onConfirm={onConfirm} title="Delete?" description="Really?" />);
    expect(screen.getByRole("dialog", { name: "Delete?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(onConfirm).toHaveBeenCalled();
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});
