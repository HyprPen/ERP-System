"use client";

import React from "react";
import { X, CheckCircle2, AlertCircle, AlertTriangle, Info } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";

export function Toaster() {
  const { toasts, dismiss } = useToast();
  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
    >
      {toasts.map((item) => {
        const variant = item.variant || "default";
        const Icon =
          variant === "success"
            ? CheckCircle2
            : variant === "destructive"
            ? AlertCircle
            : variant === "warning"
            ? AlertTriangle
            : Info;
        return (
          <div
            key={item.id}
            className={cn(
              "flex items-start gap-3 rounded-lg border p-3.5 shadow-lg backdrop-blur-sm",
              variant === "destructive"
                ? "border-rose-500/40 bg-card text-rose-600 dark:text-rose-300"
                : variant === "success"
                ? "border-emerald-500/40 bg-card text-emerald-700 dark:text-emerald-300"
                : variant === "warning"
                ? "border-amber-500/40 bg-card text-amber-700 dark:text-amber-300"
                : "border-border bg-card text-card-foreground"
            )}
          >
            <Icon className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="flex-1 text-sm">
              <p className="font-medium text-foreground">{item.title}</p>
              {item.description && (
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {item.description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-muted-foreground hover:text-foreground"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
