import {
  ClipboardCheck,
  FileText,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser } from "@/features/auth/api";
import {
  useChatSessionQuery,
  useChatSessionsQuery,
  useCreateChatSessionMutation,
} from "@/features/chat/api";
import { ChatPanel } from "@/features/chat/components/ChatPanel";
import { useDocumentsQuery } from "@/features/documents/api";
import { DocumentCard } from "@/features/documents/components/DocumentCard";
import { UploadDropzone } from "@/features/documents/components/UploadDropzone";

export function WorkspacePage() {
  const meQuery = useCurrentUser();
  const docsQuery = useDocumentsQuery({ limit: 12 });
  const sessionsQuery = useChatSessionsQuery(5);
  const createChatMutation = useCreateChatSessionMutation();

  const [inlineChatOpen, setInlineChatOpen] = useState(false);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);

  const activeSessionQuery = useChatSessionQuery(
    inlineChatOpen ? (activeSessionId ?? undefined) : undefined
  );

  const docs = docsQuery.data?.items ?? [];
  const readyDocs = docs.filter((doc) => doc.status === "ready");
  const firstName = meQuery.data?.name.split(" ")[0] ?? "Student";

  const handleOpenAskQuestions = () => {
    setInlineChatOpen(true);
    if (activeSessionId) {
      return;
    }
    const existingSessions = sessionsQuery.data?.items ?? [];
    if (existingSessions.length > 0) {
      setActiveSessionId(existingSessions[0].id);
      return;
    }
    createChatMutation.mutate(
      { document_ids: readyDocs.map((d) => d.id) },
      {
        onSuccess: (created) => {
          setActiveSessionId(created.id);
        },
      }
    );
  };

  const handleStartFreshChat = () => {
    setInlineChatOpen(true);
    createChatMutation.mutate(
      { document_ids: readyDocs.map((d) => d.id) },
      {
        onSuccess: (created) => {
          setActiveSessionId(created.id);
        },
      }
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={<Badge variant="evidence">Evidence you can see</Badge>}
        title={`Welcome back, ${firstName}`}
        description="Upload your study PDFs, ask page-cited questions, and test your mastery with source-verified MCQs."
      />

      <UploadDropzone />

      {/* Action bar shown once at least one document is ready */}
      {readyDocs.length > 0 ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={handleOpenAskQuestions}
            className="flex min-h-[76px] items-center gap-4 rounded-card border border-primary/40 bg-primary-soft/50 p-4 text-left transition-colors hover:border-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-control bg-primary text-primary-foreground">
              <MessageSquare className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-base font-semibold text-foreground">Ask questions</p>
              <p className="text-xs text-muted-foreground">
                Open source-grounded chat across {readyDocs.length} ready PDF
                {readyDocs.length === 1 ? "" : "s"}
              </p>
            </div>
          </button>

          <Link
            to="/exams/new"
            className="flex min-h-[76px] items-center gap-4 rounded-card border border-border bg-surface p-4 text-left shadow-card transition-colors hover:border-primary hover:bg-surface-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-control bg-evidence-bg text-evidence">
              <ClipboardCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-base font-semibold text-foreground">Generate exam</p>
              <p className="text-xs text-muted-foreground">
                Create a timed MCQ exam verified against your sources
              </p>
            </div>
          </Link>
        </div>
      ) : null}

      {/* Inline Learn chat panel */}
      {inlineChatOpen && readyDocs.length > 0 ? (
        <section aria-label="Study chat workspace" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
              <h2 className="text-base font-semibold text-foreground">Learn Mode</h2>
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={handleStartFreshChat}
                disabled={createChatMutation.isPending}
              >
                New chat
              </Button>
              {activeSessionId ? (
                <Button asChild size="sm" variant="ghost">
                  <Link to={`/chat/${activeSessionId}`}>Full screen</Link>
                </Button>
              ) : null}
            </div>
          </div>

          {createChatMutation.isPending || activeSessionQuery.isPending ? (
            <RouteLoading />
          ) : createChatMutation.isError ? (
            <ErrorState
              title="Could not open chat"
              message={createChatMutation.error.message}
              onRetry={handleStartFreshChat}
            />
          ) : activeSessionQuery.isError ? (
            <ErrorState
              title="Could not load chat session"
              message={activeSessionQuery.error.message}
              onRetry={() => void activeSessionQuery.refetch()}
            />
          ) : activeSessionQuery.data ? (
            <ChatPanel session={activeSessionQuery.data} />
          ) : null}
        </section>
      ) : null}

      {/* Document cards & live processing steppers */}
      <section aria-label="Your study documents" className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-foreground">Study Documents</h2>
          {docs.length > 0 ? (
            <Button asChild variant="ghost" size="sm">
              <Link to="/documents">View all</Link>
            </Button>
          ) : null}
        </div>

        {docsQuery.isPending ? (
          <div className="space-y-3">
            <Skeleton className="h-24 w-full rounded-card" />
            <Skeleton className="h-24 w-full rounded-card" />
          </div>
        ) : docsQuery.isError ? (
          <ErrorState
            title="Could not load documents"
            message={docsQuery.error.message}
            onRetry={() => void docsQuery.refetch()}
          />
        ) : docs.length === 0 ? (
          <Card>
            <CardContent className="p-2">
              <EmptyState
                icon={FileText}
                title="No PDFs uploaded yet"
                description="Drop your lecture notes, textbook chapters, or study guides above to start asking cited questions and generating exams."
              />
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {docs.map((doc) => (
              <DocumentCard key={doc.id} document={doc} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default WorkspacePage;
