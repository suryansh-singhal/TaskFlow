import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, Mail, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Avatar, Badge, Card, PageHeader, Skeleton } from "@/components/ui/misc";
import { useInvitations, useMembers } from "@/hooks/queries";
import { useCurrentWorkspace } from "@/hooks/useWorkspace";
import { api, errorMessage } from "@/lib/api";
import { emailError } from "@/lib/validation";
import { formatDate, label } from "@/lib/utils";
import { useAuthStore } from "@/store/auth";
import type { Invitation, Member, WorkspaceRole } from "@/lib/types";

export default function MembersPage() {
  const { workspace, canManage, isOwner } = useCurrentWorkspace();
  const me = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const members = useMembers(workspace?.id);
  const invites = useInvitations(workspace?.id, canManage);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<WorkspaceRole>("member");
  const [lastLink, setLastLink] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const wsId = workspace?.id;

  const invite = useMutation({
    mutationFn: () => api.post<Invitation>(`/workspaces/${wsId}/invitations`, { email: email.trim(), role }).then((r) => r.data),
    onSuccess: (inv) => {
      setLastLink(inv.invite_link ?? null); setEmail("");
      qc.invalidateQueries({ queryKey: ["invitations", wsId] });
      toast.success("Invitation sent");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api.delete(`/workspaces/${wsId}/invitations/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["invitations", wsId] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const changeRole = useMutation({
    mutationFn: (v: { id: string; role: WorkspaceRole }) => api.patch(`/workspaces/${wsId}/members/${v.id}`, { role: v.role }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["members", wsId] }); toast.success("Role updated"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`/workspaces/${wsId}/members/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["members", wsId] }); setRemoving(null); toast.success("Member removed"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const pending = invites.data?.filter((i) => !i.accepted_at) ?? [];

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader title="Members" subtitle={`People in ${workspace?.name}`} />
      {canManage && (
        <Card className="p-4">
          <h2 className="mb-3 font-semibold">Invite someone</h2>
          <form className="flex flex-wrap items-end gap-3" noValidate onSubmit={(e) => { e.preventDefault(); if (!emailError(email)) invite.mutate(); }}>
            <div className="min-w-[220px] flex-1"><Field label="Email" error={email ? emailError(email) : undefined}><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="teammate@company.com" /></Field></div>
            <div className="w-36"><Field label="Role"><Select value={role} onChange={(e) => setRole(e.target.value as WorkspaceRole)}><option value="member">Member</option><option value="admin">Admin</option></Select></Field></div>
            <Button type="submit" disabled={invite.isPending || !!emailError(email)}><Mail className="h-4 w-4" /> Send invite</Button>
          </form>
          {lastLink && (
            <div className="mt-3 flex items-center gap-2 rounded-md bg-muted p-2 text-xs">
              <code className="flex-1 truncate">{lastLink}</code>
              <Button size="sm" variant="outline" onClick={() => { navigator.clipboard?.writeText(lastLink); toast.success("Link copied"); }}><Copy className="h-3.5 w-3.5" /> Copy</Button>
            </div>
          )}
          {pending.length > 0 && (
            <div className="mt-4">
              <h3 className="mb-1 text-sm font-medium">Pending invitations</h3>
              <ul className="divide-y text-sm">
                {pending.map((i) => (
                  <li key={i.id} className="flex items-center gap-3 py-2">
                    <span className="flex-1">{i.email}</span><Badge>{label(i.role)}</Badge>
                    <span className="text-xs text-muted-foreground">expires {formatDate(i.expires_at)}</span>
                    <button aria-label={`Revoke invitation for ${i.email}`} className="text-muted-foreground hover:text-destructive" onClick={() => revoke.mutate(i.id)}><Trash2 className="h-4 w-4" /></button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      )}
      <Card>
        {members.isLoading ? <Skeleton className="h-40" /> : (
          <ul className="divide-y">
            {members.data?.map((m) => (
              <li key={m.id} className="flex items-center gap-3 px-4 py-3">
                <Avatar user={m.user} size={34} />
                <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{m.user.full_name}{m.user.id === me?.id && <span className="ml-2 text-xs text-muted-foreground">(you)</span>}</p><p className="truncate text-xs text-muted-foreground">{m.user.email}</p></div>
                {isOwner && m.role !== "owner" ? (
                  <Select aria-label={`Role for ${m.user.full_name}`} className="w-28" value={m.role} onChange={(e) => changeRole.mutate({ id: m.id, role: e.target.value as WorkspaceRole })}>
                    <option value="admin">Admin</option><option value="member">Member</option>
                  </Select>
                ) : <Badge>{label(m.role)}</Badge>}
                {canManage && m.role !== "owner" && (
                  <button aria-label={`Remove ${m.user.full_name}`} className="text-muted-foreground hover:text-destructive" onClick={() => setRemoving(m)}><Trash2 className="h-4 w-4" /></button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      <ConfirmDialog open={!!removing} onClose={() => setRemoving(null)} loading={remove.isPending} confirmLabel="Remove" title={`Remove ${removing?.user.full_name}?`} description="They will lose access to this workspace and its projects." onConfirm={() => removing && remove.mutate(removing.id)} />
    </div>
  );
}
