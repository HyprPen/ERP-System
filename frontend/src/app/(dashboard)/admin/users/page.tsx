"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Blocks,
  Plus,
  Search,
  Shield,
  UserMinus,
  UserPlus,
  X,
} from "lucide-react";
import type { z } from "zod";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AdminUser,
  Department,
  ErpModuleItem,
  PageMeta,
  RoleItem,
} from "@/lib/types";
import { adminCreateUserSchema } from "@/lib/validators";
import { useDebounce } from "@/hooks/use-debounce";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type CreateUserValues = z.infer<typeof adminCreateUserSchema>;

export default function AdminUsersPage() {
  const { isSuperAdmin, hasPermission, user: currentUser } = useAuth();
  const { toast } = useToast();

  const canManageUsers = hasPermission("users.manage");
  const canAssignRoles = hasPermission("roles.assign");

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [modules, setModules] = useState<ErpModuleItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [statusFilter, setStatusFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [page, setPage] = useState(1);

  // Create User Dialog
  const [createOpen, setCreateOpen] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<CreateUserValues>({
    resolver: zodResolver(adminCreateUserSchema),
    defaultValues: {
      email: "",
      password: "",
      full_name: "",
      phone: "",
      role_name: "",
      department_id: "",
      status: "ACTIVE",
      email_verified: true,
    },
  });

  // Assign Role Dialog
  const [roleModalUser, setRoleModalUser] = useState<AdminUser | null>(null);
  const [assignRoleName, setAssignRoleName] = useState("");
  const [assignDeptId, setAssignDeptId] = useState("");
  const [assigning, setAssigning] = useState(false);

  const assignableRoles = roles.filter(
    (r) => isSuperAdmin || r.name !== "Super Administrator"
  );

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<AdminUser[]>("/admin/users", {
        params: {
          page,
          page_size: 20,
          search: debouncedSearch || undefined,
          status: statusFilter || undefined,
          role: roleFilter || undefined,
        },
      });
      setUsers(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, [page, debouncedSearch, statusFilter, roleFilter]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  useEffect(() => {
    Promise.allSettled([
      apiFetch<RoleItem[]>("/admin/roles"),
      apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
      apiFetch<ErpModuleItem[]>("/admin/modules"),
    ]).then(([rRes, dRes, mRes]) => {
      if (rRes.status === "fulfilled") setRoles(rRes.value.data || []);
      if (dRes.status === "fulfilled") setDepartments(dRes.value.data || []);
      if (mRes.status === "fulfilled") setModules(mRes.value.data || []);
    });
  }, []);

  const onCreateUser = async (values: CreateUserValues) => {
    setCreateError(null);
    try {
      await apiFetch("/admin/users", {
        method: "POST",
        body: {
          email: values.email,
          password: values.password,
          full_name: values.full_name,
          phone: values.phone || null,
          role_name: values.role_name || null,
          department_id: values.department_id || null,
          status: values.status,
          email_verified: values.email_verified,
        },
      });
      toast({ title: "User created", variant: "success" });
      setCreateOpen(false);
      reset();
      await loadUsers();
    } catch (err) {
      setCreateError(
        err instanceof ApiError ? err.message : "Failed to create user."
      );
    }
  };

  const handleAssignRole = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roleModalUser || !assignRoleName) return;
    setAssigning(true);
    try {
      await apiFetch(`/admin/users/${roleModalUser.id}/roles`, {
        method: "POST",
        body: {
          role_name: assignRoleName,
          department_id: assignDeptId || null,
        },
      });
      toast({ title: "Role assigned", variant: "success" });
      setRoleModalUser(null);
      await loadUsers();
    } catch (err) {
      toast({
        title: "Role assignment failed",
        description: err instanceof ApiError ? err.message : "Action denied",
        variant: "destructive",
      });
    } finally {
      setAssigning(false);
    }
  };

  const handleRevokeRole = async (userId: string, userRoleId: string) => {
    try {
      await apiFetch(`/admin/users/${userId}/roles/${userRoleId}`, {
        method: "DELETE",
      });
      toast({ title: "Role revoked", variant: "success" });
      await loadUsers();
    } catch (err) {
      toast({
        title: "Revocation failed",
        description: err instanceof ApiError ? err.message : "Action denied",
        variant: "destructive",
      });
    }
  };

  const handleDeactivateUser = async (target: AdminUser) => {
    try {
      await apiFetch(`/admin/users/${target.id}`, { method: "DELETE" });
      toast({ title: `${target.full_name} deactivated`, variant: "success" });
      await loadUsers();
    } catch (err) {
      toast({
        title: "Deactivation failed",
        description: err instanceof ApiError ? err.message : "Action denied",
        variant: "destructive",
      });
    }
  };

  const coreModules = modules.filter((m) => m.category === "CORE");
  const erpExtensions = modules.filter((m) => m.category !== "CORE");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Users, Roles & Module Registry
          </h1>
          <p className="text-sm text-muted-foreground">
            Provision accounts, manage 8-role RBAC assignments, and inspect platform ERP module status.
          </p>
        </div>
        {canManageUsers && (
          <Button
            size="sm"
            onClick={() => {
              setCreateError(null);
              reset({
                email: "",
                password: "",
                full_name: "",
                phone: "",
                role_name: assignableRoles[0]?.name || "",
                department_id: "",
                status: "ACTIVE",
                email_verified: true,
              });
              setCreateOpen(true);
            }}
          >
            <UserPlus className="h-4 w-4" />
            Create User
          </Button>
        )}
      </div>

      {/* Users Table */}
      <Card>
        <CardHeader className="pb-3">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search by name or email..."
                className="pl-8"
              />
            </div>
            <Select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Roles</option>
              {roles.map((r) => (
                <option key={r.id} value={r.name}>
                  {r.name}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="INACTIVE">INACTIVE</option>
              <option value="SUSPENDED">SUSPENDED</option>
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          {error && (
            <Alert variant="destructive" className="mb-4">
              {error}
            </Alert>
          )}
          {loading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>User</TableHead>
                  <TableHead>Active Roles</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.map((u) => {
                  const targetIsSuperAdmin = u.roles.some(
                    (r) => r.is_active && r.role_name === "Super Administrator"
                  );
                  const protectedFromAdmin = targetIsSuperAdmin && !isSuperAdmin;
                  const activeRoles = u.roles.filter((r) => r.is_active);
                  return (
                    <TableRow key={u.id}>
                      <TableCell>
                        <p className="font-medium">{u.full_name}</p>
                        <p className="text-xs text-muted-foreground">{u.email}</p>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap gap-1.5">
                          {activeRoles.length === 0 ? (
                            <span className="text-xs text-muted-foreground">
                              No active roles
                            </span>
                          ) : (
                            activeRoles.map((r) => (
                              <Badge
                                key={r.user_role_id}
                                variant="secondary"
                                className="gap-1"
                              >
                                {r.role_name}
                                {canAssignRoles &&
                                  !protectedFromAdmin &&
                                  (u.id !== currentUser?.id || isSuperAdmin) && (
                                    <button
                                      type="button"
                                      aria-label={`Revoke ${r.role_name}`}
                                      onClick={() =>
                                        void handleRevokeRole(u.id, r.user_role_id)
                                      }
                                      className="ml-0.5 rounded-full hover:text-rose-600"
                                    >
                                      <X className="h-3 w-3" />
                                    </button>
                                  )}
                              </Badge>
                            ))
                          )}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant={getStatusBadgeTone(u.status)}>
                          {u.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDateTime(u.created_at)}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="flex justify-end gap-1">
                          {canAssignRoles && !protectedFromAdmin && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setRoleModalUser(u);
                                setAssignRoleName(assignableRoles[0]?.name || "");
                                setAssignDeptId("");
                              }}
                            >
                              <Shield className="h-3.5 w-3.5" />
                              Assign Role
                            </Button>
                          )}
                          {canManageUsers &&
                            !protectedFromAdmin &&
                            u.id !== currentUser?.id &&
                            u.status === "ACTIVE" && (
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => void handleDeactivateUser(u)}
                              >
                                <UserMinus className="h-3.5 w-3.5 text-rose-600" />
                                Deactivate
                              </Button>
                            )}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}

          {meta && meta.total_pages > 1 && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Page {meta.page} of {meta.total_pages} ({meta.total} users)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= meta.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* ERP Module Registry Card */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Blocks className="h-4 w-4 text-primary" />
            CampusCore ERP Module Registry
          </CardTitle>
          <CardDescription>
            Active core examination modules ({coreModules.length}) and registered
            ERP extension interfaces ({erpExtensions.length}) served by{" "}
            <code className="text-xs">/api/v1/admin/modules</code>.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {modules.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Loading module registry...
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {modules.map((mod) => (
                <div
                  key={mod.code}
                  className="rounded-lg border border-border p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">
                      {mod.name}
                    </span>
                    <Badge
                      variant={
                        mod.status === "ACTIVE" ? "success" : "warning"
                      }
                      className="text-[10px]"
                    >
                      {mod.status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-muted-foreground">{mod.description}</p>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
                    <span>v{mod.version}</span>
                    <span className="font-mono">{mod.base_path || "—"}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Create User Modal */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent onClose={() => setCreateOpen(false)}>
          <DialogHeader>
            <DialogTitle>Create New User</DialogTitle>
            <DialogDescription>
              Provision an authenticated institutional user and optionally assign an initial role.
            </DialogDescription>
          </DialogHeader>
          {createError && (
            <Alert variant="destructive" className="mt-3">
              {createError}
            </Alert>
          )}
          <form onSubmit={handleSubmit(onCreateUser)} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label>Full Name</Label>
                <Input {...register("full_name")} />
                {errors.full_name && (
                  <p className="text-xs text-rose-600">{errors.full_name.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Email</Label>
                <Input type="email" {...register("email")} />
                {errors.email && (
                  <p className="text-xs text-rose-600">{errors.email.message}</p>
                )}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label>Password</Label>
                <Input type="password" {...register("password")} />
                {errors.password && (
                  <p className="text-xs text-rose-600">{errors.password.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Phone</Label>
                <Input {...register("phone")} />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label>Initial Role</Label>
                <Select {...register("role_name")}>
                  <option value="">No initial role</option>
                  {assignableRoles.map((r) => (
                    <option key={r.id} value={r.name}>
                      {r.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Department Scope (for HOD)</Label>
                <Select {...register("department_id")}>
                  <option value="">Institution-wide / None</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="flex items-center justify-between pt-1">
              <div className="flex items-center gap-2">
                <Switch
                  checked={watch("email_verified")}
                  onCheckedChange={(v) => setValue("email_verified", v)}
                  aria-label="Email verified"
                />
                <Label>Mark email verified</Label>
              </div>
              <Select className="w-36" {...register("status")}>
                <option value="ACTIVE">ACTIVE</option>
                <option value="INACTIVE">INACTIVE</option>
                <option value="SUSPENDED">SUSPENDED</option>
              </Select>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={isSubmitting}>
                <Plus className="h-4 w-4" />
                Create User
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Assign Role Modal */}
      <Dialog
        open={Boolean(roleModalUser)}
        onOpenChange={(open) => {
          if (!open) setRoleModalUser(null);
        }}
      >
        <DialogContent onClose={() => setRoleModalUser(null)}>
          <DialogHeader>
            <DialogTitle>
              Assign Role to {roleModalUser?.full_name}
            </DialogTitle>
            <DialogDescription>
              College Administrators cannot assign Super Administrator or modify their own roles.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleAssignRole} className="mt-4 space-y-3">
            <div className="space-y-1">
              <Label>Role</Label>
              <Select
                value={assignRoleName}
                onChange={(e) => setAssignRoleName(e.target.value)}
              >
                {assignableRoles.map((r) => (
                  <option key={r.id} value={r.name}>
                    {r.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Department Scope (optional, for Department HOD)</Label>
              <Select
                value={assignDeptId}
                onChange={(e) => setAssignDeptId(e.target.value)}
              >
                <option value="">None / Institutional</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </Select>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setRoleModalUser(null)}>
                Cancel
              </Button>
              <Button type="submit" loading={assigning}>
                Assign Role
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
