"use client";

import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Camera, CheckCircle2, Shield } from "lucide-react";
import type { z } from "zod";
import { apiFetch, apiUpload, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { profileUpdateSchema } from "@/lib/validators";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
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
import { Select } from "@/components/ui/select";

type ProfileValues = z.infer<typeof profileUpdateSchema>;

export default function ProfilePage() {
  const { user, refreshUser, setThemePreference } = useAuth();
  const { toast } = useToast();
  const [serverError, setServerError] = useState<string | null>(null);
  const [avatarBust, setAvatarBust] = useState(0);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileUpdateSchema),
    values: {
      full_name: user?.full_name || "",
      phone: user?.phone || "",
      preferred_theme: user?.preferred_theme || "system",
    },
  });

  const onSubmit = async (values: ProfileValues) => {
    setServerError(null);
    try {
      await apiFetch("/auth/profile", {
        method: "PATCH",
        body: {
          full_name: values.full_name,
          phone: values.phone || null,
          preferred_theme: values.preferred_theme,
        },
      });
      await setThemePreference(values.preferred_theme, false);
      await refreshUser();
      toast({ title: "Profile updated", variant: "success" });
    } catch (err) {
      setServerError(
        err instanceof ApiError ? err.message : "Unable to update profile."
      );
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiUpload("/auth/profile/avatar", fd);
      setAvatarBust(Date.now());
      await refreshUser();
      toast({ title: "Avatar uploaded", variant: "success" });
    } catch (err) {
      toast({
        title: "Avatar upload failed",
        description: err instanceof ApiError ? err.message : "Upload error",
        variant: "destructive",
      });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">My Profile</h1>
        <p className="text-sm text-muted-foreground">
          Manage your personal contact information, profile avatar, and inspect assigned permissions.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Personal Details</CardTitle>
            <CardDescription>
              Updates apply immediately to your CampusCore identity profile.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="flex flex-wrap items-center gap-4">
              <Avatar
                src={
                  user?.avatar_file_id
                    ? `/api/v1/auth/profile/avatar?v=${avatarBust}`
                    : null
                }
                name={user?.full_name}
                className="h-20 w-20 text-xl"
              />
              <div className="space-y-1">
                <p className="font-semibold">{user?.full_name}</p>
                <p className="text-xs text-muted-foreground">{user?.email}</p>
                <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-primary hover:underline">
                  <Camera className="h-3.5 w-3.5" />
                  Change Avatar (.png, .jpg, .webp)
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.webp"
                    onChange={handleAvatarUpload}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            {serverError && <Alert variant="destructive">{serverError}</Alert>}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="full_name">Full Name</Label>
                  <Input id="full_name" {...register("full_name")} />
                  {errors.full_name && (
                    <p className="text-xs text-rose-600">
                      {errors.full_name.message}
                    </p>
                  )}
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="phone">Phone</Label>
                  <Input id="phone" {...register("phone")} />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Email (read-only)</Label>
                  <Input disabled value={user?.email || ""} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="preferred_theme">Preferred Theme</Label>
                  <Select id="preferred_theme" {...register("preferred_theme")}>
                    <option value="system">System Default</option>
                    <option value="light">Light Mode</option>
                    <option value="dark">Dark Mode</option>
                  </Select>
                </div>
              </div>

              <Button type="submit" loading={isSubmitting}>
                Save Profile
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-primary" />
              Roles & Permissions
            </CardTitle>
            <CardDescription>
              Server-enforced RBAC scopes active for this session.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase text-muted-foreground">
                Active Roles
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(user?.roles || []).map((r) => (
                  <Badge key={r} variant="default">
                    {r}
                  </Badge>
                ))}
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <CheckCircle2
                className={`h-4 w-4 ${
                  user?.email_verified
                    ? "text-emerald-600"
                    : "text-amber-600"
                }`}
              />
              <span>
                Email Verification:{" "}
                <strong>{user?.email_verified ? "Verified" : "Pending"}</strong>
              </span>
            </div>

            <div>
              <p className="mb-1.5 text-xs font-semibold uppercase text-muted-foreground">
                Granted Permissions ({user?.permissions.length || 0})
              </p>
              <div className="flex max-h-56 flex-wrap gap-1 overflow-y-auto rounded-md border border-border p-2">
                {(user?.permissions || []).map((p) => (
                  <Badge
                    key={p}
                    variant="outline"
                    className="font-mono text-[10px]"
                  >
                    {p}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
