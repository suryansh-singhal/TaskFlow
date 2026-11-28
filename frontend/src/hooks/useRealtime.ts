import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { socket, type RealtimeEvent } from "@/lib/socket";
import { useAuthStore } from "@/store/auth";

/** Mounted once in the app shell: keeps the socket open and turns server events into cache invalidations. */
export function useRealtimeBridge() {
  const qc = useQueryClient();
  const token = useAuthStore((s) => s.accessToken);

  useEffect(() => {
    if (!token) return;
    socket.connect();
    const off = socket.on((e: RealtimeEvent) => {
      const d = (e.data ?? {}) as { project_id?: string; task_id?: string };
      if (e.type.startsWith("task.") || e.type.startsWith("comment.")) {
        if (d.project_id) {
          qc.invalidateQueries({ queryKey: ["board", d.project_id] });
          qc.invalidateQueries({ queryKey: ["project-tasks", d.project_id] });
          qc.invalidateQueries({ queryKey: ["project", d.project_id] });
        }
        if (d.task_id) {
          qc.invalidateQueries({ queryKey: ["task", d.task_id] });
          qc.invalidateQueries({ queryKey: ["comments", d.task_id] });
          qc.invalidateQueries({ queryKey: ["attachments", d.task_id] });
        }
        qc.invalidateQueries({ queryKey: ["ws-tasks"] });
        qc.invalidateQueries({ queryKey: ["dashboard"] });
        qc.invalidateQueries({ queryKey: ["activity"] });
      } else if (e.type === "notification.new") {
        qc.invalidateQueries({ queryKey: ["notifications"] });
        qc.invalidateQueries({ queryKey: ["unread-count"] });
        toast.info("You have a new notification");
      } else if (e.type === "socket.connected") {
        qc.invalidateQueries(); // catch up on anything missed while offline
      }
    });
    return () => { off(); };
  }, [token, qc]);

  useEffect(() => () => socket.disconnect(), []);
}
