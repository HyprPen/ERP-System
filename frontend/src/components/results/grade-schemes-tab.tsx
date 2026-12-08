"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Edit2,
  Plus,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type { AcademicYear, Program } from "@/lib/types";
import {
  createGradeScheme,
  listGradeSchemes,
  replaceGradeBands,
  updateGradeScheme,
} from "@/lib/m7/api";
import type { GradeBandItem, GradeSchemeItem } from "@/lib/m7/types";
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

const DEFAULT_10_POINT_BANDS: GradeBandItem[] = [
  { min_percentage: 90, max_percentage: 100, grade_letter: "O", grade_point: 10, is_pass: true, remarks: "Outstanding", display_order: 1 },
  { min_percentage: 80, max_percentage: 89.99, grade_letter: "A+", grade_point: 9, is_pass: true, remarks: "Excellent", display_order: 2 },
  { min_percentage: 70, max_percentage: 79.99, grade_letter: "A", grade_point: 8, is_pass: true, remarks: "Very Good", display_order: 3 },
  { min_percentage: 60, max_percentage: 69.99, grade_letter: "B+", grade_point: 7, is_pass: true, remarks: "Good", display_order: 4 },
  { min_percentage: 50, max_percentage: 59.99, grade_letter: "B", grade_point: 6, is_pass: true, remarks: "Above Average", display_order: 5 },
  { min_percentage: 45, max_percentage: 49.99, grade_letter: "C", grade_point: 5, is_pass: true, remarks: "Average", display_order: 6 },
  { min_percentage: 40, max_percentage: 44.99, grade_letter: "P", grade_point: 4, is_pass: true, remarks: "Pass", display_order: 7 },
  { min_percentage: 0, max_percentage: 39.99, grade_letter: "F", grade_point: 0, is_pass: false, remarks: "Fail", display_order: 8 },
];

function validateBandsGapless(bands: GradeBandItem[]): string[] {
  const errs: string[] = [];
  if (bands.length === 0) return ["At least one grade band is required."];
  const parsed = bands
    .map((b, idx) => ({
      idx,
      min: Math.round(Number(b.min_percentage) * 100),
      max: Math.round(Number(b.max_percentage) * 100),
      letter: b.grade_letter.trim(),
    }))
    .sort((a, b) => a.min - b.min || a.max - b.max);

  const seen = new Set<string>();
  for (const p of parsed) {
    if (!p.letter) errs.push(`Row ${p.idx + 1}: Grade letter cannot be empty.`);
    if (seen.has(p.letter)) errs.push(`Duplicate grade letter '${p.letter}'.`);
    seen.add(p.letter);
    if (Number.isNaN(p.min) || Number.isNaN(p.max)) {
      errs.push(`Band '${p.letter}': invalid percentage values.`);
      continue;
    }
    if (p.min < 0 || p.max > 10000) {
      errs.push(`Band '${p.letter}': bounds must be within [0.00, 100.00].`);
    }
    if (p.min > p.max) {
      errs.push(`Band '${p.letter}': min percentage exceeds max percentage.`);
    }
  }
  if (parsed[0].min !== 0) {
    errs.push(`Lowest band must start at 0.00 (got ${(parsed[0].min / 100).toFixed(2)}).`);
  }
  if (parsed[parsed.length - 1].max !== 10000) {
    errs.push(
      `Highest band must end at 100.00 (got ${(parsed[parsed.length - 1].max / 100).toFixed(2)}).`
    );
  }
  for (let i = 1; i < parsed.length; i++) {
    const prev = parsed[i - 1];
    const curr = parsed[i];
    const expected = prev.max + 1;
    if (curr.min < expected) {
      errs.push(
        `Overlap between '${prev.letter}' (max ${(prev.max / 100).toFixed(2)}) and '${curr.letter}' (min ${(curr.min / 100).toFixed(2)}).`
      );
    } else if (curr.min > expected) {
      errs.push(
        `Gap between '${prev.letter}' (max ${(prev.max / 100).toFixed(2)}) and '${curr.letter}' (min ${(curr.min / 100).toFixed(2)}); expected ${(expected / 100).toFixed(2)}.`
      );
    }
  }
  return errs;
}

export function GradeSchemesTab() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const canManage = hasPermission("exams.manage");

  const [schemes, setSchemes] = useState<GradeSchemeItem[]>([]);
  const [selectedSchemeId, setSelectedSchemeId] = useState<string>("");
  const [programs, setPrograms] = useState<Program[]>([]);
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Band editor state
  const [draftBands, setDraftBands] = useState<GradeBandItem[]>([]);
  const [savingBands, setSavingBands] = useState(false);

  // Scheme create/edit modal
  const [schemeModalOpen, setSchemeModalOpen] = useState(false);
  const [editingScheme, setEditingScheme] = useState<GradeSchemeItem | null>(null);
  const [sName, setSName] = useState("");
  const [sCode, setSCode] = useState("");
  const [sVersion, setSVersion] = useState("1");
  const [sProgramId, setSProgramId] = useState("");
  const [sAyId, setSAyId] = useState("");
  const [sPassPct, setSPassPct] = useState("40");
  const [sScale, setSScale] = useState("2");
  const [sDefault, setSDefault] = useState(false);
  const [sActive, setSActive] = useState(true);
  const [sSaving, setSSaving] = useState(false);
  const [sFormError, setSFormError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [gsRes, pRes, ayRes] = await Promise.allSettled([
        listGradeSchemes(),
        apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
        apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
      ]);
      if (gsRes.status === "rejected") throw gsRes.reason;
      const list = gsRes.value.data || [];
      setSchemes(list);
      if (pRes.status === "fulfilled") setPrograms(pRes.value.data || []);
      if (ayRes.status === "fulfilled") setAcademicYears(ayRes.value.data || []);

      if (list.length > 0) {
        setSelectedSchemeId((prev) =>
          prev && list.some((s) => s.id === prev) ? prev : list[0].id
        );
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load grade schemes."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const selectedScheme = useMemo(
    () => schemes.find((s) => s.id === selectedSchemeId) || null,
    [schemes, selectedSchemeId]
  );

  useEffect(() => {
    if (selectedScheme) {
      setDraftBands(
        (selectedScheme.bands || []).map((b, idx) => ({
          ...b,
          min_percentage: Number(b.min_percentage),
          max_percentage: Number(b.max_percentage),
          grade_point: Number(b.grade_point),
          display_order: b.display_order || idx + 1,
        }))
      );
    } else {
      setDraftBands([]);
    }
  }, [selectedScheme]);

  const bandValidationErrors = useMemo(
    () => (draftBands.length > 0 ? validateBandsGapless(draftBands) : []),
    [draftBands]
  );

  const handleSaveBands = async () => {
    if (!selectedScheme) return;
    if (bandValidationErrors.length > 0) {
      toast({
        title: "Invalid grade bands",
        description: bandValidationErrors[0],
        variant: "destructive",
      });
      return;
    }
    setSavingBands(true);
    try {
      await replaceGradeBands(
        selectedScheme.id,
        draftBands.map((b, idx) => ({
          min_percentage: Number(b.min_percentage),
          max_percentage: Number(b.max_percentage),
          grade_letter: b.grade_letter.trim(),
          grade_point: Number(b.grade_point),
          is_pass: b.is_pass,
          remarks: b.remarks || null,
          display_order: idx + 1,
        }))
      );
      toast({ title: "Grade bands updated", variant: "success" });
      await loadData();
    } catch (err) {
      toast({
        title: "Failed to save bands",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setSavingBands(false);
    }
  };

  const openCreateScheme = () => {
    setEditingScheme(null);
    setSFormError(null);
    setSName("");
    setSCode("");
    setSVersion("1");
    setSProgramId("");
    setSAyId("");
    setSPassPct("40");
    setSScale("2");
    setSDefault(false);
    setSActive(true);
    setSchemeModalOpen(true);
  };

  const openEditScheme = (s: GradeSchemeItem) => {
    setEditingScheme(s);
    setSFormError(null);
    setSName(s.name);
    setSCode(s.code);
    setSVersion(String(s.version));
    setSProgramId(s.program_id || "");
    setSAyId(s.academic_year_id || "");
    setSPassPct(String(s.pass_percentage));
    setSScale(String(s.rounding_scale));
    setSDefault(s.is_default);
    setSActive(s.is_active);
    setSchemeModalOpen(true);
  };

  const handleSaveScheme = async (e: React.FormEvent) => {
    e.preventDefault();
    setSFormError(null);
    if (!sName.trim() || (!editingScheme && !sCode.trim())) {
      setSFormError("Name and code are required.");
      return;
    }
    setSSaving(true);
    try {
      if (editingScheme) {
        await updateGradeScheme(editingScheme.id, {
          name: sName.trim(),
          pass_percentage: Number(sPassPct),
          rounding_scale: Number(sScale),
          is_default: sDefault,
          is_active: sActive,
        });
        toast({ title: "Grade scheme updated", variant: "success" });
      } else {
        const res = await createGradeScheme({
          name: sName.trim(),
          code: sCode.trim().toUpperCase(),
          version: Number(sVersion) || 1,
          program_id: sProgramId || null,
          academic_year_id: sAyId || null,
          pass_percentage: Number(sPassPct),
          rounding_scale: Number(sScale),
          is_default: sDefault,
          is_active: sActive,
          bands: DEFAULT_10_POINT_BANDS,
        });
        setSelectedSchemeId(res.data.id);
        toast({
          title: "Grade scheme created with default [0, 100] bands",
          variant: "success",
        });
      }
      setSchemeModalOpen(false);
      await loadData();
    } catch (err) {
      setSFormError(err instanceof ApiError ? err.message : "Failed to save scheme.");
    } finally {
      setSSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-foreground">
            Configurable Grading Schemes & Gapless Bands
          </h2>
          <p className="text-xs text-muted-foreground">
            Every grading scheme enforces contiguous, non-overlapping bands covering [0.00, 100.00].
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadData()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
          {canManage && (
            <Button size="sm" onClick={openCreateScheme}>
              <Plus className="h-4 w-4" />
              New Grade Scheme
            </Button>
          )}
        </div>
      </div>

      {error && <Alert variant="destructive">{error}</Alert>}

      {loading ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-4">
            <CardHeader>
              <CardTitle className="text-base">Schemes</CardTitle>
              <CardDescription>Select a scheme to inspect or edit bands.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {schemes.length === 0 ? (
                <p className="text-xs text-muted-foreground">No grading schemes found.</p>
              ) : (
                schemes.map((s) => {
                  const active = s.id === selectedSchemeId;
                  return (
                    <div
                      key={s.id}
                      onClick={() => setSelectedSchemeId(s.id)}
                      className={`cursor-pointer rounded-lg border p-3 transition-colors ${
                        active
                          ? "border-primary bg-primary/5"
                          : "border-border hover:bg-muted/40"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-foreground">
                            {s.name}
                          </p>
                          <p className="font-mono text-xs text-muted-foreground">
                            {s.code} · v{s.version}
                          </p>
                        </div>
                        {canManage && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              openEditScheme(s);
                            }}
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {s.is_default && <Badge variant="default">Default</Badge>}
                        <Badge variant={getStatusBadgeTone(s.is_active ? "ACTIVE" : "INACTIVE")}>
                          {s.is_active ? "Active" : "Inactive"}
                        </Badge>
                        <Badge variant="outline">
                          Pass ≥ {formatDecimal(s.pass_percentage, 1)}%
                        </Badge>
                      </div>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-8">
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <SlidersHorizontal className="h-4 w-4 text-primary" />
                  {selectedScheme ? `${selectedScheme.name} — Grade Bands` : "Grade Bands"}
                </CardTitle>
                <CardDescription>
                  Must cover 0.00 to 100.00 contiguously in 0.01 increments.
                </CardDescription>
              </div>
              {canManage && selectedScheme && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      setDraftBands((prev) => [
                        ...prev,
                        {
                          min_percentage: 0,
                          max_percentage: 0,
                          grade_letter: "NEW",
                          grade_point: 0,
                          is_pass: false,
                          remarks: "",
                          display_order: prev.length + 1,
                        },
                      ])
                    }
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Band
                  </Button>
                  <Button
                    size="sm"
                    loading={savingBands}
                    disabled={bandValidationErrors.length > 0}
                    onClick={() => void handleSaveBands()}
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save Bands
                  </Button>
                </div>
              )}
            </CardHeader>

            <CardContent className="space-y-4">
              {selectedScheme && bandValidationErrors.length > 0 ? (
                <Alert variant="destructive" title="Gapless Coverage Validation Failed">
                  <ul className="list-disc pl-4">
                    {bandValidationErrors.map((err, i) => (
                      <li key={i}>{err}</li>
                    ))}
                  </ul>
                </Alert>
              ) : selectedScheme && draftBands.length > 0 ? (
                <Alert variant="success" title="Valid Contiguous Coverage">
                  <span className="inline-flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Bands cleanly cover [0.00, 100.00] with zero gaps or overlaps.
                  </span>
                </Alert>
              ) : null}

              {selectedScheme && (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Letter</TableHead>
                      <TableHead>Min %</TableHead>
                      <TableHead>Max %</TableHead>
                      <TableHead>Grade Point</TableHead>
                      <TableHead>Pass?</TableHead>
                      <TableHead>Remarks</TableHead>
                      {canManage && <TableHead className="w-12" />}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {draftBands.map((b, idx) => (
                      <TableRow key={idx}>
                        <TableCell>
                          <Input
                            className="h-8 w-20 font-semibold"
                            value={b.grade_letter}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx ? { ...row, grade_letter: e.target.value } : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            type="number"
                            step="0.01"
                            min={0}
                            max={100}
                            className="h-8 w-24 font-mono text-xs"
                            value={b.min_percentage}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? { ...row, min_percentage: e.target.value }
                                    : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            type="number"
                            step="0.01"
                            min={0}
                            max={100}
                            className="h-8 w-24 font-mono text-xs"
                            value={b.max_percentage}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? { ...row, max_percentage: e.target.value }
                                    : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            type="number"
                            step="0.5"
                            min={0}
                            max={100}
                            className="h-8 w-20 font-mono text-xs"
                            value={b.grade_point}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? { ...row, grade_point: e.target.value }
                                    : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <input
                            type="checkbox"
                            checked={b.is_pass}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx ? { ...row, is_pass: e.target.checked } : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        <TableCell>
                          <Input
                            className="h-8 text-xs"
                            value={b.remarks || ""}
                            disabled={!canManage}
                            onChange={(e) =>
                              setDraftBands((prev) =>
                                prev.map((row, i) =>
                                  i === idx ? { ...row, remarks: e.target.value } : row
                                )
                              )
                            }
                          />
                        </TableCell>
                        {canManage && (
                          <TableCell>
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={draftBands.length <= 1}
                              onClick={() =>
                                setDraftBands((prev) =>
                                  prev.filter((_, i) => i !== idx)
                                )
                              }
                            >
                              <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                            </Button>
                          </TableCell>
                        )}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <Dialog open={schemeModalOpen} onOpenChange={setSchemeModalOpen}>
        <DialogContent onClose={() => setSchemeModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              {editingScheme ? "Edit Grade Scheme" : "Create Grade Scheme"}
            </DialogTitle>
            <DialogDescription>
              Configure scheme metadata, rounding precision, and optional program/session binding.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveScheme} className="mt-4 space-y-4">
            {sFormError && <Alert variant="destructive">{sFormError}</Alert>}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Scheme Name *</Label>
                <Input
                  value={sName}
                  onChange={(e) => setSName(e.target.value)}
                  placeholder="10-Point UG Scheme"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label>Scheme Code *</Label>
                <Input
                  value={sCode}
                  onChange={(e) => setSCode(e.target.value)}
                  disabled={Boolean(editingScheme)}
                  placeholder="UG-10PT"
                  required
                />
              </div>
            </div>
            {!editingScheme && (
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label>Version</Label>
                  <Input
                    type="number"
                    min={1}
                    value={sVersion}
                    onChange={(e) => setSVersion(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Program</Label>
                  <Select
                    value={sProgramId}
                    onChange={(e) => setSProgramId(e.target.value)}
                  >
                    <option value="">All Programs</option>
                    {programs.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.code}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Academic Year</Label>
                  <Select
                    value={sAyId}
                    onChange={(e) => setSAyId(e.target.value)}
                  >
                    <option value="">All Years</option>
                    {academicYears.map((ay) => (
                      <option key={ay.id} value={ay.id}>
                        {ay.name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Pass Percentage</Label>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={100}
                  value={sPassPct}
                  onChange={(e) => setSPassPct(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Rounding Scale</Label>
                <Input
                  type="number"
                  min={0}
                  max={6}
                  value={sScale}
                  onChange={(e) => setSScale(e.target.value)}
                />
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <span className="text-sm font-medium">Set as Institution Default</span>
              <Switch checked={sDefault} onCheckedChange={setSDefault} />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <span className="text-sm font-medium">Active</span>
              <Switch checked={sActive} onCheckedChange={setSActive} />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setSchemeModalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={sSaving}>
                {editingScheme ? "Update Scheme" : "Create Scheme"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
