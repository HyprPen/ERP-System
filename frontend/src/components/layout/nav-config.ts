import type { LucideIcon } from "lucide-react";
import {
  Award,
  BarChart3,
  Bell,
  BookOpen,
  ClipboardCheck,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  LayoutDashboard,
  PenTool,
  Settings,
  ShieldCheck,
  UserCircle,
  Users,
  UserCog,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  section: "Core" | "Academics & Directories" | "Examinations" | "Governance" | "Account";
  permissions?: string[]; // any of these permissions grants visibility; omitted = always visible
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: "Dashboard",
    href: "/dashboard",
    icon: LayoutDashboard,
    section: "Core",
  },
  {
    label: "Academic Structure",
    href: "/academic",
    icon: BookOpen,
    section: "Academics & Directories",
    permissions: ["academic.read", "academic.manage"],
  },
  {
    label: "Students",
    href: "/students",
    icon: GraduationCap,
    section: "Academics & Directories",
    permissions: ["students.read"],
  },
  {
    label: "Faculty",
    href: "/faculty",
    icon: Users,
    section: "Academics & Directories",
    permissions: ["faculty.read"],
  },
  {
    label: "Examinations",
    href: "/exams",
    icon: ClipboardCheck,
    section: "Examinations",
    permissions: ["exams.read", "exams.manage"],
  },
  {
    label: "Marks Entry",
    href: "/marks",
    icon: PenTool,
    section: "Examinations",
    permissions: ["marks.read", "marks.enter", "marks.import", "marks.submit", "marks.verify", "marks.lock"],
  },
  {
    label: "Results",
    href: "/results",
    icon: FileSpreadsheet,
    section: "Examinations",
    permissions: ["results.read", "results.preview", "results.calculate", "results.approve", "results.publish"],
  },
  {
    label: "Rankings",
    href: "/rankings",
    icon: Award,
    section: "Examinations",
    permissions: ["rankings.read", "rankings.preview", "rankings.compute"],
  },
  {
    label: "Reports",
    href: "/reports",
    icon: FileText,
    section: "Examinations",
    permissions: ["reports.generate", "reports.download"],
  },
  {
    label: "Users & Modules",
    href: "/admin/users",
    icon: UserCog,
    section: "Governance",
    permissions: ["users.read", "users.manage"],
  },
  {
    label: "Audit Logs",
    href: "/admin/audit",
    icon: ShieldCheck,
    section: "Governance",
    permissions: ["audit.read"],
  },
  {
    label: "Notifications",
    href: "/notifications",
    icon: Bell,
    section: "Account",
    permissions: ["notifications.read"],
  },
  {
    label: "Profile",
    href: "/profile",
    icon: UserCircle,
    section: "Account",
  },
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    section: "Account",
  },
];

export const BREADCRUMB_LABELS: Record<string, string> = {
  dashboard: "Dashboard",
  academic: "Academic Structure",
  students: "Students",
  faculty: "Faculty",
  exams: "Examinations",
  marks: "Marks Entry",
  results: "Results",
  rankings: "Rankings",
  reports: "Reports",
  admin: "Administration",
  users: "Users & Modules",
  audit: "Audit Logs",
  notifications: "Notifications",
  profile: "Profile",
  settings: "Settings",
};

export const BRAND_ICON = BarChart3;
