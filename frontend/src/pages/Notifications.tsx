import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AtSign, Bell, CalendarClock, MessageSquare, UserCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { useNotifications } from "@/hooks/queries";
import { api } from "@/lib/api";
import { cn, timeAgo } from "@/lib/utils";
import type { Notification } from "@/lib/types";

const ICONS: Record<string, React.ReactNode> = {
  assignment: <UserCheck className="h-4 w-4" />, mention: <AtSign className="h-4 w-4" />,
  comment: <MessageSquare className="h-4 w-4" />, deadline: <CalendarClock className="h-4 w-4" />,
};

export default function NotificationsPage() {
  const q = useNotifications();
  const qc = useQueryClient();
  const nav = useNavigate();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread-count"] }); };
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: refresh });
  const read = useMutation({ mutationFn: (id: string) => api.post(`/notifications/${id}/read`), onSuccess: refresh });

  const open = (n: Notification) => {
    if (!n.is_read) read.mutate(n.id);
    if (n.project_id) nav(`/projects/${n.project_id}${n.task_id ? `?task=${n.task_id}` : ""}`);
  };
  const unread = q.data?.items.filter((n) => !n.is_read).length ?? 0;

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Notifications" subtitle={unread ? `${unread} unread` : "You're all caught up"} actions={<Button variant="outline" size="sm" disabled={!unread} onClick={() => readAll.mutate()}>Mark all as read</Button>} />
      {q.isLoading ? <Skeleton className="h-64" /> : !q.data?.items.length ? (
        <EmptyState icon={<Bell className="h-9 w-9" />} title="No notifications" description="Assignments, mentions, comments and deadlines will appear here." />
      ) : (
        <Card className="divide-y">
          {q.data.items.map((n) => (
            <button key={n.id} onClick={() => open(n)} className={cn("flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-muted/50", !n.is_read && "bg-accent/40")}>
              <span className="mt-0.5 rounded-full bg-muted p-1.5 text-primary">{ICONS[n.type] ?? <Bell className="h-4 w-4" />}</span>
              <span className="min-w-0 flex-1">
                <span className={cn("block text-sm", !n.is_read && "font-medium")}>{n.title}</span>
                {n.body && <span className="block truncate text-xs text-muted-foreground">{n.body}</span>}
              </span>
              <span className="shrink-0 text-xs text-muted-foreground">{timeAgo(n.created_at)}</span>
            </button>
          ))}
        </Card>
      )}
    </div>
  );
}
