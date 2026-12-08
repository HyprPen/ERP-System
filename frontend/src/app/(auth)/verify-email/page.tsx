"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { GraduationCap } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function VerifyEmailInner() {
  const searchParams = useSearchParams();
  const initialToken = searchParams.get("token") || "";
  const [token, setToken] = useState(initialToken);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const verify = useCallback(async (tok: string) => {
    if (!tok || tok.trim().length < 10) {
      setError("Please enter a valid verification token.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await apiFetch<{ message: string }>("/auth/verify-email", {
        method: "POST",
        body: { token: tok.trim() },
        skipAuthRefresh: true,
      });
      setSuccess(res.data.message || "Email verified successfully.");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Verification failed. The token may be invalid or expired.");
      }
    } finally {
      setSubmitting(false);
    }
  }, []);

  useEffect(() => {
    if (initialToken && initialToken.length >= 10) {
      setToken(initialToken);
      void verify(initialToken);
    }
  }, [initialToken, verify]);

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle className="text-xl">Verify Email Address</CardTitle>
        <CardDescription>
          Confirm your account email using the verification token sent to your inbox.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && <Alert variant="destructive">{error}</Alert>}
        {success && (
          <Alert variant="success" title="Email verified">
            {success}{" "}
            <Link href="/login" className="font-semibold underline">
              Proceed to Sign In
            </Link>
          </Alert>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void verify(token);
          }}
          className="space-y-3"
        >
          <div className="space-y-1.5">
            <Label htmlFor="verify_token">Verification Token</Label>
            <Input
              id="verify_token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste verification token"
            />
          </div>
          <Button type="submit" className="w-full" loading={submitting}>
            Verify Email
          </Button>
        </form>
      </CardContent>
      <CardFooter className="justify-center border-t border-border pt-4 text-xs">
        <Link href="/login" className="font-medium text-primary hover:underline">
          Back to Sign In
        </Link>
      </CardFooter>
    </Card>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-muted/30 px-4 py-10">
      <div className="mb-6 flex items-center gap-2.5">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
          <GraduationCap className="h-5 w-5" />
        </div>
        <span className="text-lg font-bold tracking-tight">CampusCore</span>
      </div>
      <Suspense
        fallback={
          <div className="text-sm text-muted-foreground">
            Verifying token...
          </div>
        }
      >
        <VerifyEmailInner />
      </Suspense>
    </div>
  );
}
