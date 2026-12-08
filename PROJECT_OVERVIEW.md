# Project Overview — CampusCore: Academic & Examination Management Suite

## 1. Vision & Problem Statement
Academic institutions frequently struggle with fragmented spreadsheets, manual marks calculation errors, lack of audit trails on grade changes, weak data isolation between departments/students, and opaque result publication workflows. **CampusCore** solves these challenges with a unified, database-driven, auditable Examination Result Processing System engineered as a modular monolith ready to grow into a complete institutional ERP.

## 2. Core User Personas
1. **Super Administrator:** Governs multi-institution/system configuration, role assignments, and platform-wide audit oversight.
2. **College Administrator:** Manages institutional academic calendars, departments, programs, batches, sections, courses, student/faculty directories, and non-superadmin users.
3. **Examination Controller:** Configures examinations, component weightages, grading schemes, verification/locking of marks, result calculation, approval, publication, scheduled releases, post-publication revisions, revaluations, and official merit lists.
4. **Department HOD:** Oversees department students, faculty assignments, marks verification (`SUBMITTED -> VERIFIED`), result previews, revaluation reviews, and departmental analytics.
5. **Faculty:** Enters and imports `DRAFT` marks for assigned course offerings/components, submits finalized marks, and reviews course performance summaries.
6. **Student:** Accesses own profile, exam registrations, published marksheets/transcripts, official toppers, PDF downloads, and revaluation requests.
7. **Guardian:** Views linked verified students' profiles, published results, and marksheets.
8. **Auditor:** Performs independent read-only compliance inspection across audit logs, marks histories, result revisions, and reports.

## 3. Core Functional Scope (Implemented in Phases M1–M8)
- **Configurable Academic Structure:** Multi-session support (`academic_years`, `semesters`, `programs`, `batches`, `sections`, `courses`, `course_offerings`) without hardcoding any single institution's calendar.
- **Student & Faculty Lifecycle:** Directories with search, filtering, sorting, pagination, CSV/Excel import/export, student photographs, guardian verification links, and historical academic progression.
- **Examinations & Marks Processing:** Weighted components (`INTERNAL_ASSESSMENT`, `MID_SEMESTER`, `END_SEMESTER`, `PRACTICAL`, `LABORATORY`, `VIVA`, `PROJECT`), 2-step bulk CSV/Excel staging with atomic validation, and full `marks_change_history`.
- **Decimal Result & Ranking Engines:** Exact Python `Decimal` computations, configurable gapless grading bands, SGPA/CGPA attempt deduplication, transactional `DRAFT -> SUBMITTED -> VERIFIED -> CALCULATED -> APPROVED -> PUBLISHED -> ARCHIVED` lifecycle, immutable post-publication revisions, and 8-scope merit rankings with tie-breaking.
- **Reports & Role Dashboards:** 6 ReportLab PDF templates + CSV/Excel exports via persistent `async_jobs` + signed URLs, paired with custom Recharts dashboards.

## 4. Future ERP Expansion Roadmap
CampusCore's `backend/app/erp_stubs/` registry and normalized foreign-key anchors (`institution_id`, `department_id`, `academic_year_id`, `semester_id`, `student_id`, `faculty_id`, `profile_id`) prepare the platform for nine future ERP modules without architectural rewrites:
- Attendance Management (`attendance`)
- Admissions & Onboarding (`admission`)
- Fee & Accounting (`fee`)
- Academic & Exam Timetable (`timetable`)
- Library & No-Dues (`library`)
- Learning Management System (`learning_management`)
- Student Communication (`student_communication`)
- Faculty Administration (`faculty_administration`)
- Institutional Announcements (`institutional_announcements`)
