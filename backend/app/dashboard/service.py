from __future__ import annotations

from collections import Counter
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.models import (
    AcademicYear,
    AuditLog,
    Course,
    CourseOffering,
    Department,
    Enrollment,
    Exam,
    ExamComponent,
    ExamRegistration,
    Faculty,
    Mark,
    Notification,
    Program,
    Result,
    ResultPublication,
    ResultRevision,
    ResultSubject,
    RevaluationRequest,
    Semester,
    Student,
)
from app.core.security import CurrentUser
from app.marks.service import get_faculty_offering_ids


def build_dashboard_summary(db: Session, user: CurrentUser) -> dict[str, Any]:
    unread_notifications = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.recipient_profile_id == user.profile_id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )

    if user.is_student() and not (
        user.is_super_admin()
        or user.is_college_admin()
        or user.is_exam_controller()
        or user.is_hod()
        or user.is_faculty()
    ):
        if not user.student_id:
            return {
                "role_view": "STUDENT",
                "kpis": [],
                "charts": {},
                "unread_notifications": unread_notifications,
            }
        pub_results = list(
            db.execute(
                select(Result, Semester, Exam)
                .join(Semester, Semester.id == Result.semester_id)
                .join(Exam, Exam.id == Result.exam_id)
                .where(
                    Result.student_id == user.student_id,
                    Result.is_published.is_(True),
                )
                .order_by(Semester.semester_number.asc(), Result.calculated_at.asc())
            ).all()
        )
        latest_res = pub_results[-1][0] if pub_results else None
        pending_revals = (
            db.scalar(
                select(func.count())
                .select_from(RevaluationRequest)
                .where(
                    RevaluationRequest.student_id == user.student_id,
                    RevaluationRequest.status.in_(["PENDING", "UNDER_REVIEW"]),
                )
            )
            or 0
        )
        sgpa_trend = [
            {
                "semester": f"Sem {sem.semester_number}",
                "exam": ex.exam_code,
                "sgpa": float(res.sgpa),
                "cgpa": float(res.cgpa),
                "percentage": float(res.percentage),
            }
            for res, sem, ex in pub_results
        ]
        subject_perf = []
        if latest_res:
            subjs = db.execute(
                select(ResultSubject, Course)
                .join(Course, Course.id == ResultSubject.course_id)
                .where(ResultSubject.result_id == latest_res.id)
                .order_by(Course.code.asc())
            ).all()
            subject_perf = [
                {
                    "course": c.code,
                    "title": c.title,
                    "percentage": float(rs.weighted_percentage),
                    "grade": rs.grade_letter,
                    "grade_point": float(rs.grade_point),
                }
                for rs, c in subjs
            ]
        return {
            "role_view": "STUDENT",
            "kpis": [
                {"key": "latest_sgpa", "label": "Latest SGPA", "value": float(latest_res.sgpa) if latest_res else 0.0},
                {"key": "latest_cgpa", "label": "Cumulative CGPA", "value": float(latest_res.cgpa) if latest_res else 0.0},
                {"key": "credits_earned", "label": "Credits Earned", "value": float(latest_res.credits_earned) if latest_res else 0.0},
                {"key": "published_results", "label": "Published Exams", "value": len(pub_results)},
                {"key": "backlogs", "label": "Active Backlogs", "value": latest_res.backlog_count if latest_res else 0},
                {"key": "pending_revaluations", "label": "Pending Revaluations", "value": pending_revals},
            ],
            "charts": {
                "sgpa_trend": sgpa_trend,
                "subject_performance": subject_perf,
            },
            "unread_notifications": unread_notifications,
        }

    if user.is_guardian() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    ):
        linked_ids = user.guardian_student_ids
        wards = (
            list(db.scalars(select(Student).where(Student.id.in_(linked_ids))).all())
            if linked_ids
            else []
        )
        pub_results = (
            list(
                db.execute(
                    select(Result, Student, Exam)
                    .join(Student, Student.id == Result.student_id)
                    .join(Exam, Exam.id == Result.exam_id)
                    .where(
                        Result.student_id.in_(linked_ids),
                        Result.is_published.is_(True),
                    )
                    .order_by(Result.published_at.desc())
                ).all()
            )
            if linked_ids
            else []
        )
        return {
            "role_view": "GUARDIAN",
            "kpis": [
                {"key": "linked_students", "label": "Verified Wards", "value": len(wards)},
                {"key": "published_results", "label": "Published Results", "value": len(pub_results)},
                {"key": "latest_sgpa", "label": "Latest SGPA", "value": float(pub_results[0][0].sgpa) if pub_results else 0.0},
            ],
            "charts": {
                "ward_results": [
                    {
                        "student": s.full_name,
                        "exam": ex.exam_code,
                        "sgpa": float(r.sgpa),
                        "cgpa": float(r.cgpa),
                        "percentage": float(r.percentage),
                        "status": r.result_status,
                    }
                    for r, s, ex in pub_results
                ]
            },
            "unread_notifications": unread_notifications,
        }

    if user.is_faculty() and not (
        user.is_super_admin()
        or user.is_college_admin()
        or user.is_exam_controller()
        or user.is_hod()
        or user.is_auditor()
    ):
        off_ids = get_faculty_offering_ids(db, user.faculty_id) if user.faculty_id else set()
        offerings = (
            list(
                db.execute(
                    select(CourseOffering, Course)
                    .join(Course, Course.id == CourseOffering.course_id)
                    .where(CourseOffering.id.in_(off_ids))
                ).all()
            )
            if off_ids
            else []
        )
        enrolled_count = (
            db.scalar(
                select(func.count())
                .select_from(Enrollment)
                .where(Enrollment.course_offering_id.in_(off_ids))
            )
            if off_ids
            else 0
        ) or 0
        marks_rows = (
            list(
                db.execute(
                    select(Mark.workflow_status, Course.code)
                    .join(ExamRegistration, ExamRegistration.id == Mark.exam_registration_id)
                    .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
                    .join(Course, Course.id == CourseOffering.course_id)
                    .where(ExamRegistration.course_offering_id.in_(off_ids))
                ).all()
            )
            if off_ids
            else []
        )
        status_counts = Counter(st for st, _ in marks_rows)
        by_course: dict[str, dict[str, Any]] = {}
        for st, c_code in marks_rows:
            bucket = by_course.setdefault(
                c_code, {"course": c_code, "DRAFT": 0, "SUBMITTED": 0, "VERIFIED": 0, "LOCKED": 0}
            )
            bucket[st] = bucket.get(st, 0) + 1

        return {
            "role_view": "FACULTY",
            "kpis": [
                {"key": "assigned_offerings", "label": "Assigned Offerings", "value": len(offerings)},
                {"key": "enrolled_students", "label": "Course Enrollments", "value": enrolled_count},
                {"key": "draft_marks", "label": "Draft Marks", "value": status_counts.get("DRAFT", 0)},
                {"key": "submitted_marks", "label": "Submitted Marks", "value": status_counts.get("SUBMITTED", 0)},
                {"key": "verified_locked_marks", "label": "Verified / Locked", "value": status_counts.get("VERIFIED", 0) + status_counts.get("LOCKED", 0)},
            ],
            "charts": {
                "marks_workflow": [
                    {"status": k, "count": status_counts.get(k, 0)}
                    for k in ("DRAFT", "SUBMITTED", "VERIFIED", "LOCKED")
                ],
                "course_progress": list(by_course.values()),
            },
            "unread_notifications": unread_notifications,
        }

    # Institutional or HOD-scoped views
    hod_depts = (
        user.hod_department_ids
        if user.is_hod()
        and not (
            user.is_super_admin()
            or user.is_college_admin()
            or user.is_exam_controller()
            or user.is_auditor()
        )
        else None
    )

    stud_cond = [Student.is_archived.is_(False)]
    fac_cond = [Faculty.is_archived.is_(False)]
    res_cond = []
    if hod_depts is not None:
        if hod_depts:
            stud_cond.append(Student.department_id.in_(hod_depts))
            fac_cond.append(Faculty.department_id.in_(hod_depts))
            res_cond.append(Result.department_id.in_(hod_depts))
        else:
            stud_cond.append(Student.id.is_(None))
            fac_cond.append(Faculty.id.is_(None))
            res_cond.append(Result.id.is_(None))

    student_count = db.scalar(select(func.count()).select_from(Student).where(and_(*stud_cond))) or 0
    faculty_count = db.scalar(select(func.count()).select_from(Faculty).where(and_(*fac_cond))) or 0
    exam_count = db.scalar(select(func.count()).select_from(Exam)) or 0
    course_count = db.scalar(select(func.count()).select_from(Course)) or 0

    results_all = list(
        db.scalars(select(Result).where(and_(*res_cond) if res_cond else True)).all()
    )
    published_count = sum(1 for r in results_all if r.is_published)
    pass_count = sum(1 for r in results_all if r.result_status == "PASS")
    pass_rate = round((pass_count / len(results_all)) * 100, 2) if results_all else 0.0

    marks_status_rows = db.execute(
        select(Mark.workflow_status, func.count())
        .select_from(Mark)
        .group_by(Mark.workflow_status)
    ).all()
    marks_status_map = {st: cnt for st, cnt in marks_status_rows}

    pending_revals = (
        db.scalar(
            select(func.count())
            .select_from(RevaluationRequest)
            .where(RevaluationRequest.status.in_(["PENDING", "UNDER_REVIEW"]))
        )
        or 0
    )

    # Department breakdown chart
    depts = list(db.scalars(select(Department).order_by(Department.code.asc())).all())
    dept_series = []
    for d in depts:
        if hod_depts is not None and d.id not in hod_depts:
            continue
        d_students = (
            db.scalar(
                select(func.count())
                .select_from(Student)
                .where(Student.department_id == d.id, Student.is_archived.is_(False))
            )
            or 0
        )
        d_res = [r for r in results_all if r.department_id == d.id]
        d_pass = sum(1 for r in d_res if r.result_status == "PASS")
        dept_series.append(
            {
                "department": d.code,
                "name": d.name,
                "students": d_students,
                "results": len(d_res),
                "pass_rate": round((d_pass / len(d_res)) * 100, 2) if d_res else 0.0,
            }
        )

    # Result status distribution
    res_status_counts = Counter(r.result_status for r in results_all)
    result_distribution = [
        {"status": st, "count": res_status_counts.get(st, 0)}
        for st in ("PASS", "FAIL", "ABSENT", "WITHHELD", "INCOMPLETE", "MALPRACTICE")
        if res_status_counts.get(st, 0) > 0
    ]

    role_view = "ADMIN"
    if user.is_auditor() and not (user.is_super_admin() or user.is_college_admin()):
        role_view = "AUDITOR"
    elif user.is_exam_controller() and not (user.is_super_admin() or user.is_college_admin()):
        role_view = "CONTROLLER"
    elif hod_depts is not None:
        role_view = "HOD"

    charts: dict[str, Any] = {
        "department_performance": dept_series,
        "marks_workflow": [
            {"status": st, "count": marks_status_map.get(st, 0)}
            for st in ("DRAFT", "SUBMITTED", "VERIFIED", "LOCKED")
        ],
        "result_status_distribution": result_distribution,
    }

    if user.is_super_admin() or user.is_college_admin() or user.is_auditor():
        audit_rows = db.execute(
            select(AuditLog.status, func.count())
            .select_from(AuditLog)
            .group_by(AuditLog.status)
        ).all()
        charts["audit_summary"] = [
            {"status": st, "count": cnt} for st, cnt in audit_rows
        ]

    return {
        "role_view": role_view,
        "kpis": [
            {"key": "total_students", "label": "Active Students", "value": student_count},
            {"key": "total_faculty", "label": "Active Faculty", "value": faculty_count},
            {"key": "total_courses", "label": "Courses", "value": course_count},
            {"key": "total_exams", "label": "Examinations", "value": exam_count},
            {"key": "published_results", "label": "Published Results", "value": published_count},
            {"key": "pass_rate", "label": "Pass Rate %", "value": pass_rate},
            {"key": "pending_revaluations", "label": "Pending Revaluations", "value": pending_revals},
        ],
        "charts": charts,
        "unread_notifications": unread_notifications,
    }


def global_search(db: Session, user: CurrentUser, q: str, limit: int = 10) -> dict[str, Any]:
    term = f"%{q.strip()}%"

    # 1. Students (respecting RLS & role scope)
    stud_conds = [
        (Student.full_name.ilike(term))
        | (Student.roll_number.ilike(term))
        | (Student.student_uid.ilike(term))
        | (Student.registration_number.ilike(term))
    ]
    if user.is_student():
        stud_conds.append(Student.profile_id == user.profile_id)
    elif user.is_guardian():
        stud_conds.append(
            Student.id.in_(user.guardian_student_ids)
            if user.guardian_student_ids
            else Student.id.is_(None)
        )
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        stud_conds.append(
            Student.department_id.in_(user.hod_department_ids)
            if user.hod_department_ids
            else Student.id.is_(None)
        )

    students = list(
        db.scalars(select(Student).where(and_(*stud_conds)).limit(limit)).all()
    )

    # 2. Courses
    courses = list(
        db.scalars(
            select(Course)
            .where((Course.code.ilike(term)) | (Course.title.ilike(term)))
            .limit(limit)
        ).all()
    )

    # 3. Exams
    exams = list(
        db.scalars(
            select(Exam)
            .where((Exam.name.ilike(term)) | (Exam.exam_code.ilike(term)))
            .limit(limit)
        ).all()
    )

    # 4. Results (strictly published for Student/Guardian)
    res_stmt = (
        select(Result, Student, Exam)
        .join(Student, Student.id == Result.student_id)
        .join(Exam, Exam.id == Result.exam_id)
        .where(
            (Student.full_name.ilike(term))
            | (Student.roll_number.ilike(term))
            | (Exam.exam_code.ilike(term))
            | (Exam.name.ilike(term))
        )
    )
    if user.is_student():
        res_stmt = res_stmt.where(
            Result.student_id == user.student_id if user.student_id else Result.id.is_(None),
            Result.is_published.is_(True),
        )
    elif user.is_guardian():
        res_stmt = res_stmt.where(
            Result.student_id.in_(user.guardian_student_ids)
            if user.guardian_student_ids
            else Result.id.is_(None),
            Result.is_published.is_(True),
        )
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        res_stmt = res_stmt.where(
            Result.department_id.in_(user.hod_department_ids)
            if user.hod_department_ids
            else Result.id.is_(None)
        )
    elif user.is_faculty() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        res_stmt = res_stmt.where(Result.is_published.is_(True))

    result_rows = db.execute(res_stmt.limit(limit)).all()

    items: list[dict[str, Any]] = []
    student_hits = [
        {
            "id": str(s.id),
            "type": "student",
            "title": s.full_name,
            "subtitle": f"{s.roll_number} ({s.student_uid})",
            "href": f"/students/{s.id}",
        }
        for s in students
    ]
    course_hits = [
        {
            "id": str(c.id),
            "type": "course",
            "title": f"{c.code} — {c.title}",
            "subtitle": f"{c.course_type} | {c.credits} credits",
            "href": "/academic",
        }
        for c in courses
    ]
    exam_hits = [
        {
            "id": str(e.id),
            "type": "exam",
            "title": f"{e.exam_code} — {e.name}",
            "subtitle": f"{e.exam_type} | {e.status}",
            "href": f"/exams/{e.id}",
        }
        for e in exams
    ]
    result_hits = [
        {
            "id": str(r.id),
            "type": "result",
            "title": f"{s.full_name} — {ex.exam_code}",
            "subtitle": f"SGPA {r.sgpa} | {r.result_status}",
            "href": "/results",
        }
        for r, s, ex in result_rows
    ]
    items.extend(student_hits)
    items.extend(course_hits)
    items.extend(exam_hits)
    items.extend(result_hits)

    return {
        "query": q,
        "total": len(items),
        "items": items,
        "groups": {
            "students": student_hits,
            "courses": course_hits,
            "exams": exam_hits,
            "results": result_hits,
        },
    }
