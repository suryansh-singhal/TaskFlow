import type { ReactNode } from "react";
import { Inbox } from "lucide-react";
import { cn, initials } from "@/lib/utils";
import type { Priority, UserBrief } from "@/lib/types";

export const Skeleton = ({ className }: { className?: string }) => (
  <div className={cn("animate-pulse rounded-md bg-muted", className)} />
);

export function Avatar({ user, size = 28 }: { user: Pick<UserBrief, "full_name" | "avatar_color">; size?: number }) {
  return (
    <span
      title={user.full_name}
      className="inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-white ring-2 ring-card"
      style={{ width: size, height: size, background: user.avatar_color, fontSize: size * 0.4 }}
    >
      {initials(user.full_name)}
    </span>
  );
}

export function Badge({ children, className, style }: { children: ReactNode; className?: string; style?: React.CSSProperties }) {
  return (
    <span style={style} className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium", className)}>
      {children}
    </span>
  );
}

const PRIORITY_STYLES: Record<Priority, string> = {
  low: "border-slate-300 text-slate-600 dark:text-slate-400",
  medium: "border-sky-400 text-sky-600 dark:text-sky-400",
  high: "border-amber-400 text-amber-600 dark:text-amber-400",
  critical: "border-red-400 bg-red-500/10 text-red-600 dark:text-red-400",
};
export const PriorityBadge = ({ priority }: { priority: Priority }) => (
  <Badge className={PRIORITY_STYLES[priority]}>{priority[0]!.toUpperCase() + priority.slice(1)}</Badge>
);

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("rounded-lg border bg-card shadow-sm", className)}>{children}</div>;
}

export function EmptyState({ title, description, action, icon }: { title: string; description?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center">
      <div className="mb-3 text-muted-foreground">{icon ?? <Inbox className="h-9 w-9" />}</div>
      <h3 className="font-semibold">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
