import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bell, CheckSquare, FolderKanban, LayoutDashboard, LogOut, Menu, Moon, Plus, Search, Settings, Sun, Users,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Avatar, Skeleton } from "@/components/ui/misc";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { useRealtimeBridge } from "@/hooks/useRealtime";
import { useSearch, useUnreadCount } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/store/auth";
import { useUIStore } from "@/store/ui";
import type { Workspace } from "@/lib/types";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/my-tasks", label: "My tasks", icon: CheckSquare },
  { to: "/projects", label: "Projects", icon: FolderKanban },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/members", label: "Members", icon: Users },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function CreateWorkspaceDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const setWs = useUIStore((s) => s.setWorkspaceId);
  const [name, setName] = useState("");
  const m = useMutation({
    mutationFn: () => api.post<Workspace>("/workspaces", { name: name.trim() }).then((r) => r.data),
    onSuccess: (w) => {
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      setWs(w.id);
      setName("");
      toast.success(`Workspace “${w.name}” created`);
      onClose();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Dialog open={open} onClose={onClose} title="Create workspace" description="A workspace groups projects and members.">
      <form
        className="space-y-4"
        onSubmit={(e) => { e.preventDefault(); if (name.trim().length >= 2) m.mutate(); }}
      >
        <Field label="Workspace name" error={name && name.trim().length < 2 ? "At least 2 characters" : undefined}>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Engineering" required />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={m.isPending || name.trim().length < 2}>Create</Button>
        </div>
      </form>
    </Dialog>
  );
}

function GlobalSearch({ workspaceId }: { workspaceId?: string }) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { const t = setTimeout(() => setDebounced(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const res = useSearch(workspaceId, debounced);
  const go = (to: string) => { setOpen(false); setQ(""); nav(to); };
  const empty = res.data && !res.data.tasks.length && !res.data.projects.length && !res.data.members.length;
  return (
    <div ref={box} className="relative w-full max-w-md">
      <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
      <Input
        aria-label="Global search"
        className="pl-9"
        placeholder="Search tasks, projects, people…"
        value={q}
        onFocus={() => setOpen(true)}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }}
      />
      {open && debounced.length >= 2 && (
        <div className="absolute z-40 mt-1 max-h-96 w-full overflow-y-auto rounded-lg border bg-card p-1 shadow-lg">
          {res.isLoading && <p className="p-3 text-sm text-muted-foreground">Searching…</p>}
          {empty && <p className="p-3 text-sm text-muted-foreground">No results for “{debounced}”</p>}
          {res.data?.projects.length ? <p className="px-2 pt-2 text-xs font-medium uppercase text-muted-foreground">Projects</p> : null}
          {res.data?.projects.map((p) => (
            <button key={p.id} className="block w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted" onClick={() => go(`/projects/${p.id}`)}>
              <span className="font-mono text-xs text-muted-foreground">{p.key}</span> {p.name}
            </button>
          ))}
          {res.data?.tasks.length ? <p className="px-2 pt-2 text-xs font-medium uppercase text-muted-foreground">Tasks</p> : null}
          {res.data?.tasks.map((t) => (
            <button key={t.id} className="block w-full truncate rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted" onClick={() => go(`/projects/${t.project_id}?task=${t.id}`)}>
              {t.title}
            </button>
          ))}
          {res.data?.members.length ? <p className="px-2 pt-2 text-xs font-medium uppercase text-muted-foreground">People</p> : null}
          {res.data?.members.map((m) => (
            <div key={m.id} className="flex items-center gap-2 px-2 py-1.5 text-sm"><Avatar user={m} size={20} />{m.full_name}</div>
          ))}
        </div>
      )}
    </div>
  );
}

export function AppShell() {
  useRealtimeBridge();
  const { workspace, workspaces, isLoading } = useCurrentWorkspace();
  const { theme, toggleTheme, setWorkspaceId, sidebarOpen, setSidebarOpen } = useUIStore();
  const user = useAuthStore((s) => s.user);
  const unread = useUnreadCount();
  const nav = useNavigate();
  const loc = useLocation();
  const qc = useQueryClient();
  const [creating, setCreating] = useState(false);

  useEffect(() => { setSidebarOpen(false); }, [loc.pathname, setSidebarOpen]);

  const logout = async () => {
    const { refreshToken, logoutLocal } = useAuthStore.getState();
    try { await api.post("/auth/logout", { refresh_token: refreshToken }); } catch { /* token may already be invalid */ }
    logoutLocal();
    qc.clear();
    nav("/login");
  };

  const sidebar = (
    <aside className={cn(
      "fixed inset-y-0 left-0 z-30 flex w-60 flex-col border-r bg-card transition-transform md:translate-x-0",
      sidebarOpen ? "translate-x-0" : "-translate-x-full",
    )}>
      <div className="flex h-14 items-center gap-2 border-b px-4">
        <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary text-sm font-bold text-primary-foreground">T</div>
        <span className="font-semibold tracking-tight">TaskFlow</span>
      </div>
      <div className="space-y-1 border-b p-3">
        <p className="px-1 text-xs font-medium uppercase text-muted-foreground">Workspace</p>
        {isLoading ? <Skeleton className="h-9" /> : (
          <Select aria-label="Switch workspace" value={workspace?.id ?? ""} onChange={(e) => setWorkspaceId(e.target.value)}>
            {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </Select>
        )}
        <Button variant="ghost" size="sm" className="w-full justify-start" onClick={() => setCreating(true)}>
          <Plus className="h-4 w-4" /> New workspace
        </Button>
      </div>
      <nav className="flex-1 space-y-0.5 p-3">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to} to={to} end={end}
            className={({ isActive }) => cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
              isActive && "bg-accent text-primary hover:bg-accent hover:text-primary",
            )}
          >
            <Icon className="h-4 w-4" />
            <span className="flex-1">{label}</span>
            {to === "/notifications" && !!unread.data?.count && (
              <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">{unread.data.count}</span>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="flex items-center gap-2 border-t p-3">
        {user && <Avatar user={user} size={32} />}
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{user?.full_name}</p>
          <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
        </div>
        <Button variant="ghost" size="icon" aria-label="Log out" onClick={logout}><LogOut className="h-4 w-4" /></Button>
      </div>
    </aside>
  );

  return (
    <div className="min-h-screen">
      {sidebar}
      {sidebarOpen && <div className="fixed inset-0 z-20 bg-black/40 md:hidden" onClick={() => setSidebarOpen(false)} />}
      <div className="md:pl-60">
        <header className="sticky top-0 z-10 flex h-14 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur">
          <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu" onClick={() => setSidebarOpen(true)}>
            <Menu className="h-5 w-5" />
          </Button>
          <GlobalSearch workspaceId={workspace?.id} />
          <div className="ml-auto flex items-center gap-1">
            <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={toggleTheme}>
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
            <Button variant="ghost" size="icon" aria-label="Notifications" className="relative" onClick={() => nav("/notifications")}>
              <Bell className="h-4 w-4" />
              {!!unread.data?.count && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-destructive" />}
            </Button>
          </div>
        </header>
        <main className="mx-auto max-w-[1400px] p-4 md:p-6">
          {isLoading ? <Skeleton className="h-64" /> : workspace ? <Outlet /> : (
            <div className="mx-auto mt-16 max-w-md text-center">
              <h1 className="text-xl font-semibold">Welcome to TaskFlow</h1>
              <p className="mt-2 text-sm text-muted-foreground">Create your first workspace to start organising projects, or open an invitation link you received.</p>
              <Button className="mt-4" onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Create workspace</Button>
            </div>
          )}
        </main>
      </div>
      <CreateWorkspaceDialog open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}
