# 03 — Database Entity-Relationship Diagram (ERD)

CampusCore models **40 normalized PostgreSQL tables** (29 core tables specified in `ORIGINAL_REQUEST.md` + 11 supporting tables for fine-grained permissions, auth tokens, guardians, academic history, marks import staging, change history, result revisions, rankings, and async jobs). Auth identities (`auth.users` / `profiles`) remain strictly separated from academic profiles (`students`, `faculty`).

---

## 1. Identity, RBAC & Auth Support (7 Tables)

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "1:1 identity"
    INSTITUTIONS ||--o{ PROFILES : "belongs to"
    PROFILES ||--o{ USER_ROLES : "assigned"
    ROLES ||--o{ USER_ROLES : "role"
    ROLES ||--o{ ROLE_PERMISSIONS : "grants"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "permission"
    DEPARTMENTS ||--o{ USER_ROLES : "optional dept scope"
    PROFILES ||--o{ AUTH_TOKENS : "refresh/verify/reset"
```

---

## 2. Multi-Session Academic Structure (8 Tables)

```mermaid
erDiagram
    INSTITUTIONS ||--o{ DEPARTMENTS : "contains"
    INSTITUTIONS ||--o{ ACADEMIC_YEARS : "sessions"
    ACADEMIC_YEARS ||--o{ SEMESTERS : "contains"
    DEPARTMENTS ||--o{ PROGRAMS : "offers"
    PROGRAMS ||--o{ SEMESTERS : "optional scope"
    PROGRAMS ||--o{ BATCHES : "cohorts"
    BATCHES ||--o{ SECTIONS : "subdivides"
    DEPARTMENTS ||--o{ COURSES : "owns"
    COURSES ||--o{ COURSE_OFFERINGS : "instantiated as"
    SEMESTERS ||--o{ COURSE_OFFERINGS : "term"
    BATCHES ||--o{ COURSE_OFFERINGS : "cohort"
    SECTIONS ||--o{ COURSE_OFFERINGS : "section"
    FACULTY ||--o{ COURSE_OFFERINGS : "teaches"
    GRADE_SCHEMES ||--o{ COURSE_OFFERINGS : "optional scheme"
```

---

## 3. Students, Guardians, Faculty & Enrollments (5 Tables)

```mermaid
erDiagram
    PROFILES ||--o| STUDENTS : "optional login"
    INSTITUTIONS ||--o{ STUDENTS : "enrolls"
    DEPARTMENTS ||--o{ STUDENTS : "dept"
    PROGRAMS ||--o{ STUDENTS : "program"
    BATCHES ||--o{ STUDENTS : "batch"
    SECTIONS ||--o{ STUDENTS : "section"
    STUDENTS ||--o{ STUDENT_GUARDIANS : "linked to"
    PROFILES ||--o{ STUDENT_GUARDIANS : "guardian user"
    STUDENTS ||--o{ STUDENT_ACADEMIC_HISTORY : "progression"
    PROFILES ||--o| FACULTY : "optional login"
    DEPARTMENTS ||--o{ FACULTY : "belongs to"
    STUDENTS ||--o{ ENROLLMENTS : "registers"
    COURSE_OFFERINGS ||--o{ ENROLLMENTS : "roster"
```

---

## 4. Examinations & Marks Staging / Audit (7 Tables)

```mermaid
erDiagram
    EXAMS ||--o{ EXAM_COMPONENTS : "defines"
    COURSE_OFFERINGS ||--o{ EXAM_COMPONENTS : "assessed by"
    FACULTY ||--o{ EXAM_COMPONENTS : "assigned grader"
    EXAMS ||--o{ EXAM_REGISTRATIONS : "registers"
    STUDENTS ||--o{ EXAM_REGISTRATIONS : "candidate"
    COURSE_OFFERINGS ||--o{ EXAM_REGISTRATIONS : "subject"
    EXAM_REGISTRATIONS ||--o{ MARKS : "scores"
    EXAM_COMPONENTS ||--o{ MARKS : "component"
    MARKS ||--o{ MARKS_CHANGE_HISTORY : "immutable log"
    EXAMS ||--o{ MARKS_IMPORT_BATCHES : "bulk upload"
    MARKS_IMPORT_BATCHES ||--o{ MARKS_STAGING_RECORDS : "staged rows"
```

---

## 5. Grading Schemes, Results, Publications & Revisions (6 Tables)

```mermaid
erDiagram
    GRADE_SCHEMES ||--o{ GRADE_BANDS : "gapless 0..100"
    EXAMS ||--o{ RESULT_PUBLICATIONS : "publishes"
    RESULT_PUBLICATIONS ||--o{ RESULTS : "groups"
    STUDENTS ||--o{ RESULTS : "achieves"
    EXAMS ||--o{ RESULTS : "evaluated in"
    GRADE_SCHEMES ||--o{ RESULTS : "applied scheme"
    RESULTS ||--o{ RESULT_SUBJECTS : "subject breakdown"
    COURSE_OFFERINGS ||--o{ RESULT_SUBJECTS : "offering"
    RESULTS ||--o{ RESULT_REVISIONS : "immutable snapshots"
```

---

## 6. Revaluation, Rankings, Async Jobs, Audit, Notifications & Files (7 Tables)

```mermaid
erDiagram
    RESULTS ||--o{ REVALUATION_REQUESTS : "challenged"
    RESULT_SUBJECTS ||--o{ REVALUATION_REQUESTS : "subject"
    REVALUATION_REQUESTS ||--o| RESULT_REVISIONS : "may trigger"
    EXAMS ||--o{ RANKING_RUNS : "merit run"
    RANKING_RUNS ||--o{ RANKING_ENTRIES : "positions"
    STUDENTS ||--o{ RANKING_ENTRIES : "ranked"
    PROFILES ||--o{ ASYNC_JOBS : "requests"
    FILE_ASSETS ||--o| ASYNC_JOBS : "produces"
    PROFILES ||--o{ NOTIFICATIONS : "receives"
    PROFILES ||--o{ AUDIT_LOGS : "actor"
    INSTITUTIONS ||--o{ FILE_ASSETS : "private storage"
```
