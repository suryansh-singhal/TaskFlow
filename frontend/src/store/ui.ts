import { create } from "zustand";
import { persist } from "zustand/middleware";

type Theme = "light" | "dark";

interface UIState {
  theme: Theme;
  workspaceId: string | null;
  sidebarOpen: boolean;
  toggleTheme: () => void;
  setWorkspaceId: (id: string | null) => void;
  setSidebarOpen: (v: boolean) => void;
}

function applyTheme(t: Theme) {
  document.documentElement.classList.toggle("dark", t === "dark");
  try { localStorage.setItem("taskflow-theme", t); } catch { /* ignore */ }
}

const initialTheme = (): Theme =>
  typeof document !== "undefined" && document.documentElement.classList.contains("dark") ? "dark" : "light";

export const useUIStore = create<UIState>()(
  persist(
    (set, get) => ({
      theme: initialTheme(),
      workspaceId: null,
      sidebarOpen: false,
      toggleTheme: () => {
        const next: Theme = get().theme === "dark" ? "light" : "dark";
        applyTheme(next);
        set({ theme: next });
      },
      setWorkspaceId: (workspaceId) => set({ workspaceId }),
      setSidebarOpen: (sidebarOpen) => set({ sidebarOpen }),
    }),
    { name: "taskflow-ui", partialize: (s) => ({ workspaceId: s.workspaceId }) },
  ),
);
