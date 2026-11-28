import { useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import type { User } from "@/lib/types";

export function RequireAuth() {
  const token = useAuthStore((s) => s.accessToken);
  const setUser = useAuthStore((s) => s.setUser);
  const location = useLocation();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api.get<User>("/auth/me").then((r) => r.data),
    enabled: !!token,
    staleTime: 60_000,
  });
  useEffect(() => { if (me.data) setUser(me.data); }, [me.data, setUser]);
  if (!token) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (!me.data && me.isLoading) {
    return <div className="flex h-screen items-center justify-center text-sm text-muted-foreground">Loading…</div>;
  }
  return <Outlet />;
}
