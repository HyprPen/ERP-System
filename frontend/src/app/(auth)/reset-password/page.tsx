"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { GraduationCap } from "lucide-react";
import type { z } from "zod";
import { apiFetch, ApiError } from "@/lib/api-client";
import { resetPasswordSchema } from "@/lib/validators";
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

type ResetValues = z.infer<typeof resetPasswordSchema>;

function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const initialToken = searchParams.get("token") || "";
  const [serverError, setServerError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<ResetValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: {
      token: initialToken,
      new_password: "",
      confirm_password: "",
    },
  });

  useEffect(() => {
    if (initialToken) {
      setValue("token", initialToken);
    }
  }, [initialToken, setValue]);

  const onSubmit = async (values: ResetValues) => {
    setServerError(null);
    setSuccessMsg(null);
    try {
      const res = await apiFetch<{ message: string }>("/auth/reset-password", {
        method: "POST",
        body: {
          token: values.token,
          new_password: values.new_password,
        },
        skipAuthRefresh: true,
      });
      setSuccessMsg(res.data.message || "Password has been reset successfully.");
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError("Unable to reset password. Token may be invalid or expired.");
      }
    }
  };

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle className="text-xl">Set New Password</CardTitle>
        <CardDescription>
          Enter the reset token from your email and choose a new password.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {serverError && (
          <Alert variant="destructive" className="mb-4">
            {serverError}
          </Alert>
        )}
        {successMsg && (
          <Alert variant="success" className="mb-4" title="Password updated">
            {successMsg}{" "}
            <Link href="/login" className="font-semibold underline">
              Sign in now
            </Link>
          </Alert>
        )}
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="token">Reset Token</Label>
            <Input
              id="token"
              placeholder="Paste password reset token"
              {...register("token")}
            />
            {errors.token && (
              <p className="text-xs text-rose-600">{errors.token.message}</p>
            )}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="new_password">New Password</Label>
            <Input
              id="new_password"
              type="password"
              placeholder="Minimum 8 characters"
              {...register("new_password")}
            />
            {errors.new_password && (
              <p className="text-xs text-rose-600">{errors.new_password.message}</p>
            )}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="confirm_password">Confirm New Password</Label>
            <Input
              id="confirm_password"
              type="password"
              placeholder="Re-enter password"
              {...register("confirm_password")}
            />
            {errors.confirm_password && (
              <p className="text-xs text-rose-600">
                {errors.confirm_password.message}
              </p>
            )}
          </div>
          <Button type="submit" className="w-full" loading={isSubmitting}>
            Reset Password
          </Button>
        </form>
      </CardContent>
      <CardFooter className="justify-center border-t border-border pt-4 text-xs">
        <Link href="/login" className="font-medium text-primary hover:underline">
          Return to Sign In
        </Link>
      </CardFooter>
    </Card>
  );
}

export default function ResetPasswordPage() {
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
          <div className="text-sm text-muted-foreground">Loading form...</div>
        }
      >
        <ResetPasswordForm />
      </Suspense>
    </div>
  );
}
