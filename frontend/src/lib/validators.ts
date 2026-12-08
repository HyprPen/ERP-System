import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

export const registerSchema = z
  .object({
    full_name: z.string().trim().min(2, "Full name must be at least 2 characters").max(150),
    email: z.string().trim().email("Enter a valid email address"),
    phone: z.string().trim().max(32).optional().or(z.literal("")),
    account_type: z.enum(["Student", "Guardian"]),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters")
      .max(128, "Password must be at most 128 characters"),
    confirm_password: z.string(),
  })
  .refine((v) => v.password === v.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

export const forgotPasswordSchema = z.object({
  email: z.string().trim().email("Enter a valid email address"),
});

export const resetPasswordSchema = z
  .object({
    token: z.string().trim().min(10, "Reset token is required"),
    new_password: z.string().min(8, "Password must be at least 8 characters").max(128),
    confirm_password: z.string(),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

export const profileUpdateSchema = z.object({
  full_name: z.string().trim().min(2, "Full name must be at least 2 characters").max(150),
  phone: z.string().trim().max(32).optional().or(z.literal("")),
  preferred_theme: z.enum(["light", "dark", "system"]),
});

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Current password is required"),
    new_password: z.string().min(8, "New password must be at least 8 characters").max(128),
    confirm_password: z.string(),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

export const adminCreateUserSchema = z.object({
  email: z.string().trim().email("Valid email required"),
  password: z.string().min(8, "Minimum 8 characters").max(128),
  full_name: z.string().trim().min(2, "Full name required").max(150),
  phone: z.string().trim().max(32).optional().or(z.literal("")),
  role_name: z.string().optional().or(z.literal("")),
  department_id: z.string().optional().or(z.literal("")),
  status: z.enum(["ACTIVE", "INACTIVE", "SUSPENDED"]),
  email_verified: z.boolean(),
});

export const studentFormSchema = z.object({
  student_uid: z.string().trim().min(2, "Student UID is required"),
  registration_number: z.string().trim().min(2, "Registration number is required"),
  roll_number: z.string().trim().min(1, "Roll number is required"),
  full_name: z.string().trim().min(2, "Full name is required"),
  email: z.string().trim().email("Valid email is required"),
  phone: z.string().trim().optional().or(z.literal("")),
  date_of_birth: z.string().optional().or(z.literal("")),
  gender: z.string().optional().or(z.literal("")),
  department_id: z.string().min(1, "Department is required"),
  program_id: z.string().min(1, "Program is required"),
  academic_year_id: z.string().min(1, "Academic year is required"),
  current_semester_id: z.string().min(1, "Semester is required"),
  batch_id: z.string().min(1, "Batch is required"),
  section_id: z.string().optional().or(z.literal("")),
  enrollment_status: z.enum(["ACTIVE", "PROBATION", "GRADUATED", "SUSPENDED", "ARCHIVED"]),
  admission_date: z.string().optional().or(z.literal("")),
});

export const facultyFormSchema = z.object({
  faculty_code: z.string().trim().min(2, "Faculty code is required"),
  full_name: z.string().trim().min(2, "Full name is required"),
  email: z.string().trim().email("Valid email is required"),
  phone: z.string().trim().optional().or(z.literal("")),
  department_id: z.string().min(1, "Department is required"),
  designation: z.string().trim().min(2, "Designation is required"),
  qualification: z.string().trim().optional().or(z.literal("")),
  account_status: z.enum(["ACTIVE", "INACTIVE", "ARCHIVED"]),
});
