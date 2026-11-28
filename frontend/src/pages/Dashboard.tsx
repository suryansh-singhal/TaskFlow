import { Link } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend,
} from "recharts";
import { AlertTriangle, CheckCircle2, Clock, FolderKanban, ListTodo } from "lucide-react";
import { Card, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { useActivity, useDashboard } from "@/hooks/queries";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { label, timeAgo } from "@/lib/utils";

const PRIORITY_COLORS: Record<string, string> = { low: "#94a3b8", medium: "#38bdf8", high: "#f59e0b", critical: "#ef4444" };
const axis = { fontSize: 12, fill: "hsl(var(--muted-foreground))" };
const tooltipStyle = { background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 8, fontSize: 12 };

function Stat({ icon, title, value, tone }: { icon: React.ReactNode; title: string; value: number; tone?: string }) {
  return (
    <Card className="flex items-center gap-4 p-4">
      <div className={`flex h-10 w-10 items-center justify-center rounded-lg bg-muted ${tone ?? "text-primary"}`}>{icon}</div>
      <div>
        <p className="text-2xl font-semibold leading-none">{value}</p>
        <p className="mt-1 text-xs text-muted-foreground">{title}</p>
      </div>
    </Card>
  );
}

export default function DashboardPage() {
  const { workspace } = useCurrentWorkspace();
  const d = useDashboard(workspace?.id);
  const activity = useActivity(workspace?.id);

  if (d.isLoading || !d.data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-48" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-20" />)}</div>
        <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-72" /><Skeleton className="h-72" /></div>
      </div>
    );
  }
  const data = d.data;
  const priority = data.by_priority.map((b) => ({ name: label(b.key), key: b.key, value: b.count }));
  const velocity = data.completed_last_7_days.map((b) => ({ day: b.key.slice(5), done: b.count }));

  return (
    <div>
      <PageHeader title="Dashboard" subtitle={`Overview of ${workspace?.name}`} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat icon={<FolderKanban className="h-5 w-5" />} title="Projects" value={data.total_projects} />
        <Stat icon={<ListTodo className="h-5 w-5" />} title="Total tasks" value={data.total_tasks} />
        <Stat icon={<CheckCircle2 className="h-5 w-5" />} title="Completed" value={data.completed_tasks} tone="text-emerald-500" />
        <Stat icon={<Clock className="h-5 w-5" />} title="Pending" value={data.pending_tasks} tone="text-sky-500" />
        <Stat icon={<AlertTriangle className="h-5 w-5" />} title="Overdue" value={data.overdue_tasks} tone="text-red-500" />
      </div>

      {data.total_tasks === 0 ? (
        <div className="mt-6"><EmptyState title="No tasks yet" description="Create a project and add tasks to see analytics here." action={<Link className="text-primary hover:underline" to="/projects">Go to projects</Link>} /></div>
      ) : (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <Card className="p-4">
            <h2 className="mb-3 font-semibold">Tasks by priority</h2>
            <div className="h-64">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={priority} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2}>
                    {priority.map((p) => <Cell key={p.key} fill={PRIORITY_COLORS[p.key] ?? "#6366f1"} />)}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-4">
            <h2 className="mb-3 font-semibold">Completed in the last 7 days</h2>
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={velocity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="day" tick={axis} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} tick={axis} tickLine={false} axisLine={false} width={28} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "hsl(var(--muted))" }} />
                  <Bar dataKey="done" name="Completed" fill="#6366f1" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-4">
            <h2 className="mb-3 font-semibold">Team productivity</h2>
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={data.team.map((t) => ({ name: t.full_name.split(" ")[0], Assigned: t.assigned, Completed: t.completed }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="name" tick={axis} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} tick={axis} tickLine={false} axisLine={false} width={28} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "hsl(var(--muted))" }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Assigned" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Completed" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-4">
            <h2 className="mb-3 font-semibold">Project progress</h2>
            <div className="space-y-4">
              {data.project_progress.map((p) => (
                <Link key={p.project_id} to={`/projects/${p.project_id}`} className="block">
                  <div className="mb-1 flex justify-between text-sm">
                    <span><span className="font-mono text-xs text-muted-foreground">{p.key}</span> {p.name}</span>
                    <span className="text-muted-foreground">{p.done}/{p.total} · {p.percent}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={p.percent} aria-valuemin={0} aria-valuemax={100}>
                    <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${p.percent}%` }} />
                  </div>
                </Link>
              ))}
              {!data.project_progress.length && <p className="text-sm text-muted-foreground">No projects yet.</p>}
            </div>
          </Card>
        </div>
      )}

      <Card className="mt-4 p-4">
        <h2 className="mb-3 font-semibold">Recent activity</h2>
        {activity.data?.items.length ? (
          <ul className="divide-y">
            {activity.data.items.slice(0, 8).map((a) => (
              <li key={a.id} className="flex justify-between gap-3 py-2 text-sm">
                <span>{a.summary}</span><span className="shrink-0 text-xs text-muted-foreground">{timeAgo(a.created_at)}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted-foreground">No activity yet.</p>}
      </Card>
    </div>
  );
}
