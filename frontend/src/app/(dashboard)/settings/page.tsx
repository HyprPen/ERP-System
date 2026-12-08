"use client";

import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { KeyRound, Palette } from "lucide-react";
import type { z } from "zod";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { ThemePreference } from "@/lib/types";
import { changePasswordSchema } from "@/lib/validators";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type PasswordValues = z.infer<typeof changePasswordSchema>;

export default function SettingsPage() {
  const { themePreference, setThemePreference } = useAuth();
  const { toast } = useToast();
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwSuccess, setPwSuccess] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PasswordValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: {
      current_password: "",
      new_password: "",
      confirm_password: "",
    },
  });

  const onChangePassword = async (values: PasswordValues) => {
    setPwError(null);
    setPwSuccess(null);
    try {
      const res = await apiFetch<{ message: string }>("/auth/password", {
        method: "POST",
        body: {
          current_password: values.current_password,
          new_password: values.new_password,
        },
      });
      setPwSuccess(res.data.message || "Password changed successfully.");
      toast({ title: "Password updated", variant: "success" });
      reset();
    } catch (err) {
      setPwError(
        err instanceof ApiError ? err.message : "Failed to update password."
      );
    }
  };

  const handleThemePick = async (pref: ThemePreference) => {
    await setThemePreference(pref, true);
    toast({ title: `Theme set to ${pref}`, variant: "success" });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Account Settings</h1>
        <p className="text-sm text-muted-foreground">
          Customize your interface theme preference and manage your account password.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Palette className="h-4 w-4 text-primary" />
              Appearance & Theme
            </CardTitle>
            <CardDescription>
              Theme preference is persisted locally and synced to your profile.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-3 gap-3">
            {(["light", "dark", "system"] as const).map((mode) => (
              <Button
                key={mode}
                variant={themePreference === mode ? "default" : "outline"}
                onClick={() => void handleThemePick(mode)}
                className="capitalize"
              >
                {mode}
              </Button>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" />
              Change Password
            </CardTitle>
            <CardDescription>
              Verify your current password to set a new password.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {pwError && (
              <Alert variant="destructive" className="mb-4">
                {pwError}
              </Alert>
            )}
            {pwSuccess && (
              <Alert variant="success" className="mb-4">
                {pwSuccess}
              </Alert>
            )}
            <form onSubmit={handleSubmit(onChangePassword)} className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="current_password">Current Password</Label>
                <Input
                  id="current_password"
                  type="password"
                  {...register("current_password")}
                />
                {errors.current_password && (
                  <p className="text-xs text-rose-600">
                    {errors.current_password.message}
                  </p>
                )}
              </div>
              <div className="space-y-1">
                <Label htmlFor="new_password">New Password</Label>
                <Input
                  id="new_password"
                  type="password"
                  {...register("new_password")}
                />
                {errors.new_password && (
                  <p className="text-xs text-rose-600">
                    {errors.new_password.message}
                  </p>
                )}
              </div>
              <div className="space-y-1">
                <Label htmlFor="confirm_password">Confirm New Password</Label>
                <Input
                  id="confirm_password"
                  type="password"
                  {...register("confirm_password")}
                />
                {errors.confirm_password && (
                  <p className="text-xs text-rose-600">
                    {errors.confirm_password.message}
                  </p>
                )}
              </div>
              <Button type="submit" loading={isSubmitting}>
                Update Password
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
