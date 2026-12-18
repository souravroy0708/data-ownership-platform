import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, hasSessionHint, refreshSession, setAccessToken, subscribeSession } from "@/api/client";
import type { TokenOut, User } from "@/api/types";

interface AuthState {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (data: RegisterData) => Promise<User>;
  logout: () => Promise<void>;
  setUser: (u: User) => void;
}

export interface RegisterData {
  email: string;
  password: string;
  display_name: string;
  organisation?: string | null;
  as_owner: boolean;
  as_requester: boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const qc = useQueryClient();

  const applySession = useCallback((t: TokenOut | null) => {
    setAccessToken(t?.access_token ?? null);
    setUser(t?.user ?? null);
  }, []);

  useEffect(() => {
    subscribeSession(applySession);
    if (hasSessionHint()) refreshSession().finally(() => setReady(true));
    else setReady(true);
  }, [applySession]);

  // Refresh the short-lived access token shortly before it expires.
  useEffect(() => {
    if (!user) return;
    const id = window.setInterval(() => void refreshSession(), 12 * 60 * 1000);
    return () => window.clearInterval(id);
  }, [user]);

  const login = useCallback(
    async (email: string, password: string) => {
      const { data } = await api.post<TokenOut>("/auth/login", { email, password });
      applySession(data);
      return data.user;
    },
    [applySession],
  );

  const register = useCallback(
    async (payload: RegisterData) => {
      const { data } = await api.post<TokenOut>("/auth/register", payload);
      applySession(data);
      return data.user;
    },
    [applySession],
  );

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      applySession(null);
      qc.clear();
    }
  }, [applySession, qc]);

  const value = useMemo(
    () => ({ user, ready, login, register, logout, setUser }),
    [user, ready, login, register, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function homeFor(user: User): string {
  if (user.is_owner) return "/vault";
  if (user.is_requester) return "/search";
  if (user.is_admin) return "/admin";
  return "/profile";
}
