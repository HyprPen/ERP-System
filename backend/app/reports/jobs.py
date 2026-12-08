from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from app.core.database import session_as_service_role
from app.core.models import AsyncJob
from app.reports.exporters import generate_export_bytes
from app.reports.pdf_generator import generate_report_pdf
from app.storage.service import save_file_asset


def run_report_job(job_id: UUID) -> None:
    """Execute REPORT_PDF / EXPORT_CSV / EXPORT_XLSX async job inside service_role context."""
    with session_as_service_role() as db:
        job = db.get(AsyncJob, job_id)
        if not job:
            return
        job.status = "RUNNING"
        job.started_at = datetime.now(timezone.utc)
        db.flush()

        try:
            payload = dict(job.payload or {})
            if job.job_type == "REPORT_PDF":
                template_type = str(payload.get("template_type", "ACADEMIC_PERFORMANCE_REPORT"))
                data_bytes, filename, entity_type, entity_id, visibility = generate_report_pdf(
                    db, template_type=template_type, payload=payload
                )
                mime_type = "application/pdf"
            elif job.job_type == "EXPORT_CSV":
                data_bytes, filename, mime_type = generate_export_bytes(
                    db, fmt="CSV", payload=payload
                )
                entity_type = str(payload.get("export_scope", "RESULTS"))
                entity_id = UUID(payload["exam_id"]) if payload.get("exam_id") else None
                visibility = "PRIVATE"
            elif job.job_type == "EXPORT_XLSX":
                data_bytes, filename, mime_type = generate_export_bytes(
                    db, fmt="XLSX", payload=payload
                )
                entity_type = str(payload.get("export_scope", "RESULTS"))
                entity_id = UUID(payload["exam_id"]) if payload.get("exam_id") else None
                visibility = "PRIVATE"
            else:
                raise ValueError(f"Unsupported report job_type: {job.job_type}")

            asset = save_file_asset(
                db,
                institution_id=job.institution_id,
                bucket="reports",
                original_filename=filename,
                mime_type=mime_type,
                data=data_bytes,
                owner_profile_id=job.requested_by,
                visibility=visibility,
                entity_type=entity_type,
                entity_id=entity_id,
                subfolder=f"jobs/{job.id}",
            )
            job.result_file_asset_id = asset.id
            job.result_metadata = {
                "filename": asset.original_filename,
                "mime_type": asset.mime_type,
                "size_bytes": asset.size_bytes,
            }
            job.status = "COMPLETED"
            job.completed_at = datetime.now(timezone.utc)
            db.flush()
        except Exception as exc:
            job.status = "FAILED"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            db.flush()
