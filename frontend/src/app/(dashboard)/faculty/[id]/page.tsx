import { FacultyDetail } from "@/components/faculty/faculty-detail";

export default async function FacultyDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <FacultyDetail facultyId={id} />;
}
