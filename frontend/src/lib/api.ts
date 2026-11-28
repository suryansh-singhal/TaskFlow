import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import { useAuthStore } from "@/store/auth";
import type { TokenPair } from "./types";

export const api = axios.create({ baseURL: "/api/v1" });

/** Backend error envelope: { error: { code, message, details? } } */
export function errorMessage(err: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { error?: { message?: string; details?: unknown } } | undefined;
    const details = data?.error?.details;
    if (Array.isArray(details) && details.length) {
      const first = details[0] as { msg?: string; message?: string };
      const msg = first.message ?? first.msg;
      if (msg) return msg;
    }
    return data?.error?.message ?? (err.response ? fallback : "Network error — is the server running?");
  }
  return err instanceof Error ? err.message : fallback;
}

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Single-flight refresh: concurrent 401s share one refresh call (the backend rotates
// refresh tokens, so two parallel refreshes would invalidate each other).
let refreshing: Promise<string> | null = null;

async function refreshAccessToken(): Promise<string> {
  const { refreshToken, setTokens, logoutLocal } = useAuthStore.getState();
  if (!refreshToken) throw new Error("no refresh token");
  try {
    const { data } = await axios.post<TokenPair>("/api/v1/auth/refresh", { refresh_token: refreshToken });
    setTokens(data.access_token, data.refresh_token);
    return data.access_token;
  } catch (e) {
    logoutLocal();
    throw e;
  }
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const isAuthCall = original?.url?.startsWith("/auth/") && !original.url.startsWith("/auth/me");
    if (error.response?.status === 401 && original && !original._retry && !isAuthCall) {
      original._retry = true;
      try {
        refreshing ??= refreshAccessToken().finally(() => { refreshing = null; });
        const token = await refreshing;
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      } catch {
        return Promise.reject(error);
      }
    }
    return Promise.reject(error);
  },
);
