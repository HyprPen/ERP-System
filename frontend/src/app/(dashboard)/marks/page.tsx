import React, { Suspense } from "react";
import { MarksManager } from "@/components/marks/marks-manager";
import { Skeleton } from "@/components/ui/skeleton";

export default function MarksPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <MarksManager />
    </Suspense>
  );
}
