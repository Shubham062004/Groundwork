import {
  AlertTriangle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  ScanText,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { StatusBadge, type SemanticStatus } from "@/components/common/StatusBadge";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useDocumentDetailQuery,
  useDocumentPageQuery,
  useRetryDocumentMutation,
} from "@/features/documents/api";
import { ProcessingStepper } from "@/features/documents/components/ProcessingStepper";
import { TopicEditor } from "@/features/documents/components/TopicEditor";
import { formatBytes, formatDateTime } from "@/lib/formatters";

function toJobStatusBadge(status: string): SemanticStatus {
  if (status === "completed") return "ready";
  if (status === "running") return "processing";
  if (status === "failed") return "failed";
  return "uploaded";
}

export function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const detailQuery = useDocumentDetailQuery(id);
  const retryMutation = useRetryDocumentMutation();
  const [previewPage, setPreviewPage] = useState(1);

  const doc = detailQuery.data;
  const pageQuery = useDocumentPageQuery(
    doc?.status === "ready" ? doc.id : undefined,
    previewPage
  );

  if (detailQuery.isPending) {
    return <RouteLoading />;
  }

  if (detailQuery.isError) {
    return (
      <ErrorState
        title="Could not load document"
        message={detailQuery.error.message}
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  if (!doc) {
    return null;
  }

  const stageSeconds =
    (doc.latest_job?.metrics_json?.stage_seconds as Record<string, number> | undefined) ?? {};

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={
          <Link
            to="/documents"
            className="inline-flex min-h-[36px] items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Documents
          </Link>
        }
        title={doc.title}
        description={`${doc.original_filename} · ${formatBytes(doc.size_bytes)} · ${doc.page_count} pages`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={doc.status} />
            <Button asChild variant="outline" size="sm">
              <a href={`/api/v1/documents/${doc.id}/file`} target="_blank" rel="noreferrer">
                <ExternalLink className="h-4 w-4" />
                Open PDF
              </a>
            </Button>
            {doc.status === "ready" ? (
              <Button asChild size="sm">
                <Link to={`/exams/new?doc=${doc.id}`}>
                  <Sparkles className="h-4 w-4" />
                  Generate exam
                </Link>
              </Button>
            ) : null}
          </div>
        }
      />

      {doc.ocr_warning ? (
        <Alert variant="warning" role="status">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">OCR quality warning</p>
            <p className="mt-0.5 text-sm">{doc.ocr_warning}</p>
          </div>
        </Alert>
      ) : null}

      {doc.status !== "ready" ? (
        <Card>
          <CardHeader>
            <CardTitle>Ingestion Progress</CardTitle>
          </CardHeader>
          <CardContent>
            <ProcessingStepper
              status={doc.status}
              job={doc.latest_job}
              errorMessage={doc.error_message}
              retrying={retryMutation.isPending}
              onRetry={() => retryMutation.mutate(doc.id)}
            />
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Pages</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{doc.page_count}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">OCR Pages</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{doc.ocr_page_count}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Indexed Chunks</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{doc.chunk_count}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Topics</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{doc.topic_count}</p>
          </CardContent>
        </Card>
      </div>

      <TopicEditor documentId={doc.id} documentReady={doc.status === "ready"} />

      <Card>
        <CardHeader>
          <CardTitle>Processing Timeline</CardTitle>
          <CardDescription>Background job attempts and per-stage execution durations.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {Object.keys(stageSeconds).length > 0 ? (
            <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
              {Object.entries(stageSeconds).map(([stage, seconds]) => (
                <div
                  key={stage}
                  className="rounded-control border border-border bg-surface-muted/50 px-3 py-2"
                >
                  <p className="text-xs capitalize text-muted-foreground">{stage}</p>
                  <p className="mt-0.5 font-numeric text-sm font-semibold">{seconds.toFixed(2)}s</p>
                </div>
              ))}
            </div>
          ) : null}

          <div className="space-y-2">
            {doc.jobs.map((job) => (
              <div
                key={job.id}
                className="flex flex-col gap-2 rounded-control border border-border p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={toJobStatusBadge(job.status)} label={job.status} />
                  <span className="font-medium capitalize">{job.kind}</span>
                  <span className="text-xs text-muted-foreground">
                    Stage: {job.stage} · Attempt #{job.attempts}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 font-numeric text-xs text-muted-foreground">
                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{formatDateTime(job.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {doc.status === "ready" ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle>Extracted Page Text</CardTitle>
                <CardDescription>
                  Inspect normalized native or OCR text stored per page.
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  size="icon"
                  variant="outline"
                  disabled={previewPage <= 1}
                  onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
                  aria-label="Previous page"
                >
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                <span className="font-numeric text-sm">
                  Page {previewPage} / {doc.page_count}
                </span>
                <Button
                  size="icon"
                  variant="outline"
                  disabled={previewPage >= doc.page_count}
                  onClick={() => setPreviewPage((p) => Math.min(doc.page_count, p + 1))}
                  aria-label="Next page"
                >
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {pageQuery.isPending ? (
              <Skeleton className="h-40 w-full" />
            ) : pageQuery.isError ? (
              <ErrorState
                title="Could not load page text"
                message={pageQuery.error.message}
                onRetry={() => void pageQuery.refetch()}
              />
            ) : (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  {pageQuery.data.extraction_method === "ocr" ? (
                    <Badge variant="evidence">
                      <ScanText className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        OCR text
                        {pageQuery.data.ocr_confidence != null
                          ? ` (${pageQuery.data.ocr_confidence.toFixed(0)}% conf)`
                          : ""}
                      </span>
                    </Badge>
                  ) : (
                    <Badge variant="neutral">Native PDF text</Badge>
                  )}
                  <span className="font-numeric text-xs text-muted-foreground">
                    {pageQuery.data.char_count} characters
                  </span>
                </div>
                <pre className="evidence-prose max-h-96 overflow-y-auto whitespace-pre-wrap rounded-control border border-evidence-border/60 bg-evidence-bg/40 p-4 text-sm text-foreground">
                  {pageQuery.data.text || "(No text extracted from this page)"}
                </pre>
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export default DocumentDetailPage;
