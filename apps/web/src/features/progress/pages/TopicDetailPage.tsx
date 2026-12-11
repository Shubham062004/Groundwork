import { ArrowLeft, BookOpen, Calendar, CheckCircle2, FileWarning, XCircle } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { SourceViewer, type SourceViewerTarget } from "@/components/common/SourceViewer";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useTopicDetailQuery } from "@/features/progress/api";
import type { TopicMistakeResponse, TopicPassagePreview } from "@/lib/api-types";
import { formatPercent, formatRelativeDate } from "@/lib/formatters";

export function TopicDetailPage() {
  const { id } = useParams<{ id: string }>();
  const detailQuery = useTopicDetailQuery(id);
  const [activeSource, setActiveSource] = useState<SourceViewerTarget | null>(null);

  if (detailQuery.isPending) {
    return <RouteLoading />;
  }

  if (detailQuery.isError) {
    return (
      <ErrorState
        title="Could not load topic details"
        message={detailQuery.error.message}
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const topic = detailQuery.data;
  if (!topic) return null;

  const openMistakeSource = (m: TopicMistakeResponse) => {
    const src = m.sources[0];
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
        eyebrow={
          <Link
            to="/progress"
            className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Progress
          </Link>
        }
        title={topic.topic_name}
        description={`From ${topic.document_title}`}
        actions={<StatusBadge status={topic.label} />}
      />

      {/* Explainable metrics behind the label */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Weighted Mastery</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">
              {topic.n_questions > 0 ? formatPercent(topic.mastery) : "—"}
            </p>
            <p className="mt-0.5 font-numeric text-xs text-muted-foreground">
              α={topic.alpha.toFixed(2)} · β={topic.beta.toFixed(2)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Raw Accuracy</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">
              {topic.accuracy != null ? formatPercent(topic.accuracy) : "—"}
            </p>
            <p className="mt-0.5 font-numeric text-xs text-muted-foreground">
              {topic.n_questions} question{topic.n_questions === 1 ? "" : "s"} answered
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Practice Sessions</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{topic.n_attempts}</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {topic.n_questions < 5 || topic.n_attempts <= 1
                ? "Needs ≥5 Qs & ≥2 attempts for label"
                : "Sufficient evidence"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Last Practised</p>
            <p className="mt-1 inline-flex items-center gap-1.5 text-base font-semibold">
              <Calendar className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                {topic.last_practiced_at ? formatRelativeDate(topic.last_practiced_at) : "Never"}
              </span>
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Key Source Passages */}
      {topic.source_passages.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Core Study Passages</CardTitle>
            <CardDescription>
              Direct excerpts from your PDF assigned to this topic.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {topic.source_passages.map((p) => (
              <div
                key={p.chunk_id}
                className="flex flex-col gap-3 rounded-card border border-evidence-border bg-evidence-bg/60 p-4 sm:flex-row sm:items-start sm:justify-between"
              >
                <div className="space-y-1">
                  <Badge variant="evidence">
                    {p.document_title} · p.{p.page_start}
                  </Badge>
                  <p className="evidence-prose text-sm text-evidence-foreground">{p.excerpt}</p>
                </div>
                <Button
                  size="sm"
                  variant="evidence"
                  onClick={() => openPassage(p)}
                  className="shrink-0"
                >
                  <BookOpen className="h-3.5 w-3.5" />
                  View source
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {/* Recent Mistakes */}
      <section aria-label="Recent mistakes" className="space-y-3">
        <h2 className="text-base font-semibold text-foreground">
          Recent Mistakes ({topic.recent_mistakes.length})
        </h2>

        {topic.recent_mistakes.length === 0 ? (
          <EmptyState
            icon={CheckCircle2}
            title="No recorded mistakes on this topic"
            description="Incorrect or skipped questions from completed exams on this topic will appear here with explanations and PDF links."
          />
        ) : (
          <div className="space-y-3">
            {topic.recent_mistakes.map((m) => {
              const src = m.sources[0];
              return (
                <Card key={`${m.attempt_id}-${m.question_id}`}>
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Badge variant="danger">
                          <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            {m.selected_key ? `Chosen: ${m.selected_key}` : "Unanswered"} ·
                            Correct: {m.correct_key}
                          </span>
                        </Badge>
                        <Link
                          to={`/attempts/${m.attempt_id}/result`}
                          className="font-medium text-primary hover:underline"
                        >
                          {m.exam_title}
                        </Link>
                        <span className="text-muted-foreground">
                          {formatRelativeDate(m.submitted_at)}
                        </span>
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
                          onClick={() => openMistakeSource(m)}
                        >
                          <BookOpen className="h-3.5 w-3.5" />
                          View source (p.{src.page_start})
                        </Button>
                      ) : null}
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="text-sm font-medium text-foreground">{m.prompt}</p>
                    <Alert variant="default" className="bg-surface-muted/40">
                      <p className="text-sm text-foreground">{m.explanation}</p>
                    </Alert>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      <SourceViewer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}

export default TopicDetailPage;
