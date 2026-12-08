"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { apiFetch } from "./api-client";
import type { CurrentUser, LoginResponse, ThemePreference } from "./types";

interface AuthContextValue {
  user: CurrentUser | null;
  loading: boolean;
  resolvedTheme: "light" | "dark";
  themePreference: ThemePreference;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<CurrentUser | null>;
  setThemePreference: (theme: ThemePreference, persistToProfile?: boolean) => Promise<void>;
  hasPermission: (perm: string) => boolean;
  hasAnyPermission: (...perms: string[]) => boolean;
  hasRole: (role: string) => boolean;
  isSuperAdmin: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const THEME_STORAGE_KEY = "campuscore_theme";

function applyThemeToDom(pref: ThemePreference): "light" | "dark" {
  if (typeof window === "undefined") return "light";
  const prefersDark =
    window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  const effective: "light" | "dark" =
    pref === "system" ? (prefersDark ? "dark" : "light") : pref;
  const root = document.documentElement;
  if (effective === "dark") {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }
  return effective;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [themePreference, setThemePreferenceState] =
    useState<ThemePreference>("system");
  const [resolvedTheme, setResolvedTheme] = useState<"light" | "dark">("light");

  const syncTheme = useCallback((pref: ThemePreference) => {
    setThemePreferenceState(pref);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, pref);
      } catch {
        // ignore storage restrictions
      }
    }
    setResolvedTheme(applyThemeToDom(pref));
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY) as ThemePreference | null;
    if (stored === "light" || stored === "dark" || stored === "system") {
      syncTheme(stored);
    } else {
      syncTheme("system");
    }

    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => {
      setThemePreferenceState((curr) => {
        if (curr === "system") {
          setResolvedTheme(applyThemeToDom("system"));
        }
        return curr;
      });
    };
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, [syncTheme]);

  const refreshUser = useCallback(async (): Promise<CurrentUser | null> => {
    try {
      const res = await apiFetch<CurrentUser>("/auth/me");
      setUser(res.data);
      if (res.data?.preferred_theme) {
        syncTheme(res.data.preferred_theme);
      }
      return res.data;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, [syncTheme]);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string): Promise<CurrentUser> => {
      const res = await apiFetch<LoginResponse>("/auth/login", {
        method: "POST",
        body: { email, password },
        skipAuthRefresh: true,
      });
      setUser(res.data.user);
      if (res.data.user?.preferred_theme) {
        syncTheme(res.data.user.preferred_theme);
      }
      setLoading(false);
      return res.data.user;
    },
    [syncTheme]
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/auth/logout", { method: "POST", skipAuthRefresh: true });
    } catch {
      // ignore logout error
    } finally {
      setUser(null);
    }
  }, []);

  const setThemePreference = useCallback(
    async (theme: ThemePreference, persistToProfile = true) => {
      syncTheme(theme);
      if (persistToProfile && user) {
        try {
          const res = await apiFetch<CurrentUser>("/auth/profile", {
            method: "PATCH",
            body: { preferred_theme: theme },
          });
          setUser(res.data);
        } catch {
          // theme already applied locally; silent fallback if offline
        }
      }
    },
    [syncTheme, user]
  );

  const permissionSet = useMemo(
    () => new Set(user?.permissions ?? []),
    [user?.permissions]
  );
  const roleSet = useMemo(() => new Set(user?.roles ?? []), [user?.roles]);
  const isSuperAdmin = roleSet.has("Super Administrator");

  const hasPermission = useCallback(
    (perm: string) => isSuperAdmin || permissionSet.has(perm),
    [isSuperAdmin, permissionSet]
  );

  const hasAnyPermission = useCallback(
    (...perms: string[]) =>
      isSuperAdmin || perms.some((perm) => permissionSet.has(perm)),
    [isSuperAdmin, permissionSet]
  );

  const hasRole = useCallback(
    (role: string) => roleSet.has(role),
    [roleSet]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      resolvedTheme,
      themePreference,
      login,
      logout,
      refreshUser,
      setThemePreference,
      hasPermission,
      hasAnyPermission,
      hasRole,
      isSuperAdmin,
    }),
    [
      user,
      loading,
      resolvedTheme,
      themePreference,
      login,
      logout,
      refreshUser,
      setThemePreference,
      hasPermission,
      hasAnyPermission,
      hasRole,
      isSuperAdmin,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
