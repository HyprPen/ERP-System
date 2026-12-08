import * as React from "react";
import type { BadgeTone } from "@/lib/formatters";
import { cn } from "@/lib/utils";

const toneStyles: Record<BadgeTone, string> = {
  default: "bg-primary/15 text-primary border-primary/20",
  secondary: "bg-secondary text-secondary-foreground border-border",
  success:
    "bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300",
  warning:
    "bg-amber-500/15 text-amber-700 border-amber-500/30 dark:text-amber-300",
  destructive:
    "bg-rose-500/15 text-rose-700 border-rose-500/30 dark:text-rose-300",
  outline: "bg-transparent text-foreground border-border",
};

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeTone;
}

export function Badge({
  className,
  variant = "default",
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        toneStyles[variant],
        className
      )}
      {...props}
    />
  );
}
