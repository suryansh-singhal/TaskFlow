import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/input";
import { Card, PageHeader } from "@/components/ui/misc";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { api, errorMessage } from "@/lib/api";
import { passwordError } from "@/lib/validation";
import { useAuthStore } from "@/store/auth";
import { useUIStore } from "@/store/ui";
import type { User } from "@/lib/types";

const COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"];

export default function SettingsPage() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const setWs = useUIStore((s) => s.setWorkspaceId);
  const { workspace, canManage, isOwner } = useCurrentWorkspace();
  const [profile, setProfile] = useState({ full_name: "", job_title: "", avatar_color: COLORS[0]! });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [wsForm, setWsForm] = useState({ name: "", description: "" });
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => { if (user) setProfile({ full_name: user.full_name, job_title: user.job_title ?? "", avatar_color: user.avatar_color }); }, [user]);
  useEffect(() => { if (workspace) setWsForm({ name: workspace.name, description: workspace.description ?? "" }); }, [workspace]);

  const saveProfile = useMutation({
    mutationFn: () => api.patch<User>("/auth/me", { ...profile, job_title: profile.job_title || null }).then((r) => r.data),
    onSuccess: (u) => { setUser(u); qc.invalidateQueries({ queryKey: ["me"] }); qc.invalidateQueries({ queryKey: ["members"] }); toast.success("Profile updated"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const changePw = useMutation({
    mutationFn: () => api.post("/auth/change-password", pw),
    onSuccess: () => { setPw({ current_password: "", new_password: "" }); toast.success("Password changed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const saveWs = useMutation({
    mutationFn: () => api.patch(`/workspaces/${workspace!.id}`, { name: wsForm.name.trim(), description: wsForm.description || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["workspaces"] }); toast.success("Workspace updated"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const delWs = useMutation({
    mutationFn: () => api.delete(`/workspaces/${workspace!.id}`),
    onSuccess: () => { setWs(null); qc.invalidateQueries(); toast.success("Workspace deleted"); nav("/"); },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader title="Settings" />
      <Card className="p-5">
        <h2 className="mb-4 font-semibold">Profile</h2>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (profile.full_name.trim()) saveProfile.mutate(); }}>
          <Field label="Full name"><Input value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} /></Field>
          <Field label="Job title"><Input value={profile.job_title} onChange={(e) => setProfile({ ...profile, job_title: e.target.value })} /></Field>
          <div>
            <span className="text-sm font-medium">Avatar colour</span>
            <div className="mt-1.5 flex gap-2">
              {COLORS.map((c) => (
                <button type="button" key={c} aria-label={`Colour ${c}`} aria-pressed={profile.avatar_color === c}
                  className="h-7 w-7 rounded-full ring-offset-2 ring-offset-card aria-pressed:ring-2 aria-pressed:ring-foreground" style={{ background: c }}
                  onClick={() => setProfile({ ...profile, avatar_color: c })} />
              ))}
            </div>
          </div>
          <Button type="submit" disabled={saveProfile.isPending}>Save profile</Button>
        </form>
      </Card>
      <Card className="p-5">
        <h2 className="mb-4 font-semibold">Change password</h2>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (!passwordError(pw.new_password) && pw.current_password) changePw.mutate(); }}>
          <Field label="Current password"><Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
          <Field label="New password" error={pw.new_password ? passwordError(pw.new_password) : undefined}><Input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
          <Button type="submit" disabled={changePw.isPending || !pw.current_password || !!passwordError(pw.new_password)}>Update password</Button>
        </form>
      </Card>
      {workspace && canManage && (
        <Card className="p-5">
          <h2 className="mb-4 font-semibold">Workspace</h2>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (wsForm.name.trim().length >= 2) saveWs.mutate(); }}>
            <Field label="Name"><Input value={wsForm.name} onChange={(e) => setWsForm({ ...wsForm, name: e.target.value })} /></Field>
            <Field label="Description"><Textarea value={wsForm.description} onChange={(e) => setWsForm({ ...wsForm, description: e.target.value })} /></Field>
            <Button type="submit" disabled={saveWs.isPending || wsForm.name.trim().length < 2}>Save workspace</Button>
          </form>
          {isOwner && (
            <div className="mt-6 border-t pt-4">
              <h3 className="text-sm font-semibold text-destructive">Danger zone</h3>
              <p className="mb-2 text-sm text-muted-foreground">Deleting a workspace permanently removes all of its projects and tasks.</p>
              <Button variant="destructive" onClick={() => setConfirmDelete(true)}>Delete workspace</Button>
            </div>
          )}
        </Card>
      )}
      <ConfirmDialog open={confirmDelete} onClose={() => setConfirmDelete(false)} loading={delWs.isPending} title={`Delete “${workspace?.name}”?`} description="This cannot be undone." onConfirm={() => delWs.mutate()} />
    </div>
  );
}
