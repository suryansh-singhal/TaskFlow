import { useEffect, useRef } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useUIStore } from "@/store/ui";
import type { Workspace } from "@/lib/types";

export default function InvitePage() {
  const { token } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const setWs = useUIStore((s) => s.setWorkspaceId);
  const fired = useRef(false);
  const m = useMutation({
    mutationFn: () => api.post<Workspace>("/invitations/accept", { token }).then((r) => r.data),
    onSuccess: (w) => {
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      setWs(w.id);
      toast.success(`You joined ${w.name}`);
      nav("/", { replace: true });
    },
  });
  useEffect(() => {
    if (!fired.current) { fired.current = true; m.mutate(); }
  }, [m]);
  return (
    <div className="flex min-h-screen items-center justify-center p-4 text-center">
      {m.isError ? (
        <div>
          <h1 className="text-lg font-semibold">Couldn't accept invitation</h1>
          <p className="mt-1 text-sm text-muted-foreground">{errorMessage(m.error)}</p>
          <Link to="/" className="mt-4 inline-block text-primary hover:underline">Go to dashboard</Link>
        </div>
      ) : <p className="text-sm text-muted-foreground">Accepting invitation…</p>}
    </div>
  );
}
