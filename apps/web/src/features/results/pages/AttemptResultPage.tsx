import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Clock,
  FileWarning,
  Flag,
  HelpCircle,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
  XCircle,
} from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { SourceViewer, type SourceViewerTarget } from "@/components/common/SourceViewer";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAttemptResultQuery } from "@/features/attempts/api";
import { ScoreRing } from "@/features/results/components/ScoreRing";
import type { AttemptQuestionResultResponse } from "@/lib/api-types";
import { formatDurationSeconds } from "@/lib/formatters";
import { cn } from "@/lib/utils";

const LazyTopicBreakdownChart = lazy(
  () => import("@/features/results/components/TopicBreakdownChart")
);

export function AttemptResultPage() {
  const { id } = useParams<{ id: string }>();
  const resultQuery = useAttemptResultQuery(id);

  const [filter, setFilter] = useState<"all" | "incorrect" | "flagged">("all");
  const [showTableAlt, setShowTableAlt] = useState(false);
  const [activeSource, setActiveSource] = useState<SourceViewerTarget | null>(null);

  if (resultQuery.isPending) {
    return <RouteLoading />;
  }

  if (resultQuery.isError) {
    return (
      <ErrorState
        title="Could not load exam results"
        message={resultQuery.error.message}
        onRetry={() => void resultQuery.refetch()}
      />
    );
  }

  const result = resultQuery.data;
  if (!result) return null;

  const filteredQuestions = result.questions.filter((q) => {
    if (filter === "incorrect") return !q.is_correct;
    if (filter === "flagged") return q.flagged;
    return true;
  });

  const openQuestionSource = (q: AttemptQuestionResultResponse) => {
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
            to={`/exams/${result.exam_id}`}
            className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Exam
          </Link>
        }
        title={`${result.exam_title} — Results`}
        description={result.scoring_note}
        actions={
          <StatusBadge
            status={result.status === "expired" ? "expired" : "submitted"}
            label={result.status === "expired" ? "Auto-submitted (expired)" : "Submitted"}
          />
        }
      />

      {/* Summary card */}
      <Card>
        <CardContent className="flex flex-col items-center gap-6 p-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col items-center gap-5 sm:flex-row">
            <ScoreRing
              percentage={result.percentage}
              score={result.score}
              maxScore={result.max_score}
            />
            <div className="space-y-2 text-center sm:text-left">
              <div className="flex flex-wrap justify-center gap-2 sm:justify-start">
                <Badge variant="success" className="font-numeric">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{result.correct_count} Correct</span>
                </Badge>
                <Badge variant="danger" className="font-numeric">
                  <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{result.incorrect_count} Incorrect</span>
                </Badge>
                <Badge variant="neutral" className="font-numeric">
                  <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{result.unanswered_count} Unanswered</span>
                </Badge>
              </div>

              <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-muted-foreground sm:justify-start">
                <span className="inline-flex items-center gap-1 font-numeric">
                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                  Time taken: {formatDurationSeconds(result.time_taken_seconds)}
                </span>
                <span className="inline-flex items-center gap-1">
                  <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  {result.scoring_note}
                </span>
              </div>

              {result.previous_attempt ? (
                <p className="inline-flex items-center gap-1.5 text-xs font-medium">
                  {result.previous_attempt.percentage_delta >= 0 ? (
                    <TrendingUp className="h-4 w-4 text-success" aria-hidden="true" />
                  ) : (
                    <TrendingDown className="h-4 w-4 text-destructive" aria-hidden="true" />
                  )}
                  <span className="font-numeric">
                    {result.previous_attempt.percentage_delta >= 0 ? "+" : ""}
                    {result.previous_attempt.percentage_delta}% vs previous attempt (
                    {result.previous_attempt.previous_percentage}%)
                  </span>
                </p>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button asChild variant="outline">
              <Link to={`/exams/${result.exam_id}`}>Retake or review exam</Link>
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Topic Breakdown Chart + accessible table alternative */}
      {result.topic_breakdown.length > 0 ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Topic Breakdown</CardTitle>
                <CardDescription>Accuracy per topic in this attempt.</CardDescription>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setShowTableAlt((prev) => !prev)}
              >
                {showTableAlt ? "Show chart" : "Show table"}
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {showTableAlt ? (
              <div className="space-y-2 md:hidden">
                {result.topic_breakdown.map((row) => (
                  <div
                    key={row.topic_name}
                    className="flex items-center justify-between rounded-control border border-border p-3 text-sm"
                  >
                    <span className="font-medium">{row.topic_name}</span>
                    <span className="font-numeric text-xs text-muted-foreground">
                      {row.correct_count}/{row.total_questions} ({Math.round(row.accuracy * 100)}%)
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <Suspense fallback={<Skeleton className="h-64 w-full" />}>
                <LazyTopicBreakdownChart items={result.topic_breakdown} />
              </Suspense>
            )}

            <div className={cn("overflow-x-auto", !showTableAlt && "sr-only")}>
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="py-2 pr-4 font-medium">Topic</th>
                    <th className="py-2 pr-4 font-medium">Correct</th>
                    <th className="py-2 pr-4 font-medium">Accuracy</th>
                    <th className="py-2 font-medium">Marks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {result.topic_breakdown.map((row) => (
                    <tr key={row.topic_name}>
                      <td className="py-2 pr-4 font-medium">{row.topic_name}</td>
                      <td className="py-2 pr-4 font-numeric">
                        {row.correct_count} / {row.total_questions}
                      </td>
                      <td className="py-2 pr-4 font-numeric">
                        {Math.round(row.accuracy * 100)}%
                      </td>
                      <td className="py-2 font-numeric">
                        {row.score} / {row.max_score}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Question Review Filter */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={filter}
          onValueChange={(val) => setFilter(val as "all" | "incorrect" | "flagged")}
        >
          <TabsList aria-label="Filter reviewed questions">
            <TabsTrigger value="all">All ({result.questions.length})</TabsTrigger>
            <TabsTrigger value="incorrect">
              Incorrect ({result.questions.filter((q) => !q.is_correct).length})
            </TabsTrigger>
            <TabsTrigger value="flagged">
              Flagged ({result.questions.filter((q) => q.flagged).length})
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      {/* Reviewed Questions */}
      <div className="space-y-4">
        {filteredQuestions.map((q) => {
          const src = q.sources[0];
          return (
            <Card key={q.id}>
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="neutral" className="font-numeric">
                      Q{q.position}
                    </Badge>
                    {q.is_correct ? (
                      <Badge variant="success">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Correct (+{q.marks_awarded})</span>
                      </Badge>
                    ) : q.selected_key === null ? (
                      <Badge variant="neutral">
                        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Unanswered (0)</span>
                      </Badge>
                    ) : (
                      <Badge variant="danger">
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Incorrect ({q.marks_awarded})</span>
                      </Badge>
                    )}
                    {q.flagged ? (
                      <Badge variant="evidence">
                        <Flag className="h-3 w-3" aria-hidden="true" />
                        <span>Flagged</span>
                      </Badge>
                    ) : null}
                    {q.topic_name ? <Badge variant="neutral">{q.topic_name}</Badge> : null}
                    {src && !src.document_available ? (
                      <Badge variant="neutral">
                        <FileWarning className="h-3 w-3" aria-hidden="true" />
                        <span>Source document deleted</span>
                      </Badge>
                    ) : null}
                  </div>

                  {src ? (
                    <Button
                      size="sm"
                      variant="evidence"
                      onClick={() => openQuestionSource(q)}
                    >
                      <BookOpen className="h-3.5 w-3.5" />
                      View source (p.{src.page_start})
                    </Button>
                  ) : null}
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <p className="text-base font-medium text-foreground">{q.prompt}</p>

                <div className="grid gap-2 sm:grid-cols-2">
                  {q.options.map((opt) => {
                    const isCorrectOpt = opt.key === q.correct_key;
                    const isSelectedOpt = opt.key === q.selected_key;
                    return (
                      <div
                        key={opt.key}
                        className={cn(
                          "flex items-start gap-2.5 rounded-control border px-3 py-2.5 text-sm",
                          isCorrectOpt && "border-success-border bg-success-bg text-success",
                          isSelectedOpt &&
                            !isCorrectOpt &&
                            "border-destructive-border bg-destructive-bg text-destructive",
                          !isCorrectOpt && !isSelectedOpt && "border-border bg-surface-muted/40"
                        )}
                      >
                        <span className="font-numeric font-semibold">{opt.key}.</span>
                        <span className="flex-1">{opt.text}</span>
                        {isCorrectOpt ? (
                          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-label="Correct answer" />
                        ) : isSelectedOpt ? (
                          <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-label="Your answer" />
                        ) : null}
                      </div>
                    );
                  })}
                </div>

                <Alert variant="default" role="note" className="bg-surface-muted/40">
                  <div className="space-y-1">
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Explanation
                    </p>
                    <p className="text-sm text-foreground">{q.explanation}</p>
                  </div>
                </Alert>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Practice weak topics CTA */}
      <Card className="border-primary/30 bg-primary-soft/40">
        <CardContent className="flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-semibold text-foreground">
              Turn mistakes into mastery
            </h2>
            <p className="text-sm text-muted-foreground">
              Review your topic-level mastery scores and generate a targeted practice exam on weak
              areas.
            </p>
          </div>
          <Button asChild>
            <Link to="/progress">Practice weak topics</Link>
          </Button>
        </CardContent>
      </Card>

      <SourceViewer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}

export default AttemptResultPage;
