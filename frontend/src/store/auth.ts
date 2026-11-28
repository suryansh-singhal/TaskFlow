import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { User } from "@/lib/types";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  setTokens: (access: string, refresh: string) => void;
  setUser: (u: User | null) => void;
  logoutLocal: () => void;
}

// Tokens live in localStorage for simplicity; the README documents the XSS trade-off and
// the httpOnly-cookie alternative.
export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      setUser: (user) => set({ user }),
      logoutLocal: () => set({ accessToken: null, refreshToken: null, user: null }),
    }),
    { name: "taskflow-auth" },
  ),
);
