import { ClipboardCheck, Clock, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useDeleteExamMutation, useExamsInfiniteQuery } from "@/features/exams/api";
import type { ExamResponse } from "@/lib/api-types";
import { formatRelativeDate } from "@/lib/formatters";

export function ExamsPage() {
  const examsQuery = useExamsInfiniteQuery();
  const deleteMutation = useDeleteExamMutation();
  const [deleteTarget, setDeleteTarget] = useState<ExamResponse | null>(null);

  const exams = examsQuery.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Exams"
        description="Generate source-verified MCQ exams, review drafts before publishing, and track past attempts."
        actions={
          <Button asChild>
            <Link to="/exams/new">
              <Plus className="h-4 w-4" />
              New exam
            </Link>
          </Button>
        }
      />

      {examsQuery.isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full rounded-card" />
          <Skeleton className="h-24 w-full rounded-card" />
        </div>
      ) : examsQuery.isError ? (
        <ErrorState
          title="Could not load exams"
          message={examsQuery.error.message}
          onRetry={() => void examsQuery.refetch()}
        />
      ) : exams.length === 0 ? (
        <EmptyState
          icon={ClipboardCheck}
          title="No exams created yet"
          description="Generate a timed or untimed MCQ assessment verified directly against your study PDFs."
          action={
            <Button asChild>
              <Link to="/exams/new">Create your first exam</Link>
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {exams.map((exam) => {
            const duration = exam.settings_json.duration_minutes;
            return (
              <Card key={exam.id}>
                <CardHeader className="p-5">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          to={`/exams/${exam.id}`}
                          className="truncate text-base font-semibold text-foreground hover:text-primary hover:underline"
                        >
                          {exam.title}
                        </Link>
                        <StatusBadge status={exam.status} />
                        <Badge variant={exam.mode === "practice" ? "evidence" : "neutral"}>
                          {exam.mode === "practice" ? "Targeted practice" : "Standard"}
                        </Badge>
                        <Badge variant="neutral" className="font-numeric">
                          v{exam.version}
                        </Badge>
                      </div>
                      <p className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                        <span className="font-numeric">
                          {exam.question_count || exam.settings_json.question_count || 0} questions
                        </span>
                        <span className="inline-flex items-center gap-1 font-numeric">
                          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                          {duration ? `${duration} min` : "Untimed"}
                        </span>
                        <span>Created {formatRelativeDate(exam.created_at)}</span>
                      </p>
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <Button asChild size="sm" variant="outline">
                        <Link to={`/exams/${exam.id}`}>
                          {exam.status === "draft" ? "Preview & Publish" : "Open"}
                        </Link>
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete exam ${exam.title}`}
                        onClick={() => setDeleteTarget(exam)}
                        className="text-destructive hover:bg-destructive-bg"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                </CardHeader>
              </Card>
            );
          })}

          {examsQuery.hasNextPage ? (
            <div className="flex justify-center pt-2">
              <Button
                variant="outline"
                onClick={() => void examsQuery.fetchNextPage()}
                disabled={examsQuery.isFetchingNextPage}
              >
                {examsQuery.isFetchingNextPage ? "Loading..." : "Load more exams"}
              </Button>
            </div>
          ) : null}
        </div>
      )}

      <Dialog open={Boolean(deleteTarget)} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete exam?</DialogTitle>
            <DialogDescription>
              Delete &ldquo;{deleteTarget?.title}&rdquo; and its questions? This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (!deleteTarget) return;
                deleteMutation.mutate(deleteTarget.id, {
                  onSuccess: () => setDeleteTarget(null),
                });
              }}
            >
              {deleteMutation.isPending ? "Deleting..." : "Delete exam"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default ExamsPage;
