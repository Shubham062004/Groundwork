import {
  ArrowRight,
  ClipboardCheck,
  FileText,
  MessagesSquare,
  Play,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useProgressOverviewQuery } from "@/features/progress/api";
import { formatRelativeDate } from "@/lib/formatters";

export function DashboardPage() {
  const overviewQuery = useProgressOverviewQuery();

  if (overviewQuery.isPending) {
    return <RouteLoading />;
  }

  if (overviewQuery.isError) {
    return (
      <ErrorState
        title="Could not load dashboard"
        message={overviewQuery.error.message}
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Your current study focus, unfinished sessions, and recent documents and exams."
      />

      {/* Stats row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Ready PDFs</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">
              {data.ready_documents}
              <span className="text-sm font-normal text-muted-foreground">
                {" "}
                / {data.total_documents}
              </span>
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Completed Attempts</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">{data.completed_attempts}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Average Score</p>
            <p className="mt-1 font-numeric text-2xl font-semibold">
              {data.average_percentage != null ? `${Math.round(data.average_percentage)}%` : "—"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Topic Mastery</p>
            <p className="mt-1 font-numeric text-sm font-semibold">
              <span className="text-success">{data.topics_strong} strong</span> ·{" "}
              <span className="text-warning">{data.topics_needs_revision} needs revision</span>
            </p>
            <p className="mt-0.5 font-numeric text-xs text-muted-foreground">
              {data.topics_developing} developing · {data.topics_not_enough_data} low data
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Single Next Step card */}
      <Card className="border-primary/40 bg-primary-soft/40">
        <CardHeader className="pb-3">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-primary">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            <span>Recommended next step</span>
          </div>
          <CardTitle className="text-xl">{data.next_step.title}</CardTitle>
          <CardDescription className="text-foreground/80">
            {data.next_step.description}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button asChild>
            <Link to={data.next_step.href}>
              <span>{data.next_step.cta_label}</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        </CardContent>
      </Card>

      {/* Continue section: in-progress attempt & recent chats */}
      {data.in_progress_attempt_id || data.recent_chats.length > 0 ? (
        <section aria-label="Continue studying" className="space-y-3">
          <h2 className="text-base font-semibold text-foreground">Continue</h2>
          <div className="grid gap-4 md:grid-cols-2">
            {data.in_progress_attempt_id ? (
              <Card className="border-warning-border">
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <StatusBadge status="in_progress" />
                    <Badge variant="neutral">Unfinished attempt</Badge>
                  </div>
                  <CardTitle className="mt-1 text-base">{data.in_progress_exam_title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <Button asChild size="sm">
                    <Link to={`/attempts/${data.in_progress_attempt_id}`}>
                      <Play className="h-3.5 w-3.5" />
                      Resume exam
                    </Link>
                  </Button>
                </CardContent>
              </Card>
            ) : null}

            {data.recent_chats.map((chat) => (
              <Card key={chat.id}>
                <CardContent className="flex items-center justify-between gap-3 p-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <MessagesSquare className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Study chat · {formatRelativeDate(chat.updated_at)}</span>
                    </div>
                    <p className="mt-1 truncate text-sm font-semibold">{chat.title}</p>
                  </div>
                  <Button asChild size="sm" variant="outline" className="shrink-0">
                    <Link to={`/chat/${chat.id}`}>Open</Link>
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>
      ) : null}

      {/* Recent Exams & Recent Documents */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Recent Exams</CardTitle>
              </div>
              <Button asChild variant="ghost" size="sm">
                <Link to="/exams">All exams</Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {data.recent_exams.length === 0 ? (
              <EmptyState
                icon={ClipboardCheck}
                title="No exams yet"
                description="Generate an exam from your ready PDFs to evaluate mastery."
                action={
                  <Button asChild size="sm" variant="outline">
                    <Link to="/exams/new">New exam</Link>
                  </Button>
                }
              />
            ) : (
              <ul className="space-y-2">
                {data.recent_exams.map((exam) => (
                  <li key={exam.id}>
                    <Link
                      to={`/exams/${exam.id}`}
                      className="flex min-h-[52px] items-center justify-between gap-3 rounded-control border border-border p-3 transition-colors hover:bg-surface-muted/50"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-foreground">{exam.title}</p>
                        <p className="font-numeric text-xs text-muted-foreground">
                          {exam.question_count} Qs · {formatRelativeDate(exam.created_at)}
                        </p>
                      </div>
                      <StatusBadge status={exam.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Recent Documents</CardTitle>
              </div>
              <Button asChild variant="ghost" size="sm">
                <Link to="/documents">All docs</Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {data.recent_documents.length === 0 ? (
              <EmptyState
                icon={TrendingUp}
                title="No documents yet"
                description="Upload a study PDF from the Workspace to begin."
                action={
                  <Button asChild size="sm" variant="outline">
                    <Link to="/">Upload PDF</Link>
                  </Button>
                }
              />
            ) : (
              <ul className="space-y-2">
                {data.recent_documents.map((doc) => (
                  <li key={doc.id}>
                    <Link
                      to={`/documents/${doc.id}`}
                      className="flex min-h-[52px] items-center justify-between gap-3 rounded-control border border-border p-3 transition-colors hover:bg-surface-muted/50"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-foreground">{doc.title}</p>
                        <p className="font-numeric text-xs text-muted-foreground">
                          {doc.page_count} pages · {formatRelativeDate(doc.created_at)}
                        </p>
                      </div>
                      <StatusBadge status={doc.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default DashboardPage;
