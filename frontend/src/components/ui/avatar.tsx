import * as React from "react";
import { getInitials } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export function Avatar({
  src,
  name,
  className,
}: {
  src?: string | null;
  name?: string | null;
  className?: string;
}) {
  const [failed, setFailed] = React.useState(false);

  if (src && !failed) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt={name || "User avatar"}
        onError={() => setFailed(true)}
        className={cn(
          "h-9 w-9 rounded-full border border-border object-cover",
          className
        )}
      />
    );
  }

  return (
    <div
      aria-label={name || "Avatar"}
      className={cn(
        "flex h-9 w-9 items-center justify-center rounded-full border border-border bg-primary/10 text-xs font-semibold text-primary",
        className
      )}
    >
      {getInitials(name)}
    </div>
  );
}
