import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import type { TokenOut } from "./types";

/**
 * Access token lives in memory only. The refresh token is an httpOnly, SameSite=Strict
 * cookie scoped to /api/v1/auth, so scripts can never read it.
 */
let accessToken: string | null = null;
let onSessionChange: ((t: TokenOut | null) => void) | null = null;
let refreshing: Promise<TokenOut | null> | null = null;

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";

export const api = axios.create({ baseURL: API_BASE, withCredentials: true, timeout: 30_000 });

// Non-secret hint so a first-time visitor doesn't trigger a pointless refresh call.
const HINT = "dop_session";
function setHint(on: boolean) {
  try {
    if (on) localStorage.setItem(HINT, "1");
    else localStorage.removeItem(HINT);
  } catch {
    /* storage unavailable */
  }
}
export function hasSessionHint(): boolean {
  try {
    return localStorage.getItem(HINT) === "1";
  } catch {
    return true;
  }
}

export function setAccessToken(token: string | null) {
  accessToken = token;
  setHint(!!token);
}
export function getAccessToken() {
  return accessToken;
}
export function subscribeSession(fn: (t: TokenOut | null) => void) {
  onSessionChange = fn;
}

export async function refreshSession(): Promise<TokenOut | null> {
  if (!refreshing) {
    refreshing = axios
      .post<TokenOut>(`${API_BASE}/auth/refresh`, null, { withCredentials: true })
      .then((r) => {
        setAccessToken(r.data.access_token);
        onSessionChange?.(r.data);
        return r.data;
      })
      .catch(() => {
        setAccessToken(null);
        onSessionChange?.(null);
        return null;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.set("Authorization", `Bearer ${accessToken}`);
  return config;
});

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    const isAuthCall = original?.url?.startsWith("/auth/");
    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      const session = await refreshSession();
      if (session) {
        original.headers.set("Authorization", `Bearer ${session.access_token}`);
        return api(original);
      }
    }
    return Promise.reject(error);
  },
);

/** Human-readable message from any API error. */
export function errorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | { error?: { message?: string }; detail?: string | { msg: string; loc?: string[] }[] }
      | undefined;
    if (data?.error?.message) return data.error.message;
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail.length) {
      return data.detail
        .map((d) => {
          const field = d.loc?.[d.loc.length - 1];
          const msg = d.msg.replace(/^Value error, /, "");
          return field && field !== "body" ? `${String(field).replace(/_/g, " ")}: ${msg}` : msg;
        })
        .join(". ");
    }
    if (err.response?.status === 413) return "That file is too large to upload.";
    if (err.response?.status === 429) return "Too many attempts. Please wait a minute and try again.";
    if (err.code === "ECONNABORTED") return "The request timed out. Please try again.";
    if (!err.response) return "Cannot reach the server. Check your connection.";
    return `Request failed (${err.response.status})`;
  }
  return err instanceof Error ? err.message : "Something went wrong";
}

/** Fetch a protected file as a blob URL (keeps the token out of URLs). */
export async function fetchBlobUrl(path: string): Promise<{ url: string; type: string }> {
  const r = await api.get(path, { responseType: "blob" });
  return { url: URL.createObjectURL(r.data as Blob), type: (r.data as Blob).type };
}
