import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { SourceViewer, type SourceViewerTarget } from "@/components/common/SourceViewer";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  useDismissRecommendationMutation,
  useGeneratePracticeExamMutation,
  useProgressOverviewQuery,
  useRecommendationsQuery,
  useTopicsProgressQuery,
} from "@/features/progress/api";
import type { RecommendationResponse, TopicPassagePreview } from "@/lib/api-types";
import { formatPercent, formatRelativeDate } from "@/lib/formatters";
import { cn } from "@/lib/utils";

const LazyScoreTrendChart = lazy(
  () => import("@/features/progress/components/ScoreTrendChart")
);

function TrendBadge({ direction, delta }: { direction: "up" | "down" | "flat"; delta: number }) {
  const pctDelta = Math.round(delta * 100);
  if (direction === "up") {
    return (
      <span className="inline-flex items-center gap-0.5 font-numeric text-xs font-medium text-success">
        <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />+{pctDelta}%
      </span>
    );
  }
  if (direction === "down") {
    return (
      <span className="inline-flex items-center gap-0.5 font-numeric text-xs font-medium text-destructive">
        <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
        {pctDelta}%
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-0.5 font-numeric text-xs text-muted-foreground">
      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
      0%
    </span>
  );
}

export function ProgressPage() {
  const navigate = useNavigate();
  const overviewQuery = useProgressOverviewQuery();
  const topicsQuery = useTopicsProgressQuery();
  const recsQuery = useRecommendationsQuery(true);
  const dismissMutation = useDismissRecommendationMutation();
  const practiceMutation = useGeneratePracticeExamMutation();

  const [labelFilter, setLabelFilter] = useState<string>("all");
  const [showTrendTable, setShowTrendTable] = useState(false);
  const [reviewRec, setReviewRec] = useState<RecommendationResponse | null>(null);
  const [activeSource, setActiveSource] = useState<SourceViewerTarget | null>(null);

  if (overviewQuery.isPending || topicsQuery.isPending) {
    return <RouteLoading />;
  }

  if (overviewQuery.isError) {
    return (
      <ErrorState
        title="Could not load progress overview"
        message={overviewQuery.error.message}
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  if (topicsQuery.isError) {
    return (
      <ErrorState
        title="Could not load topic mastery"
        message={topicsQuery.error.message}
        onRetry={() => void topicsQuery.refetch()}
      />
    );
  }

  const overview = overviewQuery.data;
  const topics = topicsQuery.data ?? [];
  const recommendations = recsQuery.data ?? [];
  const activeRecs = recommendations.filter((r) => r.status === "active");
  const completedRecs = recommendations.filter((r) => r.status === "completed");

  const filteredTopics = topics.filter((t) =>
    labelFilter === "all" ? true : t.label === labelFilter
  );

  const openPassage = (p: TopicPassagePreview) => {
    setActiveSource({
      documentId: p.document_id,
      documentTitle: p.document_title,
      pageStart: p.page_start,
      pageEnd: p.page_end,
      excerpt: p.excerpt,
      extractionMethod: p.extraction_method,
      documentAvailable: true,
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Progress & Mastery"
        description="Explainable topic-level mastery computed with recency decay, difficulty weights, and honest sample-size checks."
      />

      {/* Active Recommendations */}
      {activeRecs.length > 0 ? (
        <section aria-label="Recommended focus areas" className="space-y-3">
          <h2 className="text-base font-semibold text-foreground">Recommended Revision</h2>
          <div className="grid gap-4 lg:grid-cols-3">
            {activeRecs.map((rec) => (
              <Card key={rec.id} className="flex flex-col justify-between border-warning-border">
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <StatusBadge status="needs_revision" />
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={`Dismiss recommendation for ${rec.topic_name}`}
                      onClick={() => dismissMutation.mutate(rec.id)}
                      className="h-8 w-8 text-muted-foreground"
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  </div>
                  <CardTitle className="mt-1 text-base">{rec.topic_name}</CardTitle>
                  <CardDescription>{rec.document_title}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-muted-foreground">Mastery estimate</span>
                      <span className="font-numeric font-semibold">
                        {formatPercent(rec.mastery)} ({rec.n_questions} Qs · {rec.n_attempts}{" "}
                        attempts)
                      </span>
                    </div>
                    <Progress value={rec.mastery * 100} />
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="evidence"
                      onClick={() => setReviewRec(rec)}
                      disabled={rec.review_passages.length === 0}
                    >
                      <BookOpen className="h-3.5 w-3.5" />
                      Review ({rec.review_passages.length})
                    </Button>
                    <Button
                      size="sm"
                      disabled={practiceMutation.isPending}
                      onClick={() =>
                        practiceMutation.mutate(
                          { recommendationId: rec.id, questionCount: 8 },
                          { onSuccess: (exam) => navigate(`/exams/${exam.id}`) }
                        )
                      }
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Practice (8 Qs)
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>
      ) : null}

      {/* Completed practice before/after summary */}
      {completedRecs.length > 0 ? (
        <section aria-label="Completed practice improvements" className="space-y-2">
          <h2 className="text-sm font-semibold text-muted-foreground">Recent Practice Gains</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {completedRecs.map((rec) => {
              const before = rec.mastery_before ?? rec.mastery;
              const after = rec.mastery_after ?? rec.mastery;
              const delta = Math.round((after - before) * 100);
              return (
                <Card key={rec.id} className="border-success-border bg-success-bg/30">
                  <CardContent className="flex items-center justify-between gap-3 p-4">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-xs font-medium text-success">
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        <span>Practice completed</span>
                      </div>
                      <p className="mt-1 truncate text-sm font-semibold">{rec.topic_name}</p>
                    </div>
                    <div className="text-right font-numeric">
                      <p className="text-sm font-semibold">
                        {Math.round(before * 100)}% → {Math.round(after * 100)}%
                      </p>
                      <p className="text-xs text-success">
                        {delta >= 0 ? `+${delta}%` : `${delta}%`}
                      </p>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Overall score trend line chart */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Score Trend</CardTitle>
              <CardDescription>
                Percentage scores across your completed exam attempts.
              </CardDescription>
            </div>
            {overview.score_trend.length > 0 ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => setShowTrendTable((prev) => !prev)}
              >
                {showTrendTable ? "Show chart" : "Show table"}
              </Button>
            ) : null}
          </div>
        </CardHeader>
        <CardContent>
          {overview.score_trend.length === 0 ? (
            <EmptyState
              icon={TrendingUp}
              title="No completed attempts yet"
              description="Complete an exam to start tracking your score trend and topic mastery."
              action={
                <Button asChild size="sm">
                  <Link to="/exams/new">Create an exam</Link>
                </Button>
              }
            />
          ) : (
            <>
              {!showTrendTable ? (
                <Suspense fallback={<Skeleton className="h-64 w-full" />}>
                  <LazyScoreTrendChart points={overview.score_trend} />
                </Suspense>
              ) : null}

              <div className={cn("overflow-x-auto", !showTrendTable && "sr-only")}>
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-border text-xs text-muted-foreground">
                      <th className="py-2 pr-4 font-medium">Exam</th>
                      <th className="py-2 pr-4 font-medium">Score</th>
                      <th className="py-2 pr-4 font-medium">Percentage</th>
                      <th className="py-2 font-medium">Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {overview.score_trend.map((pt) => (
                      <tr key={pt.attempt_id}>
                        <td className="py-2 pr-4 font-medium">{pt.exam_title}</td>
                        <td className="py-2 pr-4 font-numeric">
                          {pt.score} / {pt.max_score}
                        </td>
                        <td className="py-2 pr-4 font-numeric">{Math.round(pt.percentage)}%</td>
                        <td className="py-2 font-numeric text-xs text-muted-foreground">
                          {formatRelativeDate(pt.submitted_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Topic Mastery Grid */}
      <section aria-label="Topic mastery cards" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-foreground">Topics ({topics.length})</h2>
          <Tabs value={labelFilter} onValueChange={setLabelFilter}>
            <TabsList aria-label="Filter topics by mastery label">
              <TabsTrigger value="all">All</TabsTrigger>
              <TabsTrigger value="needs_revision">Needs revision</TabsTrigger>
              <TabsTrigger value="developing">Developing</TabsTrigger>
              <TabsTrigger value="strong">Strong</TabsTrigger>
              <TabsTrigger value="not_enough_data">Low data</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>

        {filteredTopics.length === 0 ? (
          <EmptyState
            icon={TrendingUp}
            title="No topics match this filter"
            description="Upload documents and complete exams to build topic-level mastery evidence."
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filteredTopics.map((topic) => (
              <Card key={topic.topic_id} className="flex flex-col justify-between">
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <StatusBadge status={topic.label} />
                    <TrendBadge direction={topic.trend_direction} delta={topic.trend_delta} />
                  </div>
                  <CardTitle className="mt-2 text-base">
                    <Link
                      to={`/progress/topics/${topic.topic_id}`}
                      className="hover:text-primary hover:underline"
                    >
                      {topic.topic_name}
                    </Link>
                  </CardTitle>
                  <CardDescription className="truncate">{topic.document_title}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-muted-foreground">Mastery</span>
                      <span className="font-numeric font-semibold">
                        {topic.n_questions > 0 ? formatPercent(topic.mastery) : "—"}
                      </span>
                    </div>
                    <Progress value={topic.n_questions > 0 ? topic.mastery * 100 : 0} />
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span className="font-numeric">
                      {topic.n_questions} Qs · {topic.n_attempts} attempt
                      {topic.n_attempts === 1 ? "" : "s"}
                    </span>
                    <Link
                      to={`/progress/topics/${topic.topic_id}`}
                      className="font-medium text-primary hover:underline"
                    >
                      Inspect evidence →
                    </Link>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* Review 3 passages dialog */}
      <Dialog open={Boolean(reviewRec)} onOpenChange={(open) => !open && setReviewRec(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>Review passages: {reviewRec?.topic_name}</DialogTitle>
            <DialogDescription>
              Top source passages from {reviewRec?.document_title}. Click any passage to open the
              PDF page.
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[60vh] space-y-3 overflow-y-auto pr-1">
            {(reviewRec?.review_passages ?? []).map((passage) => (
              <div
                key={passage.chunk_id}
                className="space-y-2 rounded-card border border-evidence-border bg-evidence-bg p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="evidence">
                    p.{passage.page_start}
                    {passage.page_end !== passage.page_start ? `–${passage.page_end}` : ""}
                  </Badge>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setReviewRec(null);
                      openPassage(passage);
                    }}
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    Open PDF page
                  </Button>
                </div>
                <p className="evidence-prose text-sm text-evidence-foreground">{passage.excerpt}</p>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>

      <SourceViewer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}

export default ProgressPage;
