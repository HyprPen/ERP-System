from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ErpModuleDescriptor:
    code: str
    name: str
    category: str
    status: str
    description: str
    version: str
    base_path: str | None


CORE_MODULES: list[ErpModuleDescriptor] = [
    ErpModuleDescriptor(
        code="auth_rbac",
        name="Authentication & RBAC",
        category="CORE",
        status="ACTIVE",
        description="JWT/cookie authentication, 8-role RBAC, user management, and profile settings.",
        version="1.0.0",
        base_path="/api/v1/auth",
    ),
    ErpModuleDescriptor(
        code="academic_structure",
        name="Academic Structure",
        category="CORE",
        status="ACTIVE",
        description="Configurable institutions, departments, programs, sessions, semesters, batches, sections, courses, and offerings.",
        version="1.0.0",
        base_path="/api/v1/academic",
    ),
    ErpModuleDescriptor(
        code="student_directory",
        name="Student Management",
        category="CORE",
        status="ACTIVE",
        description="Student directory, guardians, progression history, photos, and CSV/Excel import-export.",
        version="1.0.0",
        base_path="/api/v1/students",
    ),
    ErpModuleDescriptor(
        code="faculty_directory",
        name="Faculty Management",
        category="CORE",
        status="ACTIVE",
        description="Faculty directory, course offering assignments, and CSV/Excel import-export.",
        version="1.0.0",
        base_path="/api/v1/faculty",
    ),
    ErpModuleDescriptor(
        code="examinations",
        name="Examination Management",
        category="CORE",
        status="ACTIVE",
        description="Configurable exams, component weights, eligibility, and student registrations.",
        version="1.0.0",
        base_path="/api/v1/exams",
    ),
    ErpModuleDescriptor(
        code="marks_processing",
        name="Marks Entry & Staging",
        category="CORE",
        status="ACTIVE",
        description="Manual marks grid, 2-step CSV/Excel staging & atomic commit, workflow transitions, and change history.",
        version="1.0.0",
        base_path="/api/v1/marks",
    ),
    ErpModuleDescriptor(
        code="result_engine",
        name="Result Processing & Lifecycle",
        category="CORE",
        status="ACTIVE",
        description="Decimal SGPA/CGPA engine, configurable grade schemes, publication lifecycle, and audited revisions.",
        version="1.0.0",
        base_path="/api/v1/results",
    ),
    ErpModuleDescriptor(
        code="ranking_merit",
        name="Merit Lists & Rankings",
        category="CORE",
        status="ACTIVE",
        description="Multi-scope rankings, competition tie-breaking, and official topper lists.",
        version="1.0.0",
        base_path="/api/v1/rankings",
    ),
    ErpModuleDescriptor(
        code="reports_analytics",
        name="PDF Reports & Exports",
        category="CORE",
        status="ACTIVE",
        description="ReportLab PDF templates, CSV/Excel exports, async job processing, and private signed URL delivery.",
        version="1.0.0",
        base_path="/api/v1/reports",
    ),
]

PLANNED_ERP_MODULES: list[ErpModuleDescriptor] = [
    ErpModuleDescriptor(
        code="attendance",
        name="Attendance Management",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Course-offering daily attendance tracking and automated exam eligibility feed.",
        version="0.1.0",
        base_path="/api/v1/erp/attendance",
    ),
    ErpModuleDescriptor(
        code="admission",
        name="Admissions & Onboarding",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Application intake, merit counseling, and student admission conversion.",
        version="0.1.0",
        base_path="/api/v1/erp/admission",
    ),
    ErpModuleDescriptor(
        code="fee",
        name="Fee & Billing Management",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Tuition, exam, and revaluation fee schedules, invoices, and payment reconciliation.",
        version="0.1.0",
        base_path="/api/v1/erp/fee",
    ),
    ErpModuleDescriptor(
        code="timetable",
        name="Academic Timetable",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Class schedules, room allocation, and examination seating/slot planning.",
        version="0.1.0",
        base_path="/api/v1/erp/timetable",
    ),
    ErpModuleDescriptor(
        code="library",
        name="Library & Resource Management",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Cataloging, circulation, and no-dues clearance integration.",
        version="0.1.0",
        base_path="/api/v1/erp/library",
    ),
    ErpModuleDescriptor(
        code="learning_management",
        name="Learning Management (LMS)",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Course materials, assignments, and internal assessment gradebook sync.",
        version="0.1.0",
        base_path="/api/v1/erp/learning-management",
    ),
    ErpModuleDescriptor(
        code="student_communication",
        name="Student Communication",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Targeted student & guardian messaging channels beyond core notifications.",
        version="0.1.0",
        base_path="/api/v1/erp/student-communication",
    ),
    ErpModuleDescriptor(
        code="faculty_administration",
        name="Faculty Administration",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Workload allocation, leave tracking, and evaluation remuneration.",
        version="0.1.0",
        base_path="/api/v1/erp/faculty-administration",
    ),
    ErpModuleDescriptor(
        code="institutional_announcements",
        name="Institutional Announcements",
        category="ERP_EXTENSION",
        status="PLANNED_EXTENSION",
        description="Campus-wide circulars, examination schedules, and notice boards.",
        version="0.1.0",
        base_path="/api/v1/erp/institutional-announcements",
    ),
]


def get_all_modules() -> list[dict]:
    return [
        {
            "code": m.code,
            "name": m.name,
            "category": m.category,
            "status": m.status,
            "description": m.description,
            "version": m.version,
            "base_path": m.base_path,
        }
        for m in [*CORE_MODULES, *PLANNED_ERP_MODULES]
    ]
