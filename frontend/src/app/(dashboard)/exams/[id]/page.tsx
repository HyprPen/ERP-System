import { ExamDetailManager } from "@/components/exams/exam-detail-manager";

export default async function ExamDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ExamDetailManager examId={id} />;
}
