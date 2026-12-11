import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Lock,
  Play,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { SourceViewer, type SourceViewerTarget } from "@/components/common/SourceViewer";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { useExamAttemptsQuery, useStartAttemptMutation } from "@/features/attempts/api";
import {
  useExamDetailQuery,
  useExamStatusPolling,
  usePublishExamMutation,
  useRegenerateExamQuestionMutation,
  useRemoveExamQuestionMutation,
} from "@/features/exams/api";
import type { ExamQuestionPublicResponse } from "@/lib/api-types";
import { formatDateTime } from "@/lib/formatters";

export function ExamDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const examQuery = useExamDetailQuery(id);
  const statusPoll = useExamStatusPolling(examQuery.data);
  const removeMutation = useRemoveExamQuestionMutation(id ?? "");
  const regenerateMutation = useRegenerateExamQuestionMutation(id ?? "");
  const publishMutation = usePublishExamMutation(id ?? "");
  const startAttemptMutation = useStartAttemptMutation();
  const attemptsQuery = useExamAttemptsQuery(id, examQuery.data?.status === "published");

  const [activeSource, setActiveSource] = useState<SourceViewerTarget | null>(null);
  const [regeneratingQid, setRegeneratingQid] = useState<string | null>(null);

  if (examQuery.isPending) {
    return <RouteLoading />;
  }

  if (examQuery.isError) {
    return (
      <ErrorState
        title="Could not load exam"
        message={examQuery.error.message}
        onRetry={() => void examQuery.refetch()}
      />
    );
  }

  const exam = examQuery.data;
  if (!exam) return null;

  const liveReport = statusPoll.data?.generation_report_json ?? exam.generation_report_json ?? {};
  const liveStatus = statusPoll.data?.status ?? exam.status;
  const completedSlots = liveReport.completed_slots ?? 0;
  const totalSlots = liveReport.total_slots ?? exam.settings_json.question_count ?? 10;
  const progressPct = liveReport.progress ?? (liveStatus === "generating" ? 10 : 100);
  const rejections = liveReport.rejected_by_reason ?? {};

  const openQuestionSource = (q: ExamQuestionPublicResponse) => {
    const src = q.sources[0];
    if (!src) return;
    setActiveSource({
      documentId: src.document_id,
      documentTitle: src.document_title,
      pageStart: src.page_start,
      pageEnd: src.page_end,
      excerpt: src.supporting_quote,
      documentAvailable: src.document_available,
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={
          <Link
            to="/exams"
            className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Exams
          </Link>
        }
        title={exam.title}
        description={`${exam.mode === "practice" ? "Targeted practice" : "Standard exam"} · v${exam.version} · ${
          exam.settings_json.duration_minutes
            ? `${exam.settings_json.duration_minutes} minutes`
            : "Untimed"
        }`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={liveStatus} />
            {liveStatus === "draft" ? (
              <>
                <Button
                  variant="outline"
                  onClick={() => publishMutation.mutate()}
                  disabled={publishMutation.isPending || exam.questions.length === 0}
                >
                  <Lock className="h-4 w-4" />
                  {publishMutation.isPending ? "Publishing..." : "Publish"}
                </Button>
                <Button
                  onClick={() =>
                    publishMutation.mutate(undefined, {
                      onSuccess: (published) => {
                        startAttemptMutation.mutate(published.id, {
                          onSuccess: (attempt) => navigate(`/attempts/${attempt.id}`),
                        });
                      },
                    })
                  }
                  disabled={
                    publishMutation.isPending ||
                    startAttemptMutation.isPending ||
                    exam.questions.length === 0
                  }
                >
                  <Play className="h-4 w-4" />
                  Publish & Start
                </Button>
              </>
            ) : null}
            {liveStatus === "published" ? (
              <Button
                onClick={() =>
                  startAttemptMutation.mutate(exam.id, {
                    onSuccess: (attempt) => navigate(`/attempts/${attempt.id}`),
                  })
                }
                disabled={startAttemptMutation.isPending}
              >
                <Play className="h-4 w-4" />
                {attemptsQuery.data?.some((a) => a.status === "in_progress")
                  ? "Resume attempt"
                  : "Start attempt"}
              </Button>
            ) : null}
          </div>
        }
      />

      {liveStatus === "generating" ? (
        <Card aria-live="polite">
          <CardHeader>
            <CardTitle>Generating & verifying questions</CardTitle>
            <CardDescription>
              Verifying questions against your sources…{" "}
              <span className="font-numeric font-medium">
                {completedSlots}/{totalSlots}
              </span>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Progress value={progressPct} aria-label="Exam generation progress" />
            <p className="text-xs text-muted-foreground">
              Every question passes quote matching, duplicate detection, and blind single-answer
              verification before appearing in your preview.
            </p>
          </CardContent>
        </Card>
      ) : null}

      {liveStatus === "failed" ? (
        <ErrorState
          title="Exam generation failed"
          message={liveReport.error || "Unable to generate verified questions for these sources."}
        />
      ) : null}

      {liveStatus === "published" ? (
        <Alert variant="success" role="status">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div className="flex flex-1 flex-wrap items-center justify-between gap-2">
            <span>
              This exam is published and locked (v{exam.version}) with {exam.questions.length}{" "}
              verified questions. Answer keys stay hidden until you submit an attempt.
            </span>
          </div>
        </Alert>
      ) : null}

      {attemptsQuery.data && attemptsQuery.data.length > 0 ? (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle>Attempt History</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {attemptsQuery.data.map((att) => (
              <div
                key={att.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-border p-3 text-sm"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={att.status} />
                  <span className="font-numeric text-xs text-muted-foreground">
                    Started {formatDateTime(att.started_at)}
                  </span>
                  {att.score !== null ? (
                    <Badge variant="neutral" className="font-numeric">
                      Score: {att.score}/{att.max_score}
                    </Badge>
                  ) : null}
                </div>
                <Button asChild size="sm" variant="outline">
                  <Link
                    to={
                      att.status === "in_progress"
                        ? `/attempts/${att.id}`
                        : `/attempts/${att.id}/result`
                    }
                  >
                    {att.status === "in_progress" ? "Resume" : "View result"}
                  </Link>
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* Generation Report */}
      {liveStatus === "draft" || liveStatus === "published" ? (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle>Verification Report</CardTitle>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2 text-xs">
              <Badge variant="neutral" className="font-numeric">
                Requested: {liveReport.requested ?? exam.settings_json.question_count ?? 0}
              </Badge>
              <Badge variant="success" className="font-numeric">
                Verified: {liveReport.accepted ?? exam.questions.length}
              </Badge>
              <Badge variant="neutral" className="font-numeric">
                Rounds: {liveReport.rounds_run ?? 1}
              </Badge>
              {Object.entries(rejections).map(([reason, count]) => (
                <Badge key={reason} variant="warning" className="font-numeric">
                  Filtered ({reason.replaceAll("_", " ")}): {count}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Question Preview List */}
      {exam.questions.length > 0 ? (
        <div className="space-y-4">
          {exam.questions.map((question, idx) => (
            <Card key={question.id}>
              <CardHeader className="pb-3">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="neutral" className="font-numeric">
                      Q{idx + 1}
                    </Badge>
                    <Badge variant="default" className="capitalize">
                      {question.difficulty}
                    </Badge>
                    {question.topic_name ? (
                      <Badge variant="neutral">{question.topic_name}</Badge>
                    ) : null}
                    {question.sources[0] ? (
                      <button
                        type="button"
                        onClick={() => openQuestionSource(question)}
                        className="inline-flex items-center gap-1 rounded-full border border-evidence-border bg-evidence-bg px-2.5 py-0.5 text-xs font-medium text-evidence hover:opacity-85"
                      >
                        <BookOpen className="h-3 w-3" aria-hidden="true" />
                        <span>
                          {question.sources[0].document_title} · p.{question.sources[0].page_start}
                        </span>
                      </button>
                    ) : null}
                  </div>

                  {liveStatus === "draft" ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={regenerateMutation.isPending && regeneratingQid === question.id}
                        onClick={() => {
                          setRegeneratingQid(question.id);
                          regenerateMutation.mutate(question.id, {
                            onSettled: () => setRegeneratingQid(null),
                          });
                        }}
                      >
                        <RefreshCw
                          className={
                            regenerateMutation.isPending && regeneratingQid === question.id
                              ? "h-3.5 w-3.5 animate-spin"
                              : "h-3.5 w-3.5"
                          }
                        />
                        Regenerate
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={removeMutation.isPending || exam.questions.length <= 1}
                        onClick={() => removeMutation.mutate(question.id)}
                        className="text-destructive hover:bg-destructive-bg"
                        aria-label={`Remove question ${idx + 1}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  ) : null}
                </div>
              </CardHeader>

              <CardContent className="space-y-3">
                <p className="text-sm font-medium text-foreground">{question.prompt}</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {question.options.map((opt) => (
                    <div
                      key={opt.key}
                      className="flex items-start gap-2.5 rounded-control border border-border bg-surface-muted/40 px-3 py-2 text-sm"
                    >
                      <span className="font-numeric font-semibold text-primary">{opt.key}.</span>
                      <span>{opt.text}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}

      <SourceViewer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}

export default ExamDetailPage;
