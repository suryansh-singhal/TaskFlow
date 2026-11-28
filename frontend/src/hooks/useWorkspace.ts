import { useEffect } from "react";
import { useWorkspaces } from "./queries";
import { useUIStore } from "@/store/ui";
import { useAuthStore } from "@/store/auth";
import type { WorkspaceRole } from "@/lib/types";

/** Resolves the active workspace: the stored choice if still valid, else the first one. */
export function useCurrentWorkspace() {
  const q = useWorkspaces();
  const { workspaceId, setWorkspaceId } = useUIStore();
  const list = q.data ?? [];
  const current = list.find((w) => w.id === workspaceId) ?? list[0];
  useEffect(() => {
    if (current && current.id !== workspaceId) setWorkspaceId(current.id);
  }, [current, workspaceId, setWorkspaceId]);
  const role: WorkspaceRole | null = current?.my_role ?? null;
  return {
    workspace: current,
    workspaces: list,
    isLoading: q.isLoading,
    role,
    canManage: role === "owner" || role === "admin",
    isOwner: role === "owner",
    userId: useAuthStore.getState().user?.id,
  };
}
