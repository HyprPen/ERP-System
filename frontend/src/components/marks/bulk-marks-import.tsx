"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileSpreadsheet,
  RotateCcw,
  Upload,
} from "lucide-react";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import {
  commitMarksImport,
  previewMarksImport,
  stageMarksImport,
  uploadMarksImport,
} from "@/lib/m7/api";
import type {
  MarksImportCommitResponse,
  MarksImportPreviewResponse,
  MarksImportUploadResponse,
} from "@/lib/m7/types";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type IdentifierKey = "roll_number" | "student_uid" | "registration_number" | "email";

function autoDetectColumn(headers: string[], candidates: string[]): string {
  const lowerMap = new Map(headers.map((h) => [h.toLowerCase().trim(), h]));
  for (const c of candidates) {
    if (lowerMap.has(c)) return lowerMap.get(c)!;
  }
  for (const h of headers) {
    const hl = h.toLowerCase();
    if (candidates.some((c) => hl.includes(c))) return h;
  }
  return "";
}

export function BulkMarksImport({
  examId,
  offeringId,
  componentId,
}: {
  examId: string;
  offeringId: string;
  componentId?: string;
}) {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const canImport = hasPermission("marks.import");

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadData, setUploadData] = useState<MarksImportUploadResponse | null>(null);

  // Column mapping state
  const [identifierKey, setIdentifierKey] = useState<IdentifierKey>("roll_number");
  const [identifierCol, setIdentifierCol] = useState("");
  const [marksCol, setMarksCol] = useState("");
  const [absentCol, setAbsentCol] = useState("");
  const [componentCol, setComponentCol] = useState("");
  const [staging, setStaging] = useState(false);

  // Preview & commit state
  const [preview, setPreview] = useState<MarksImportPreviewResponse | null>(null);
  const [committing, setCommitting] = useState(false);
  const [commitResult, setCommitResult] = useState<MarksImportCommitResponse | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    setStep(1);
    setUploadData(null);
    setPreview(null);
    setCommitResult(null);
    setErrMsg(null);
  }, [examId, offeringId, componentId]);

  const handleReset = () => {
    setStep(1);
    setFile(null);
    setUploadData(null);
    setPreview(null);
    setCommitResult(null);
    setErrMsg(null);
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    if (!examId || !offeringId) {
      setErrMsg("Select an examination and course offering first.");
      return;
    }
    if (!file) {
      setErrMsg("Select a .csv, .xlsx, or .xls file to upload.");
      return;
    }

    setUploading(true);
    try {
      const res = await uploadMarksImport({
        file,
        exam_id: examId,
        course_offering_id: offeringId,
        exam_component_id: componentId || undefined,
      });
      const data = res.data;
      setUploadData(data);

      // Auto-detect column mapping
      const headers = data.headers || [];
      const rollGuess = autoDetectColumn(headers, ["roll_number", "roll_no", "roll"]);
      const uidGuess = autoDetectColumn(headers, ["student_uid", "uid"]);
      const regGuess = autoDetectColumn(headers, ["registration_number", "reg_no"]);
      if (rollGuess) {
        setIdentifierKey("roll_number");
        setIdentifierCol(rollGuess);
      } else if (uidGuess) {
        setIdentifierKey("student_uid");
        setIdentifierCol(uidGuess);
      } else if (regGuess) {
        setIdentifierKey("registration_number");
        setIdentifierCol(regGuess);
      } else {
        setIdentifierCol(headers[0] || "");
      }

      setMarksCol(
        autoDetectColumn(headers, ["marks_obtained", "marks", "score"]) ||
          headers[1] ||
          ""
      );
      setAbsentCol(autoDetectColumn(headers, ["is_absent", "absent", "ab"]));
      setComponentCol(
        autoDetectColumn(headers, ["component", "exam_component", "component_name"])
      );
      setStep(2);
      toast({
        title: "File uploaded",
        description: `Detected ${data.headers.length} column(s) and ${data.total_rows} row(s).`,
        variant: "success",
      });
    } catch (err) {
      setErrMsg(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleStage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadData) return;
    setErrMsg(null);
    if (!identifierCol || !marksCol) {
      setErrMsg("Both a student identifier column and marks column must be mapped.");
      return;
    }
    const mapping: Record<string, string> = {
      [identifierKey]: identifierCol,
      marks_obtained: marksCol,
    };
    if (absentCol) mapping.is_absent = absentCol;
    if (componentCol) mapping.component = componentCol;

    setStaging(true);
    try {
      await stageMarksImport(uploadData.batch_id, mapping);
      const prevRes = await previewMarksImport(uploadData.batch_id);
      setPreview(prevRes.data);
      setStep(3);
      toast({
        title: "Staging & validation complete",
        description: `${prevRes.data.valid_rows} valid, ${prevRes.data.error_rows} error(s).`,
        variant: prevRes.data.error_rows > 0 ? "warning" : "success",
      });
    } catch (err) {
      setErrMsg(err instanceof ApiError ? err.message : "Failed to stage import.");
    } finally {
      setStaging(false);
    }
  };

  const handleCommit = async () => {
    if (!preview) return;
    if (preview.error_rows > 0) {
      setErrMsg("Cannot commit batch while validation errors exist.");
      return;
    }
    setErrMsg(null);
    setCommitting(true);
    try {
      const res = await commitMarksImport(preview.batch_id);
      setCommitResult(res.data);
      toast({
        title: "Import committed atomically",
        description: `Imported ${res.data.committed_count} mark record(s) in DRAFT status.`,
        variant: "success",
      });
    } catch (err) {
      setErrMsg(err instanceof ApiError ? err.message : "Commit failed.");
    } finally {
      setCommitting(false);
    }
  };

  if (!canImport) {
    return (
      <Alert variant="warning" title="Permission required">
        You do not have `marks.import` permission to perform bulk marks imports.
      </Alert>
    );
  }

  if (!examId || !offeringId) {
    return (
      <Alert variant="info" title="Select Examination & Course Offering">
        Choose an examination and course offering above before importing marks.
      </Alert>
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <FileSpreadsheet className="h-5 w-5 text-primary" />
            Bulk CSV / Excel Marks Import
          </CardTitle>
          <CardDescription>
            2-step validated pipeline: Upload → Map Columns & Stage → Preview & Atomic Commit.
          </CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={step === 1 ? "default" : "secondary"}>1. Upload</Badge>
          <Badge variant={step === 2 ? "default" : "secondary"}>2. Map Columns</Badge>
          <Badge variant={step === 3 ? "default" : "secondary"}>3. Preview & Commit</Badge>
          {step > 1 && (
            <Button variant="outline" size="sm" onClick={handleReset}>
              <RotateCcw className="h-3.5 w-3.5" />
              New Import
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {errMsg && (
          <Alert variant="destructive" title="Import Error">
            {errMsg}
          </Alert>
        )}

        {commitResult && (
          <Alert variant="success" title="Atomic Commit Complete">
            Batch <span className="font-mono">{commitResult.batch_id}</span> committed{" "}
            <strong>{commitResult.committed_count}</strong> mark record(s) as DRAFT. Switch to Manual Marks Grid to review or submit.
          </Alert>
        )}

        {step === 1 && (
          <form onSubmit={handleUpload} className="space-y-4">
            <div className="rounded-xl border border-dashed border-border bg-muted/20 p-6">
              <div className="max-w-md space-y-2">
                <Label htmlFor="marks-import-file">
                  Upload Marks File (.csv, .xlsx, .xls)
                </Label>
                <Input
                  id="marks-import-file"
                  type="file"
                  accept=".csv,.xlsx,.xls"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
                <p className="text-xs text-muted-foreground">
                  Include a student identifier (roll_number, student_uid, or registration_number) and marks column. Max 10 MB.
                </p>
              </div>
              <div className="mt-4">
                <Button type="submit" loading={uploading} disabled={!file}>
                  <Upload className="h-4 w-4" />
                  Upload & Detect Columns
                </Button>
              </div>
            </div>
          </form>
        )}

        {step === 2 && uploadData && (
          <form onSubmit={handleStage} className="space-y-5">
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
              <div className="space-y-1.5">
                <Label>Student Identifier Field *</Label>
                <Select
                  value={identifierKey}
                  onChange={(e) => setIdentifierKey(e.target.value as IdentifierKey)}
                >
                  <option value="roll_number">Roll Number</option>
                  <option value="student_uid">Student UID</option>
                  <option value="registration_number">Registration Number</option>
                  <option value="email">Email</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Mapped Identifier Column *</Label>
                <Select
                  value={identifierCol}
                  onChange={(e) => setIdentifierCol(e.target.value)}
                  required
                >
                  <option value="">Select CSV/Excel Column</option>
                  {uploadData.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Marks Obtained Column *</Label>
                <Select
                  value={marksCol}
                  onChange={(e) => setMarksCol(e.target.value)}
                  required
                >
                  <option value="">Select CSV/Excel Column</option>
                  {uploadData.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Is Absent Column (Optional)</Label>
                <Select
                  value={absentCol}
                  onChange={(e) => setAbsentCol(e.target.value)}
                >
                  <option value="">None (treat blank as missing)</option>
                  {uploadData.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            {!componentId && (
              <div className="max-w-xs space-y-1.5">
                <Label>Component Column (Optional if single component)</Label>
                <Select
                  value={componentCol}
                  onChange={(e) => setComponentCol(e.target.value)}
                >
                  <option value="">Auto / Single Component</option>
                  {uploadData.headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </Select>
              </div>
            )}

            {uploadData.sample_rows.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Detected Sample Rows ({uploadData.total_rows} total)
                </p>
                <Table>
                  <TableHeader>
                    <TableRow>
                      {uploadData.headers.map((h) => (
                        <TableHead key={h}>{h}</TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {uploadData.sample_rows.map((r, idx) => (
                      <TableRow key={idx}>
                        {uploadData.headers.map((h) => (
                          <TableCell key={h} className="text-xs font-mono">
                            {String(r[h] ?? "")}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            <div className="flex items-center gap-2">
              <Button type="button" variant="outline" onClick={handleReset}>
                Back
              </Button>
              <Button type="submit" loading={staging}>
                Stage & Validate Rows
              </Button>
            </div>
          </form>
        )}

        {step === 3 && preview && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-border bg-muted/30 p-3">
                <p className="text-xs text-muted-foreground">Total Rows</p>
                <p className="text-xl font-bold">{preview.total_rows}</p>
              </div>
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3">
                <p className="text-xs text-emerald-700 dark:text-emerald-300">
                  Valid Rows
                </p>
                <p className="text-xl font-bold text-emerald-700 dark:text-emerald-300">
                  {preview.valid_rows}
                </p>
              </div>
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3">
                <p className="text-xs text-rose-700 dark:text-rose-300">
                  Error Rows
                </p>
                <p className="text-xl font-bold text-rose-700 dark:text-rose-300">
                  {preview.error_rows}
                </p>
              </div>
            </div>

            {preview.error_rows > 0 && (
              <Alert variant="destructive" title="Atomic Commit Blocked">
                {preview.error_rows} row(s) failed validation. Fix the errors in your file and upload again, or adjust column mapping. Partial commits are blocked to prevent data corruption.
              </Alert>
            )}

            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Row #</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Parsed Marks</TableHead>
                  <TableHead>Absent</TableHead>
                  <TableHead>Raw Payload</TableHead>
                  <TableHead>Validation Errors</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {preview.rows.map((row) => (
                  <TableRow
                    key={row.id}
                    className={
                      row.validation_status === "ERROR"
                        ? "bg-rose-500/5"
                        : undefined
                    }
                  >
                    <TableCell className="font-mono text-xs">
                      #{row.row_number}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          row.validation_status === "VALID"
                            ? "success"
                            : "destructive"
                        }
                      >
                        {row.validation_status === "VALID" ? (
                          <CheckCircle2 className="mr-1 h-3 w-3" />
                        ) : (
                          <AlertTriangle className="mr-1 h-3 w-3" />
                        )}
                        {row.validation_status}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {row.parsed_marks ?? "—"}
                    </TableCell>
                    <TableCell className="text-xs">
                      {row.is_absent ? "Yes" : "No"}
                    </TableCell>
                    <TableCell className="max-w-xs truncate font-mono text-xs text-muted-foreground">
                      {JSON.stringify(row.raw_payload)}
                    </TableCell>
                    <TableCell className="text-xs text-rose-600 dark:text-rose-300">
                      {row.validation_errors?.length > 0
                        ? row.validation_errors.join("; ")
                        : "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <Button
                type="button"
                variant="outline"
                onClick={() => setStep(2)}
                disabled={Boolean(commitResult)}
              >
                Adjust Column Mapping
              </Button>
              <Button
                type="button"
                loading={committing}
                disabled={
                  preview.error_rows > 0 ||
                  preview.valid_rows === 0 ||
                  Boolean(commitResult)
                }
                onClick={() => void handleCommit()}
              >
                <CheckCircle2 className="h-4 w-4" />
                {commitResult
                  ? "Already Committed"
                  : `Commit ${preview.valid_rows} Valid Record(s)`}
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
