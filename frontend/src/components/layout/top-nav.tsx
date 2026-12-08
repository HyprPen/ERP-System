"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  CheckCheck,
  ChevronRight,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  UserCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime } from "@/lib/formatters";
import type {
  GlobalSearchResponse,
  GlobalSearchResultItem,
  NotificationItem,
} from "@/lib/types";
import { useDebounce } from "@/hooks/use-debounce";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { BREADCRUMB_LABELS } from "./nav-config";

interface TopNavProps {
  onOpenMobileMenu: () => void;
}

const NON_ROUTABLE_BREADCRUMB_PATHS = new Set(["/admin"]);

export function TopNav({ onOpenMobileMenu }: TopNavProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, resolvedTheme, setThemePreference, logout, hasPermission } =
    useAuth();

  // Breadcrumbs
  const segments = pathname.split("/").filter(Boolean);
  const breadcrumbs = segments.map((seg, idx) => {
    const href = "/" + segments.slice(0, idx + 1).join("/");
    const label =
      BREADCRUMB_LABELS[seg] ||
      (seg.length > 16 ? `${seg.slice(0, 8)}...` : seg);
    const isLast = idx === segments.length - 1;
    const isLink = !isLast && !NON_ROUTABLE_BREADCRUMB_PATHS.has(href);
    return { href, label, isLast, isLink };
  });

  // Global search wired to GET /api/v1/search?q=...
  const [searchQuery, setSearchQuery] = useState("");
  const debouncedQuery = useDebounce(searchQuery, 250);
  const [searchResults, setSearchResults] = useState<GlobalSearchResultItem[]>(
    []
  );
  const [searchOpen, setSearchOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const searchBoxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onOutsideClick = (e: MouseEvent) => {
      if (
        searchBoxRef.current &&
        !searchBoxRef.current.contains(e.target as Node)
      ) {
        setSearchOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutsideClick);
    return () => document.removeEventListener("mousedown", onOutsideClick);
  }, []);

  useEffect(() => {
    const q = debouncedQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      setSearchError(null);
      return;
    }

    let cancelled = false;
    setSearching(true);
    setSearchError(null);

    apiFetch<GlobalSearchResultItem[] | GlobalSearchResponse>(
      "/search",
      { params: { q } }
    )
      .then((res) => {
        if (cancelled) return;
        const payload = res.data;
        const items = Array.isArray(payload)
          ? payload
          : Array.isArray(payload?.items)
          ? payload.items
          : Array.isArray(payload?.results)
          ? payload.results
          : [];
        setSearchResults(items);
        setSearchOpen(true);
      })
      .catch((err) => {
        if (cancelled) return;
        setSearchResults([]);
        setSearchError(err?.message || "Search unavailable");
      })
      .finally(() => {
        if (!cancelled) setSearching(false);
      });

    return () => {
      cancelled = true;
    };
  }, [debouncedQuery]);

  // Notifications popover wired to /api/v1/notifications
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifLoading, setNotifLoading] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);

  const canReadNotifications = hasPermission("notifications.read");

  const loadNotifications = useCallback(async () => {
    if (!canReadNotifications) return;
    setNotifLoading(true);
    try {
      const res = await apiFetch<NotificationItem[]>("/notifications", {
        params: { page: 1, page_size: 6 },
      });
      setNotifications(res.data || []);
      setUnreadCount(
        res.meta?.unread_count ??
          (res.data || []).filter((n) => !n.is_read).length
      );
    } catch {
      // silent fail if unreachable
    } finally {
      setNotifLoading(false);
    }
  }, [canReadNotifications]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  useEffect(() => {
    if (!notifOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [notifOpen]);

  const handleMarkRead = async (id: string) => {
    try {
      await apiFetch(`/notifications/${id}/read`, { method: "PATCH" });
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // ignore
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiFetch("/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch {
      // ignore
    }
  };

  const handleSignOut = async () => {
    await logout();
    router.replace("/login");
  };

  const toggleTheme = () => {
    const next = resolvedTheme === "dark" ? "light" : "dark";
    void setThemePreference(next, true);
  };

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-border bg-card/95 px-4 backdrop-blur-sm lg:px-6">
      {/* Left: Mobile menu + Breadcrumbs */}
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav aria-label="Breadcrumb" className="hidden items-center gap-1.5 text-sm sm:flex">
          {breadcrumbs.map((crumb) => (
            <React.Fragment key={crumb.href}>
              {crumb.isLast ? (
                <span className="truncate font-semibold text-foreground">
                  {crumb.label}
                </span>
              ) : crumb.isLink ? (
                <>
                  <Link
                    href={crumb.href}
                    className="truncate text-muted-foreground hover:text-foreground"
                  >
                    {crumb.label}
                  </Link>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                </>
              ) : (
                <>
                  <span className="truncate text-muted-foreground">
                    {crumb.label}
                  </span>
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                </>
              )}
            </React.Fragment>
          ))}
        </nav>
      </div>

      {/* Center/Right: Global Search + Notifications + Theme + User Menu */}
      <div className="flex flex-1 items-center justify-end gap-2 sm:gap-3">
        <div ref={searchBoxRef} className="relative w-full max-w-xs sm:max-w-sm">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            type="search"
            value={searchQuery}
            onFocus={() => {
              if (searchQuery.trim().length >= 2) setSearchOpen(true);
            }}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search students, courses, exams..."
            aria-label="Global search"
            className="h-8 pl-8 text-xs sm:text-sm"
          />

          {searchOpen && searchQuery.trim().length >= 2 && (
            <div className="absolute left-0 right-0 top-full z-50 mt-1.5 max-h-80 overflow-y-auto rounded-lg border border-border bg-popover p-1.5 shadow-xl">
              {searching ? (
                <p className="px-3 py-2 text-xs text-muted-foreground">
                  Searching...
                </p>
              ) : searchError ? (
                <p className="px-3 py-2 text-xs text-muted-foreground">
                  {searchError}
                </p>
              ) : searchResults.length === 0 ? (
                <p className="px-3 py-2 text-xs text-muted-foreground">
                  No matching records found.
                </p>
              ) : (
                <ul className="divide-y divide-border/60">
                  {searchResults.map((item) => (
                    <li key={`${item.type}-${item.id}`}>
                      <button
                        type="button"
                        onClick={() => {
                          setSearchOpen(false);
                          setSearchQuery("");
                          router.push(item.href);
                        }}
                        className="flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left hover:bg-accent"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">
                            {item.title}
                          </p>
                          {item.subtitle && (
                            <p className="truncate text-xs text-muted-foreground">
                              {item.subtitle}
                            </p>
                          )}
                        </div>
                        <Badge variant="outline" className="shrink-0 text-[10px] uppercase">
                          {item.type}
                        </Badge>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Theme toggle */}
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleTheme}
          aria-label={
            resolvedTheme === "dark"
              ? "Switch to light mode"
              : "Switch to dark mode"
          }
          title={
            resolvedTheme === "dark"
              ? "Switch to light mode"
              : "Switch to dark mode"
          }
        >
          {resolvedTheme === "dark" ? (
            <Sun className="h-4 w-4" />
          ) : (
            <Moon className="h-4 w-4" />
          )}
        </Button>

        {/* Notifications popover */}
        {canReadNotifications && (
          <div ref={notifRef} className="relative">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => {
                const next = !notifOpen;
                setNotifOpen(next);
                if (next) void loadNotifications();
              }}
              aria-label="Open notifications"
              className="relative"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-primary-foreground">
                  {unreadCount > 99 ? "99+" : unreadCount}
                </span>
              )}
            </Button>

            {notifOpen && (
              <div className="absolute right-0 top-full z-50 mt-2 w-80 rounded-xl border border-border bg-popover p-3 text-popover-foreground shadow-xl">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm font-semibold">Notifications</span>
                  {unreadCount > 0 && (
                    <button
                      type="button"
                      onClick={() => void handleMarkAllRead()}
                      className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                    >
                      <CheckCheck className="h-3.5 w-3.5" />
                      Mark all read
                    </button>
                  )}
                </div>

                {notifLoading ? (
                  <p className="py-4 text-center text-xs text-muted-foreground">
                    Loading notifications...
                  </p>
                ) : notifications.length === 0 ? (
                  <p className="py-4 text-center text-xs text-muted-foreground">
                    You are all caught up.
                  </p>
                ) : (
                  <div className="max-h-72 space-y-1.5 overflow-y-auto">
                    {notifications.map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-lg border p-2.5 text-xs ${
                          n.is_read
                            ? "border-border/60 bg-background/50"
                            : "border-primary/30 bg-primary/5"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="font-semibold text-foreground">
                            {n.title}
                          </p>
                          {!n.is_read && (
                            <button
                              type="button"
                              onClick={() => void handleMarkRead(n.id)}
                              className="shrink-0 text-[11px] font-medium text-primary hover:underline"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                        <p className="mt-0.5 text-muted-foreground">
                          {n.message}
                        </p>
                        <p className="mt-1 text-[10px] text-muted-foreground">
                          {formatDateTime(n.created_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}

                <div className="mt-2 border-t border-border pt-2 text-center">
                  <Link
                    href="/notifications"
                    onClick={() => setNotifOpen(false)}
                    className="text-xs font-medium text-primary hover:underline"
                  >
                    View all notifications
                  </Link>
                </div>
              </div>
            )}
          </div>
        )}

        {/* User profile menu */}
        <DropdownMenu
          trigger={
            <button
              type="button"
              aria-label="Open user menu"
              className="flex items-center gap-2 rounded-full p-0.5 hover:bg-accent"
            >
              <Avatar
                src={user?.avatar_file_id ? "/api/v1/auth/profile/avatar" : null}
                name={user?.full_name}
                className="h-8 w-8"
              />
            </button>
          }
        >
          <div className="px-2.5 py-2">
            <p className="truncate text-sm font-semibold text-foreground">
              {user?.full_name || "User"}
            </p>
            <p className="truncate text-xs text-muted-foreground">
              {user?.email}
            </p>
            {user?.roles && user.roles.length > 0 && (
              <Badge variant="secondary" className="mt-1.5 text-[10px]">
                {user.roles[0]}
              </Badge>
            )}
          </div>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => router.push("/profile")}>
            <UserCircle className="h-4 w-4" />
            Profile
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push("/settings")}>
            <Settings className="h-4 w-4" />
            Account Settings
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem
            onClick={() => void handleSignOut()}
            className="text-rose-600 dark:text-rose-400"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </DropdownMenuItem>
        </DropdownMenu>
      </div>
    </header>
  );
}
