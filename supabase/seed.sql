-- supabase/seed.sql
-- Idempotent synthetic development & testing seed data for CampusCore.
-- Known development password for all seeded users: CampusCore#2026

BEGIN;

-- =============================================================================
-- 1. Institution
-- =============================================================================
INSERT INTO public.institutions (
  id, code, name, short_name, address, contact_email, contact_phone, website, grading_policy_notes, is_active
) VALUES (
  '10000000-0000-4000-8000-000000000001',
  'CCIT',
  'CampusCore Institute of Technology',
  'CCIT',
  '100 University Avenue, Knowledge Park, Bengaluru 560001',
  'registrar@campuscore.edu',
  '+91-80-4000-1000',
  'https://campuscore.edu',
  '10-point absolute grading scheme with ROUND_HALF_UP precision to 2 decimal places.',
  true
) ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 2. Roles (8 System Roles)
-- =============================================================================
INSERT INTO public.roles (id, name, slug, description, is_system) VALUES
  ('20000000-0000-4000-8000-000000000001', 'Super Administrator', 'super_administrator', 'Global platform administrator with full system access.', true),
  ('20000000-0000-4000-8000-000000000002', 'College Administrator', 'college_administrator', 'Institutional administrator managing academic structure, users, and directories.', true),
  ('20000000-0000-4000-8000-000000000003', 'Examination Controller', 'examination_controller', 'Controller of examinations overseeing exams, verification, locking, results, and publications.', true),
  ('20000000-0000-4000-8000-000000000004', 'Department HOD', 'department_hod', 'Head of Department scoped to assigned department(s).', true),
  ('20000000-0000-4000-8000-000000000005', 'Faculty', 'faculty', 'Teaching faculty scoped to assigned course offerings and exam components.', true),
  ('20000000-0000-4000-8000-000000000006', 'Student', 'student', 'Enrolled student with isolated access to own profile and published results.', true),
  ('20000000-0000-4000-8000-000000000007', 'Guardian', 'guardian', 'Verified parent/guardian with read-only access to linked students.', true),
  ('20000000-0000-4000-8000-000000000008', 'Auditor', 'auditor', 'Read-only compliance auditor across institutional records and audit logs.', true)
ON CONFLICT (name) DO NOTHING;

-- =============================================================================
-- 3. Granular Permissions
-- =============================================================================
INSERT INTO public.permissions (code, module, description) VALUES
  ('users.read', 'users', 'View users and role assignments'),
  ('users.manage', 'users', 'Create, update, suspend users and manage non-superadmin roles'),
  ('roles.assign', 'users', 'Assign or revoke user roles'),
  ('audit.read', 'audit', 'View immutable system audit logs'),
  ('academic.read', 'academic', 'View institutions, departments, programs, sessions, courses, and offerings'),
  ('academic.manage', 'academic', 'Create and update academic structure entities'),
  ('students.read', 'students', 'View student directory and profiles within scope'),
  ('students.create', 'students', 'Create student records'),
  ('students.update', 'students', 'Update student records and academic progression'),
  ('students.archive', 'students', 'Archive student records'),
  ('students.import', 'students', 'Bulk import student records'),
  ('students.export', 'students', 'Export student directory data'),
  ('faculty.read', 'faculty', 'View faculty directory and course assignments'),
  ('faculty.create', 'faculty', 'Create faculty records'),
  ('faculty.update', 'faculty', 'Update faculty records and assignments'),
  ('faculty.archive', 'faculty', 'Archive faculty records'),
  ('faculty.import', 'faculty', 'Bulk import faculty records'),
  ('faculty.export', 'faculty', 'Export faculty directory data'),
  ('exams.read', 'exams', 'View examinations, components, and registrations'),
  ('exams.manage', 'exams', 'Create and configure examinations, components, and registrations'),
  ('marks.read', 'marks', 'View marks and marks change history within scope'),
  ('marks.enter', 'marks', 'Enter and save draft marks within assigned scope'),
  ('marks.import', 'marks', 'Upload, stage, preview, and commit bulk marks imports'),
  ('marks.submit', 'marks', 'Submit draft marks for verification'),
  ('marks.verify', 'marks', 'Verify submitted marks within scope'),
  ('marks.lock', 'marks', 'Lock verified marks'),
  ('marks.correct', 'marks', 'Perform audited controlled marks corrections'),
  ('results.read', 'results', 'View results within role and publication scope'),
  ('results.preview', 'results', 'Run non-persistent result calculation previews'),
  ('results.calculate', 'results', 'Calculate and persist draft/calculated results'),
  ('results.verify', 'results', 'Verify result batches prior to approval'),
  ('results.approve', 'results', 'Approve calculated results and lock marks'),
  ('results.publish', 'results', 'Publish approved results and trigger scheduled releases'),
  ('results.revise', 'results', 'Create audited post-publication result revisions'),
  ('results.archive', 'results', 'Archive published result batches'),
  ('rankings.read', 'rankings', 'View official rankings and merit lists'),
  ('rankings.preview', 'rankings', 'Compute non-official ranking previews'),
  ('rankings.compute', 'rankings', 'Compute and persist official ranking runs'),
  ('revaluation.read', 'revaluation', 'View revaluation and correction requests'),
  ('revaluation.create', 'revaluation', 'Submit revaluation requests for own published subjects'),
  ('revaluation.review', 'revaluation', 'Review revaluation requests'),
  ('revaluation.approve', 'revaluation', 'Approve or reject revaluation requests'),
  ('revaluation.apply', 'revaluation', 'Apply approved revaluation changes as audited revisions'),
  ('reports.generate', 'reports', 'Generate PDF reports and CSV/Excel exports'),
  ('reports.download', 'reports', 'Download generated reports via signed URLs'),
  ('notifications.read', 'notifications', 'Read and acknowledge own notifications')
ON CONFLICT (code) DO NOTHING;

-- Map permissions to roles cleanly
-- Super Administrator: all permissions
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
CROSS JOIN public.permissions p
WHERE r.name = 'Super Administrator'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- College Administrator
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'users.read', 'users.manage', 'roles.assign', 'audit.read',
  'academic.read', 'academic.manage',
  'students.read', 'students.create', 'students.update', 'students.archive', 'students.import', 'students.export',
  'faculty.read', 'faculty.create', 'faculty.update', 'faculty.archive', 'faculty.import', 'faculty.export',
  'exams.read', 'exams.manage', 'marks.read', 'results.read', 'rankings.read', 'revaluation.read',
  'reports.generate', 'reports.download', 'notifications.read'
)
WHERE r.name = 'College Administrator'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Examination Controller
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'academic.read', 'students.read', 'faculty.read',
  'exams.read', 'exams.manage',
  'marks.read', 'marks.verify', 'marks.lock', 'marks.correct',
  'results.read', 'results.preview', 'results.calculate', 'results.verify',
  'results.approve', 'results.publish', 'results.revise', 'results.archive',
  'rankings.read', 'rankings.preview', 'rankings.compute',
  'revaluation.read', 'revaluation.review', 'revaluation.approve', 'revaluation.apply',
  'reports.generate', 'reports.download', 'notifications.read'
)
WHERE r.name = 'Examination Controller'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Department HOD
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'academic.read',
  'students.read', 'students.create', 'students.update', 'students.export',
  'faculty.read', 'faculty.create', 'faculty.update', 'faculty.export',
  'exams.read', 'marks.read', 'marks.verify',
  'results.read', 'results.preview', 'results.verify',
  'rankings.read', 'rankings.preview',
  'revaluation.read', 'revaluation.review',
  'reports.generate', 'reports.download', 'notifications.read'
)
WHERE r.name = 'Department HOD'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Faculty
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'academic.read', 'students.read', 'faculty.read', 'exams.read',
  'marks.read', 'marks.enter', 'marks.import', 'marks.submit',
  'results.read', 'reports.generate', 'reports.download', 'notifications.read'
)
WHERE r.name = 'Faculty'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Student
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'academic.read', 'students.read', 'exams.read', 'results.read',
  'rankings.read', 'revaluation.read', 'revaluation.create',
  'reports.download', 'notifications.read'
)
WHERE r.name = 'Student'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Guardian
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'academic.read', 'students.read', 'results.read',
  'rankings.read', 'reports.download', 'notifications.read'
)
WHERE r.name = 'Guardian'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Auditor
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code IN (
  'audit.read', 'academic.read', 'students.read', 'faculty.read',
  'exams.read', 'marks.read', 'results.read', 'rankings.read',
  'revaluation.read', 'reports.download', 'notifications.read'
)
WHERE r.name = 'Auditor'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- =============================================================================
-- 4. Synthetic Auth Users & Profiles (Password: CampusCore#2026)
-- =============================================================================
INSERT INTO auth.users (id, email, encrypted_password, email_confirmed_at, raw_app_meta_data, raw_user_meta_data) VALUES
  ('30000000-0000-4000-8000-000000000001', 'superadmin@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Dr. Aarav Mehta"}'),
  ('30000000-0000-4000-8000-000000000002', 'admin@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Priya Nair"}'),
  ('30000000-0000-4000-8000-000000000003', 'controller@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Prof. Rajesh Kulkarni"}'),
  ('30000000-0000-4000-8000-000000000004', 'hod.cse@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Dr. Sunita Deshmukh"}'),
  ('30000000-0000-4000-8000-000000000005', 'faculty.cse@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Prof. Vikram Iyer"}'),
  ('30000000-0000-4000-8000-000000000006', 'student1@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Ananya Sharma"}'),
  ('30000000-0000-4000-8000-000000000007', 'student2@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Rohan Verma"}'),
  ('30000000-0000-4000-8000-000000000008', 'student3@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Kabir Patel"}'),
  ('30000000-0000-4000-8000-000000000009', 'student4.ece@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Meera Krishnan"}'),
  ('30000000-0000-4000-8000-000000000010', 'guardian1@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Sanjay Sharma"}'),
  ('30000000-0000-4000-8000-000000000011', 'auditor@campuscore.edu', crypt('CampusCore#2026', gen_salt('bf', 10)), now(), '{"provider":"email"}', '{"full_name":"Kavita Rao"}')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.profiles (id, institution_id, email, full_name, phone, status, email_verified, preferred_theme) VALUES
  ('30000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', 'superadmin@campuscore.edu', 'Dr. Aarav Mehta', '+91-9800000001', 'ACTIVE', true, 'system'),
  ('30000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', 'admin@campuscore.edu', 'Priya Nair', '+91-9800000002', 'ACTIVE', true, 'light'),
  ('30000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', 'controller@campuscore.edu', 'Prof. Rajesh Kulkarni', '+91-9800000003', 'ACTIVE', true, 'light'),
  ('30000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', 'hod.cse@campuscore.edu', 'Dr. Sunita Deshmukh', '+91-9800000004', 'ACTIVE', true, 'light'),
  ('30000000-0000-4000-8000-000000000005', '10000000-0000-4000-8000-000000000001', 'faculty.cse@campuscore.edu', 'Prof. Vikram Iyer', '+91-9800000005', 'ACTIVE', true, 'light'),
  ('30000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', 'student1@campuscore.edu', 'Ananya Sharma', '+91-9800000006', 'ACTIVE', true, 'system'),
  ('30000000-0000-4000-8000-000000000007', '10000000-0000-4000-8000-000000000001', 'student2@campuscore.edu', 'Rohan Verma', '+91-9800000007', 'ACTIVE', true, 'system'),
  ('30000000-0000-4000-8000-000000000008', '10000000-0000-4000-8000-000000000001', 'student3@campuscore.edu', 'Kabir Patel', '+91-9800000008', 'ACTIVE', true, 'system'),
  ('30000000-0000-4000-8000-000000000009', '10000000-0000-4000-8000-000000000001', 'student4.ece@campuscore.edu', 'Meera Krishnan', '+91-9800000009', 'ACTIVE', true, 'system'),
  ('30000000-0000-4000-8000-000000000010', '10000000-0000-4000-8000-000000000001', 'guardian1@campuscore.edu', 'Sanjay Sharma', '+91-9800000010', 'ACTIVE', true, 'light'),
  ('30000000-0000-4000-8000-000000000011', '10000000-0000-4000-8000-000000000001', 'auditor@campuscore.edu', 'Kavita Rao', '+91-9800000011', 'ACTIVE', true, 'light')
ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 5. Academic Structure: Departments, Programs, Sessions, Semesters, Batches, Sections
-- =============================================================================
INSERT INTO public.departments (id, institution_id, code, name, hod_profile_id, is_active) VALUES
  ('40000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', 'CSE', 'Computer Science & Engineering', '30000000-0000-4000-8000-000000000004', true),
  ('40000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', 'ECE', 'Electronics & Communication Engineering', NULL, true)
ON CONFLICT (id) DO NOTHING;

-- User Role Assignments
INSERT INTO public.user_roles (id, profile_id, role_id, institution_id, department_id, assigned_by, is_active) VALUES
  ('50000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000001', true),
  ('50000000-0000-4000-8000-000000000002', '30000000-0000-4000-8000-000000000002', '20000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000001', true),
  ('50000000-0000-4000-8000-000000000003', '30000000-0000-4000-8000-000000000003', '20000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000001', true),
  ('50000000-0000-4000-8000-000000000004', '30000000-0000-4000-8000-000000000004', '20000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', true),
  ('50000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '20000000-0000-4000-8000-000000000005', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000001', true),
  ('50000000-0000-4000-8000-000000000006', '30000000-0000-4000-8000-000000000006', '20000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000002', true),
  ('50000000-0000-4000-8000-000000000007', '30000000-0000-4000-8000-000000000007', '20000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000002', true),
  ('50000000-0000-4000-8000-000000000008', '30000000-0000-4000-8000-000000000008', '20000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000002', true),
  ('50000000-0000-4000-8000-000000000009', '30000000-0000-4000-8000-000000000009', '20000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000002', true),
  ('50000000-0000-4000-8000-000000000010', '30000000-0000-4000-8000-000000000010', '20000000-0000-4000-8000-000000000007', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000002', true),
  ('50000000-0000-4000-8000-000000000011', '30000000-0000-4000-8000-000000000011', '20000000-0000-4000-8000-000000000008', '10000000-0000-4000-8000-000000000001', NULL, '30000000-0000-4000-8000-000000000001', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.programs (id, institution_id, department_id, code, name, degree_type, duration_semesters, total_credits, is_active) VALUES
  ('41000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'BTECH-CSE', 'B.Tech Computer Science & Engineering', 'UG', 8, 160.00, true),
  ('41000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'MTECH-CSE', 'M.Tech Computer Science & Engineering', 'PG', 4, 80.00, true),
  ('41000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000002', 'BTECH-ECE', 'B.Tech Electronics & Communication Engineering', 'UG', 8, 160.00, true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.academic_years (id, institution_id, name, code, start_date, end_date, is_current, is_active) VALUES
  ('42000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '2024-2025', 'AY2024-25', '2024-08-01', '2025-06-30', false, true),
  ('42000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '2025-2026', 'AY2025-26', '2025-08-01', '2026-06-30', true, true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.semesters (id, institution_id, academic_year_id, program_id, semester_number, name, start_date, end_date, status) VALUES
  ('43000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', NULL, 1, 'Semester 1 (Odd 2024)', '2024-08-01', '2024-12-20', 'CLOSED'),
  ('43000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', NULL, 2, 'Semester 2 (Even 2025)', '2025-01-10', '2025-05-30', 'CLOSED'),
  ('43000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', NULL, 3, 'Semester 3 (Odd 2025)', '2025-08-01', '2025-12-22', 'ACTIVE'),
  ('43000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', NULL, 4, 'Semester 4 (Even 2026)', '2026-01-12', '2026-05-30', 'PLANNED')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.batches (id, institution_id, program_id, name, admission_year, is_active) VALUES
  ('44000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '2024-2028', 2024, true),
  ('44000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000003', '2024-2028', 2024, true),
  ('44000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000002', '2025-2027', 2025, true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.sections (id, batch_id, name, capacity, is_active) VALUES
  ('45000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', 'A', 60, true),
  ('45000000-0000-4000-8000-000000000002', '44000000-0000-4000-8000-000000000001', 'B', 60, true),
  ('45000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000002', 'A', 60, true),
  ('45000000-0000-4000-8000-000000000004', '44000000-0000-4000-8000-000000000003', 'A', 30, true)
ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 6. Grade Schemes & Gapless Grade Bands [0.00, 100.00]
-- =============================================================================
INSERT INTO public.grade_schemes (id, institution_id, program_id, academic_year_id, name, code, version, rounding_scale, rounding_mode, pass_percentage, is_default, is_active) VALUES
  ('60000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', NULL, NULL, 'UG 10-Point Grading Scheme v1', 'UG-10PT', 1, 2, 'ROUND_HALF_UP', 40.00, true, true),
  ('60000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000002', NULL, 'PG 10-Point Grading Scheme v1', 'PG-10PT', 1, 2, 'ROUND_HALF_UP', 50.00, false, true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.grade_bands (id, grade_scheme_id, min_percentage, max_percentage, grade_letter, grade_point, is_pass, remarks, display_order) VALUES
  -- UG 10-Point Scheme (gapless [0.00, 100.00])
  ('61000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', 90.00, 100.00, 'O', 10.00, true, 'Outstanding', 1),
  ('61000000-0000-4000-8000-000000000002', '60000000-0000-4000-8000-000000000001', 80.00, 89.99, 'A+', 9.00, true, 'Excellent', 2),
  ('61000000-0000-4000-8000-000000000003', '60000000-0000-4000-8000-000000000001', 70.00, 79.99, 'A', 8.00, true, 'Very Good', 3),
  ('61000000-0000-4000-8000-000000000004', '60000000-0000-4000-8000-000000000001', 60.00, 69.99, 'B+', 7.00, true, 'Good', 4),
  ('61000000-0000-4000-8000-000000000005', '60000000-0000-4000-8000-000000000001', 50.00, 59.99, 'B', 6.00, true, 'Above Average', 5),
  ('61000000-0000-4000-8000-000000000006', '60000000-0000-4000-8000-000000000001', 45.00, 49.99, 'C', 5.00, true, 'Average', 6),
  ('61000000-0000-4000-8000-000000000007', '60000000-0000-4000-8000-000000000001', 40.00, 44.99, 'P', 4.00, true, 'Pass', 7),
  ('61000000-0000-4000-8000-000000000008', '60000000-0000-4000-8000-000000000001', 0.00, 39.99, 'F', 0.00, false, 'Fail', 8),
  -- PG 10-Point Scheme (gapless [0.00, 100.00])
  ('61000000-0000-4000-8000-000000000009', '60000000-0000-4000-8000-000000000002', 90.00, 100.00, 'O', 10.00, true, 'Outstanding', 1),
  ('61000000-0000-4000-8000-000000000010', '60000000-0000-4000-8000-000000000002', 80.00, 89.99, 'A+', 9.00, true, 'Excellent', 2),
  ('61000000-0000-4000-8000-000000000011', '60000000-0000-4000-8000-000000000002', 70.00, 79.99, 'A', 8.00, true, 'Very Good', 3),
  ('61000000-0000-4000-8000-000000000012', '60000000-0000-4000-8000-000000000002', 60.00, 69.99, 'B+', 7.00, true, 'Good', 4),
  ('61000000-0000-4000-8000-000000000013', '60000000-0000-4000-8000-000000000002', 50.00, 59.99, 'B', 6.00, true, 'Pass', 5),
  ('61000000-0000-4000-8000-000000000014', '60000000-0000-4000-8000-000000000002', 0.00, 49.99, 'F', 0.00, false, 'Fail', 6)
ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 7. Courses, Faculty, Students, Guardians & Course Offerings
-- =============================================================================
INSERT INTO public.faculty (id, institution_id, profile_id, faculty_code, full_name, email, phone, department_id, designation, qualification, account_status, is_archived) VALUES
  ('70000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000005', 'FAC-CSE-001', 'Prof. Vikram Iyer', 'faculty.cse@campuscore.edu', '+91-9800000005', '40000000-0000-4000-8000-000000000001', 'Associate Professor', 'M.Tech, Ph.D. (CSE)', 'ACTIVE', false)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.courses (id, institution_id, department_id, code, title, credits, course_type, max_marks, passing_percentage, is_active) VALUES
  ('46000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS201', 'Data Structures & Algorithms', 4.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS202', 'Discrete Mathematics', 3.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS203', 'Digital Logic Design', 3.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS204', 'Data Structures Lab', 2.00, 'LAB', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000005', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS301', 'Database Management Systems', 4.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS302', 'Operating Systems', 4.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000007', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS303', 'Computer Networks', 3.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000008', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'CS304', 'DBMS & OS Lab', 2.00, 'LAB', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000009', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000002', 'EC301', 'Analog & Digital Communication', 4.00, 'CORE', 100.00, 40.00, true),
  ('46000000-0000-4000-8000-000000000010', '10000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000002', 'EC302', 'Microprocessors & Interfacing', 3.00, 'CORE', 100.00, 40.00, true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.course_offerings (id, institution_id, course_id, department_id, program_id, academic_year_id, semester_id, batch_id, section_id, faculty_id, grade_scheme_id, is_active) VALUES
  -- Historical AY 2024-2025 Sem 2 (CSE)
  ('47000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000002', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000003', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000004', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  -- Active AY 2025-2026 Sem 3 (CSE - assigned to faculty.cse)
  ('47000000-0000-4000-8000-000000000005', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000005', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000006', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000006', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000007', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000007', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000008', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000008', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', '70000000-0000-4000-8000-000000000001', '60000000-0000-4000-8000-000000000001', true),
  -- Active AY 2025-2026 Sem 3 (ECE - NOT assigned to faculty.cse)
  ('47000000-0000-4000-8000-000000000009', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000009', '40000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000003', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000002', '45000000-0000-4000-8000-000000000003', NULL, '60000000-0000-4000-8000-000000000001', true),
  ('47000000-0000-4000-8000-000000000010', '10000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000010', '40000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000003', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000002', '45000000-0000-4000-8000-000000000003', NULL, '60000000-0000-4000-8000-000000000001', true)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.students (
  id, institution_id, profile_id, student_uid, registration_number, roll_number, full_name, email, phone,
  date_of_birth, gender, department_id, program_id, academic_year_id, current_semester_id, batch_id, section_id,
  enrollment_status, admission_date, is_archived
) VALUES
  ('71000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000006', 'CCIT-2024-CSE-001', 'REG-2024-0001', '24CSE001', 'Ananya Sharma', 'student1@campuscore.edu', '+91-9800000006', '2006-03-14', 'Female', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ACTIVE', '2024-08-01', false),
  ('71000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000007', 'CCIT-2024-CSE-002', 'REG-2024-0002', '24CSE002', 'Rohan Verma', 'student2@campuscore.edu', '+91-9800000007', '2006-05-22', 'Male', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ACTIVE', '2024-08-01', false),
  ('71000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000008', 'CCIT-2024-CSE-003', 'REG-2024-0003', '24CSE003', 'Kabir Patel', 'student3@campuscore.edu', '+91-9800000008', '2006-07-09', 'Male', '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ACTIVE', '2024-08-01', false),
  ('71000000-0000-4000-8000-000000000004', '10000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000009', 'CCIT-2024-ECE-001', 'REG-2024-0101', '24ECE001', 'Meera Krishnan', 'student4.ece@campuscore.edu', '+91-9800000009', '2006-09-18', 'Female', '40000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000003', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000002', '45000000-0000-4000-8000-000000000003', 'ACTIVE', '2024-08-01', false)
ON CONFLICT (id) DO NOTHING;

-- Verified guardian link: guardian1 -> student1 ONLY
INSERT INTO public.student_guardians (id, student_id, guardian_profile_id, relationship, is_verified) VALUES
  ('72000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000010', 'FATHER', true)
ON CONFLICT (id) DO NOTHING;

-- Academic history rows for historical Sem 2 and current Sem 3
INSERT INTO public.student_academic_history (id, student_id, academic_year_id, semester_id, program_id, batch_id, section_id, progression_status, remarks, recorded_by) VALUES
  ('73000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'PROMOTED', 'Promoted to Semester 3', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000002', '71000000-0000-4000-8000-000000000002', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'PROMOTED', 'Promoted to Semester 3', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000003', '71000000-0000-4000-8000-000000000003', '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'PROMOTED', 'Promoted to Semester 3', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000004', '71000000-0000-4000-8000-000000000001', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ENROLLED', 'Semester 3 Regular Enrollment', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000005', '71000000-0000-4000-8000-000000000002', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ENROLLED', 'Semester 3 Regular Enrollment', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000006', '71000000-0000-4000-8000-000000000003', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '41000000-0000-4000-8000-000000000001', '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001', 'ENROLLED', 'Semester 3 Regular Enrollment', '30000000-0000-4000-8000-000000000002'),
  ('73000000-0000-4000-8000-000000000007', '71000000-0000-4000-8000-000000000004', '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003', '41000000-0000-4000-8000-000000000003', '44000000-0000-4000-8000-000000000002', '45000000-0000-4000-8000-000000000003', 'ENROLLED', 'Semester 3 Regular Enrollment', '30000000-0000-4000-8000-000000000002')
ON CONFLICT (id) DO NOTHING;

-- Enrollments: CSE Sem 2 (completed), CSE Sem 3 (enrolled), ECE Sem 3 (enrolled)
INSERT INTO public.enrollments (student_id, course_offering_id, academic_year_id, semester_id, enrollment_type, status)
SELECT s.id, co.id, co.academic_year_id, co.semester_id, 'REGULAR', 'COMPLETED'
FROM public.students s
JOIN public.course_offerings co ON co.department_id = s.department_id
WHERE s.id IN (
  '71000000-0000-4000-8000-000000000001',
  '71000000-0000-4000-8000-000000000002',
  '71000000-0000-4000-8000-000000000003'
)
AND co.semester_id = '43000000-0000-4000-8000-000000000002'
ON CONFLICT (student_id, course_offering_id) DO NOTHING;

INSERT INTO public.enrollments (student_id, course_offering_id, academic_year_id, semester_id, enrollment_type, status)
SELECT s.id, co.id, co.academic_year_id, co.semester_id, 'REGULAR', 'ENROLLED'
FROM public.students s
JOIN public.course_offerings co ON co.department_id = s.department_id
WHERE co.semester_id = '43000000-0000-4000-8000-000000000003'
ON CONFLICT (student_id, course_offering_id) DO NOTHING;

-- =============================================================================
-- 8. Historical 2024-2025 Exam (ENDSEM-MAY25), Marks & Published Results
-- =============================================================================
INSERT INTO public.exams (
  id, institution_id, name, exam_code, exam_type, academic_year_id, semester_id,
  department_id, program_id, marks_entry_deadline, eligibility_min_attendance_pct, status, created_by
) VALUES (
  '80000000-0000-4000-8000-000000000001',
  '10000000-0000-4000-8000-000000000001',
  'End Semester Exam May 2025',
  'ENDSEM-MAY25',
  'END_SEM',
  '42000000-0000-4000-8000-000000000001',
  '43000000-0000-4000-8000-000000000002',
  '40000000-0000-4000-8000-000000000001',
  '41000000-0000-4000-8000-000000000001',
  '2025-05-25T18:00:00Z',
  75.00,
  'COMPLETED',
  '30000000-0000-4000-8000-000000000003'
) ON CONFLICT (id) DO NOTHING;

-- Components for ENDSEM-MAY25 (IA 30 + EndSem 70)
INSERT INTO public.exam_components (id, exam_id, course_offering_id, component_type, name, max_marks, passing_marks, weight_percentage, is_mandatory_to_pass, assigned_faculty_id, display_order) VALUES
  ('81000000-0000-4000-8000-000000000001', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000001', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('81000000-0000-4000-8000-000000000002', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000001', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  ('81000000-0000-4000-8000-000000000003', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000002', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('81000000-0000-4000-8000-000000000004', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000002', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  ('81000000-0000-4000-8000-000000000005', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000003', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('81000000-0000-4000-8000-000000000006', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000003', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  ('81000000-0000-4000-8000-000000000007', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000004', 'INTERNAL_ASSESSMENT', 'Lab Continuous Eval', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('81000000-0000-4000-8000-000000000008', '80000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000004', 'LABORATORY', 'Lab Practical Exam', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2)
ON CONFLICT (id) DO NOTHING;

-- Registrations for ENDSEM-MAY25
INSERT INTO public.exam_registrations (id, exam_id, student_id, course_offering_id, hall_ticket_number, is_eligible, registration_status) VALUES
  -- student1
  ('82000000-0000-4000-8000-000000000001', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000001', 'HT-2505-001', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000002', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000002', 'HT-2505-001', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000003', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000003', 'HT-2505-001', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000004', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000004', 'HT-2505-001', true, 'REGISTERED'),
  -- student2
  ('82000000-0000-4000-8000-000000000005', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000001', 'HT-2505-002', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000006', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000002', 'HT-2505-002', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000007', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000003', 'HT-2505-002', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000008', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000004', 'HT-2505-002', true, 'REGISTERED'),
  -- student3
  ('82000000-0000-4000-8000-000000000009', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000001', 'HT-2505-003', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000010', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000002', 'HT-2505-003', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000011', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000003', 'HT-2505-003', true, 'REGISTERED'),
  ('82000000-0000-4000-8000-000000000012', '80000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000004', 'HT-2505-003', true, 'REGISTERED')
ON CONFLICT (id) DO NOTHING;

-- Locked Marks for ENDSEM-MAY25
INSERT INTO public.marks (
  id, exam_registration_id, exam_component_id, marks_obtained, is_absent, workflow_status,
  entered_by, submitted_by, submitted_at, verified_by, verified_at, locked_by, locked_at
) VALUES
  -- student1: 91, 82, 82, 90
  ('83000000-0000-4000-8000-000000000001', '82000000-0000-4000-8000-000000000001', '81000000-0000-4000-8000-000000000001', 27.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000002', '82000000-0000-4000-8000-000000000001', '81000000-0000-4000-8000-000000000002', 64.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000003', '82000000-0000-4000-8000-000000000002', '81000000-0000-4000-8000-000000000003', 25.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000004', '82000000-0000-4000-8000-000000000002', '81000000-0000-4000-8000-000000000004', 57.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000005', '82000000-0000-4000-8000-000000000003', '81000000-0000-4000-8000-000000000005', 24.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000006', '82000000-0000-4000-8000-000000000003', '81000000-0000-4000-8000-000000000006', 58.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000007', '82000000-0000-4000-8000-000000000004', '81000000-0000-4000-8000-000000000007', 27.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000008', '82000000-0000-4000-8000-000000000004', '81000000-0000-4000-8000-000000000008', 63.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  -- student2: 90, 81, 81, 91
  ('83000000-0000-4000-8000-000000000009', '82000000-0000-4000-8000-000000000005', '81000000-0000-4000-8000-000000000001', 26.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000010', '82000000-0000-4000-8000-000000000005', '81000000-0000-4000-8000-000000000002', 64.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000011', '82000000-0000-4000-8000-000000000006', '81000000-0000-4000-8000-000000000003', 25.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000012', '82000000-0000-4000-8000-000000000006', '81000000-0000-4000-8000-000000000004', 56.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000013', '82000000-0000-4000-8000-000000000007', '81000000-0000-4000-8000-000000000005', 24.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000014', '82000000-0000-4000-8000-000000000007', '81000000-0000-4000-8000-000000000006', 57.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000015', '82000000-0000-4000-8000-000000000008', '81000000-0000-4000-8000-000000000007', 27.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000016', '82000000-0000-4000-8000-000000000008', '81000000-0000-4000-8000-000000000008', 64.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  -- student3: 74, 70, 65, 80
  ('83000000-0000-4000-8000-000000000017', '82000000-0000-4000-8000-000000000009', '81000000-0000-4000-8000-000000000001', 22.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000018', '82000000-0000-4000-8000-000000000009', '81000000-0000-4000-8000-000000000002', 52.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000019', '82000000-0000-4000-8000-000000000010', '81000000-0000-4000-8000-000000000003', 21.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000020', '82000000-0000-4000-8000-000000000010', '81000000-0000-4000-8000-000000000004', 49.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000021', '82000000-0000-4000-8000-000000000011', '81000000-0000-4000-8000-000000000005', 20.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000022', '82000000-0000-4000-8000-000000000011', '81000000-0000-4000-8000-000000000006', 45.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000023', '82000000-0000-4000-8000-000000000012', '81000000-0000-4000-8000-000000000007', 24.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z'),
  ('83000000-0000-4000-8000-000000000024', '82000000-0000-4000-8000-000000000012', '81000000-0000-4000-8000-000000000008', 56.00, false, 'LOCKED', '30000000-0000-4000-8000-000000000005', '30000000-0000-4000-8000-000000000005', '2025-05-26T10:00:00Z', '30000000-0000-4000-8000-000000000004', '2025-05-27T10:00:00Z', '30000000-0000-4000-8000-000000000003', '2025-05-28T10:00:00Z')
ON CONFLICT (id) DO NOTHING;

-- Published Historical Result Publication
INSERT INTO public.result_publications (
  id, institution_id, exam_id, academic_year_id, semester_id, department_id, program_id,
  title, lifecycle_status, published_at, approved_by, published_by, notes
) VALUES (
  '84000000-0000-4000-8000-000000000001',
  '10000000-0000-4000-8000-000000000001',
  '80000000-0000-4000-8000-000000000001',
  '42000000-0000-4000-8000-000000000001',
  '43000000-0000-4000-8000-000000000002',
  '40000000-0000-4000-8000-000000000001',
  '41000000-0000-4000-8000-000000000001',
  'B.Tech CSE Semester 2 (May 2025) Official Results',
  'PUBLISHED',
  '2025-06-01T09:00:00Z',
  '30000000-0000-4000-8000-000000000003',
  '30000000-0000-4000-8000-000000000003',
  'Historical published batch for CGPA, transcripts, rankings, and revision testing.'
) ON CONFLICT (id) DO NOTHING;

-- Published Results for student1, student2, student3
INSERT INTO public.results (
  id, institution_id, student_id, exam_id, academic_year_id, semester_id, department_id, program_id, batch_id, section_id,
  publication_id, total_marks_obtained, max_total_marks, percentage, sgpa, cgpa, credits_attempted, credits_earned,
  backlog_count, result_status, lifecycle_status, is_published, published_at, calculation_version,
  grading_scheme_id, grading_scheme_version, calculated_at, academic_context, current_revision_no
) VALUES
  (
    '85000000-0000-4000-8000-000000000001', '10000000-0000-4000-8000-000000000001',
    '71000000-0000-4000-8000-000000000001', '80000000-0000-4000-8000-000000000001',
    '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002',
    '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001',
    '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001',
    '84000000-0000-4000-8000-000000000001', 345.00, 400.00, 86.25, 9.50, 9.50, 12.00, 12.00,
    0, 'PASS', 'PUBLISHED', true, '2025-06-01T09:00:00Z', '1.0.0',
    '60000000-0000-4000-8000-000000000001', 1, '2025-05-30T12:00:00Z',
    '{"academic_year":"2024-2025","semester_number":2,"program":"B.Tech CSE","section":"A"}', 1
  ),
  (
    '85000000-0000-4000-8000-000000000002', '10000000-0000-4000-8000-000000000001',
    '71000000-0000-4000-8000-000000000002', '80000000-0000-4000-8000-000000000001',
    '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002',
    '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001',
    '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001',
    '84000000-0000-4000-8000-000000000001', 343.00, 400.00, 85.75, 9.50, 9.50, 12.00, 12.00,
    0, 'PASS', 'PUBLISHED', true, '2025-06-01T09:00:00Z', '1.0.0',
    '60000000-0000-4000-8000-000000000001', 1, '2025-05-30T12:00:00Z',
    '{"academic_year":"2024-2025","semester_number":2,"program":"B.Tech CSE","section":"A"}', 1
  ),
  (
    '85000000-0000-4000-8000-000000000003', '10000000-0000-4000-8000-000000000001',
    '71000000-0000-4000-8000-000000000003', '80000000-0000-4000-8000-000000000001',
    '42000000-0000-4000-8000-000000000001', '43000000-0000-4000-8000-000000000002',
    '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001',
    '44000000-0000-4000-8000-000000000001', '45000000-0000-4000-8000-000000000001',
    '84000000-0000-4000-8000-000000000001', 289.00, 400.00, 72.25, 7.92, 7.92, 12.00, 12.00,
    0, 'PASS', 'PUBLISHED', true, '2025-06-01T09:00:00Z', '1.0.0',
    '60000000-0000-4000-8000-000000000001', 1, '2025-05-30T12:00:00Z',
    '{"academic_year":"2024-2025","semester_number":2,"program":"B.Tech CSE","section":"A"}', 1
  )
ON CONFLICT (id) DO NOTHING;

-- Result Subjects for ENDSEM-MAY25
INSERT INTO public.result_subjects (
  id, result_id, course_offering_id, course_id, exam_registration_id,
  raw_marks_obtained, raw_max_marks, weighted_percentage, grade_letter, grade_point,
  credits, credits_earned, component_breakdown, subject_status, is_backlog
) VALUES
  -- student1
  ('86000000-0000-4000-8000-000000000001', '85000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000001', '82000000-0000-4000-8000-000000000001', 91.00, 100.00, 91.00, 'O', 10.00, 4.00, 4.00, '[{"component":"Internal Assessment","marks":27,"max":30},{"component":"End Semester Theory","marks":64,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000002', '85000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000002', '46000000-0000-4000-8000-000000000002', '82000000-0000-4000-8000-000000000002', 82.00, 100.00, 82.00, 'A+', 9.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":25,"max":30},{"component":"End Semester Theory","marks":57,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000003', '85000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000003', '46000000-0000-4000-8000-000000000003', '82000000-0000-4000-8000-000000000003', 82.00, 100.00, 82.00, 'A+', 9.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":24,"max":30},{"component":"End Semester Theory","marks":58,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000004', '85000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000004', '46000000-0000-4000-8000-000000000004', '82000000-0000-4000-8000-000000000004', 90.00, 100.00, 90.00, 'O', 10.00, 2.00, 2.00, '[{"component":"Lab Continuous Eval","marks":27,"max":30},{"component":"Lab Practical Exam","marks":63,"max":70}]', 'PASS', false),
  -- student2
  ('86000000-0000-4000-8000-000000000005', '85000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000001', '82000000-0000-4000-8000-000000000005', 90.00, 100.00, 90.00, 'O', 10.00, 4.00, 4.00, '[{"component":"Internal Assessment","marks":26,"max":30},{"component":"End Semester Theory","marks":64,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000006', '85000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000002', '46000000-0000-4000-8000-000000000002', '82000000-0000-4000-8000-000000000006', 81.00, 100.00, 81.00, 'A+', 9.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":25,"max":30},{"component":"End Semester Theory","marks":56,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000007', '85000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000003', '46000000-0000-4000-8000-000000000003', '82000000-0000-4000-8000-000000000007', 81.00, 100.00, 81.00, 'A+', 9.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":24,"max":30},{"component":"End Semester Theory","marks":57,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000008', '85000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000004', '46000000-0000-4000-8000-000000000004', '82000000-0000-4000-8000-000000000008', 91.00, 100.00, 91.00, 'O', 10.00, 2.00, 2.00, '[{"component":"Lab Continuous Eval","marks":27,"max":30},{"component":"Lab Practical Exam","marks":64,"max":70}]', 'PASS', false),
  -- student3
  ('86000000-0000-4000-8000-000000000009', '85000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000001', '46000000-0000-4000-8000-000000000001', '82000000-0000-4000-8000-000000000009', 74.00, 100.00, 74.00, 'A', 8.00, 4.00, 4.00, '[{"component":"Internal Assessment","marks":22,"max":30},{"component":"End Semester Theory","marks":52,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000010', '85000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000002', '46000000-0000-4000-8000-000000000002', '82000000-0000-4000-8000-000000000010', 70.00, 100.00, 70.00, 'A', 8.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":21,"max":30},{"component":"End Semester Theory","marks":49,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000011', '85000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000003', '46000000-0000-4000-8000-000000000003', '82000000-0000-4000-8000-000000000011', 65.00, 100.00, 65.00, 'B+', 7.00, 3.00, 3.00, '[{"component":"Internal Assessment","marks":20,"max":30},{"component":"End Semester Theory","marks":45,"max":70}]', 'PASS', false),
  ('86000000-0000-4000-8000-000000000012', '85000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000004', '46000000-0000-4000-8000-000000000004', '82000000-0000-4000-8000-000000000012', 80.00, 100.00, 80.00, 'A+', 9.00, 2.00, 2.00, '[{"component":"Lab Continuous Eval","marks":24,"max":30},{"component":"Lab Practical Exam","marks":56,"max":70}]', 'PASS', false)
ON CONFLICT (id) DO NOTHING;

-- Official Historical Ranking Run (Competition Ranking 1, 1, 3)
INSERT INTO public.ranking_runs (
  id, institution_id, exam_id, academic_year_id, semester_id, scope_type, scope_id,
  criteria, tie_break_policy, is_preview, is_official, computed_by, computed_at
) VALUES (
  '87000000-0000-4000-8000-000000000001',
  '10000000-0000-4000-8000-000000000001',
  '80000000-0000-4000-8000-000000000001',
  '42000000-0000-4000-8000-000000000001',
  '43000000-0000-4000-8000-000000000002',
  'DEPARTMENT',
  '40000000-0000-4000-8000-000000000001',
  'SGPA',
  'COMPETITION',
  false,
  true,
  '30000000-0000-4000-8000-000000000003',
  '2025-06-01T09:05:00Z'
) ON CONFLICT (id) DO NOTHING;

INSERT INTO public.ranking_entries (id, ranking_run_id, student_id, result_id, rank_position, score_value, tie_count, metadata) VALUES
  ('88000000-0000-4000-8000-000000000001', '87000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '85000000-0000-4000-8000-000000000001', 1, 9.50, 2, '{"percentage":86.25,"roll_number":"24CSE001"}'),
  ('88000000-0000-4000-8000-000000000002', '87000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '85000000-0000-4000-8000-000000000002', 1, 9.50, 2, '{"percentage":85.75,"roll_number":"24CSE002"}'),
  ('88000000-0000-4000-8000-000000000003', '87000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '85000000-0000-4000-8000-000000000003', 3, 7.92, 1, '{"percentage":72.25,"roll_number":"24CSE003"}')
ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 9. Active 2025-2026 Exam (ENDSEM-DEC25) Ready for Marks Entry & Processing
-- =============================================================================
INSERT INTO public.exams (
  id, institution_id, name, exam_code, exam_type, academic_year_id, semester_id,
  department_id, program_id, marks_entry_deadline, eligibility_min_attendance_pct, status, created_by
) VALUES (
  '90000000-0000-4000-8000-000000000001',
  '10000000-0000-4000-8000-000000000001',
  'End Semester Exam Dec 2025',
  'ENDSEM-DEC25',
  'END_SEM',
  '42000000-0000-4000-8000-000000000002',
  '43000000-0000-4000-8000-000000000003',
  NULL,
  NULL,
  '2026-12-31T18:00:00Z',
  75.00,
  'MARKS_ENTRY',
  '30000000-0000-4000-8000-000000000003'
) ON CONFLICT (id) DO NOTHING;

-- Components for ENDSEM-DEC25 (CSE & ECE Sem 3 offerings)
INSERT INTO public.exam_components (id, exam_id, course_offering_id, component_type, name, max_marks, passing_marks, weight_percentage, is_mandatory_to_pass, assigned_faculty_id, display_order) VALUES
  -- CS301
  ('91000000-0000-4000-8000-000000000001', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000005', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('91000000-0000-4000-8000-000000000002', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000005', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  -- CS302
  ('91000000-0000-4000-8000-000000000003', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000006', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('91000000-0000-4000-8000-000000000004', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000006', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  -- CS303
  ('91000000-0000-4000-8000-000000000005', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000007', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('91000000-0000-4000-8000-000000000006', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000007', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  -- CS304
  ('91000000-0000-4000-8000-000000000007', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000008', 'INTERNAL_ASSESSMENT', 'Lab Continuous Eval', 30.00, 12.00, 30.00, true, '70000000-0000-4000-8000-000000000001', 1),
  ('91000000-0000-4000-8000-000000000008', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000008', 'LABORATORY', 'Lab Practical Exam', 70.00, 28.00, 70.00, true, '70000000-0000-4000-8000-000000000001', 2),
  -- EC301 (not assigned to faculty.cse)
  ('91000000-0000-4000-8000-000000000009', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000009', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, NULL, 1),
  ('91000000-0000-4000-8000-000000000010', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000009', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, NULL, 2),
  -- EC302 (not assigned to faculty.cse)
  ('91000000-0000-4000-8000-000000000011', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000010', 'INTERNAL_ASSESSMENT', 'Internal Assessment', 30.00, 12.00, 30.00, true, NULL, 1),
  ('91000000-0000-4000-8000-000000000012', '90000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000010', 'END_SEMESTER', 'End Semester Theory', 70.00, 28.00, 70.00, true, NULL, 2)
ON CONFLICT (id) DO NOTHING;

-- Exam Registrations for ENDSEM-DEC25 (CSE students in CS301..CS304, ECE student in EC301..EC302)
INSERT INTO public.exam_registrations (id, exam_id, student_id, course_offering_id, hall_ticket_number, is_eligible, registration_status) VALUES
  -- student1 (CSE)
  ('92000000-0000-4000-8000-000000000001', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000005', 'HT-2512-001', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000002', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000006', 'HT-2512-001', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000003', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000007', 'HT-2512-001', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000004', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000001', '47000000-0000-4000-8000-000000000008', 'HT-2512-001', true, 'REGISTERED'),
  -- student2 (CSE)
  ('92000000-0000-4000-8000-000000000005', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000005', 'HT-2512-002', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000006', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000006', 'HT-2512-002', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000007', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000007', 'HT-2512-002', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000008', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000002', '47000000-0000-4000-8000-000000000008', 'HT-2512-002', true, 'REGISTERED'),
  -- student3 (CSE)
  ('92000000-0000-4000-8000-000000000009', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000005', 'HT-2512-003', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000010', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000006', 'HT-2512-003', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000011', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000007', 'HT-2512-003', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000012', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000003', '47000000-0000-4000-8000-000000000008', 'HT-2512-003', true, 'REGISTERED'),
  -- student4 (ECE)
  ('92000000-0000-4000-8000-000000000013', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000004', '47000000-0000-4000-8000-000000000009', 'HT-2512-101', true, 'REGISTERED'),
  ('92000000-0000-4000-8000-000000000014', '90000000-0000-4000-8000-000000000001', '71000000-0000-4000-8000-000000000004', '47000000-0000-4000-8000-000000000010', 'HT-2512-101', true, 'REGISTERED')
ON CONFLICT (id) DO NOTHING;

-- =============================================================================
-- 10. Seed Notifications & Initial Audit Log Entry
-- =============================================================================
INSERT INTO public.notifications (id, recipient_profile_id, title, message, category, link_url, is_read) VALUES
  ('93000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000006', 'Semester 2 Results Published', 'Your official results for End Semester Exam May 2025 have been published.', 'RESULT', '/results', false),
  ('93000000-0000-4000-8000-000000000002', '30000000-0000-4000-8000-000000000010', 'Ward Result Published', 'Official Semester 2 results for Ananya Sharma are now available.', 'RESULT', '/results', false),
  ('93000000-0000-4000-8000-000000000003', '30000000-0000-4000-8000-000000000005', 'Marks Entry Open: ENDSEM-DEC25', 'Marks entry window is open for your assigned CSE Semester 3 courses.', 'EXAM', '/marks', false)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.audit_logs (id, actor_profile_id, actor_email, actor_role, action, resource_type, resource_id, department_id, status, metadata) VALUES
  ('94000000-0000-4000-8000-000000000001', '30000000-0000-4000-8000-000000000003', 'controller@campuscore.edu', 'Examination Controller', 'RESULT_PUBLISHED', 'result_publication', '84000000-0000-4000-8000-000000000001', '40000000-0000-4000-8000-000000000001', 'SUCCESS', '{"exam_code":"ENDSEM-MAY25","student_count":3}')
ON CONFLICT (id) DO NOTHING;

COMMIT;
