import { useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  BookSearch,
  Check,
  ChevronDown,
  Copy,
  Send,
  Sparkles,
  Square,
} from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { SourceViewer, type SourceViewerTarget } from "@/components/common/SourceViewer";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Textarea } from "@/components/ui/textarea";
import {
  chatKeys,
  streamChatMessage,
  useUpdateChatSessionMutation,
  type StreamSourcePreview,
} from "@/features/chat/api";
import { DocumentScopeSelector } from "@/features/chat/components/DocumentScopeSelector";
import { MarkdownAnswer } from "@/features/chat/components/MarkdownAnswer";
import { useDocumentsQuery } from "@/features/documents/api";
import type {
  ChatCitation,
  ChatMessageResponse,
  ChatSessionDetailResponse,
} from "@/lib/api-types";
import { cn } from "@/lib/utils";

function toViewerTarget(citation: ChatCitation): SourceViewerTarget {
  return {
    sourceLabel: citation.source_label,
    documentId: citation.document_id,
    documentTitle: citation.document_title,
    pageStart: citation.page_start,
    pageEnd: citation.page_end,
    excerpt: citation.excerpt,
    extractionMethod: citation.extraction_method,
    documentAvailable: true,
  };
}

function CopyAnswerButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard write unavailable.
    }
  };

  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      onClick={() => void handleCopy()}
      aria-label="Copy answer"
      className="h-8 px-2 text-xs text-muted-foreground"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-success" /> : <Copy className="h-3.5 w-3.5" />}
      <span>{copied ? "Copied" : "Copy"}</span>
    </Button>
  );
}

export function ChatPanel({ session }: { session: ChatSessionDetailResponse }) {
  const queryClient = useQueryClient();
  const docsQuery = useDocumentsQuery({ status: "ready", limit: 50 });
  const updateMutation = useUpdateChatSessionMutation(session.id);

  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [pendingUserText, setPendingUserText] = useState<string | null>(null);
  const [streamText, setStreamText] = useState("");
  const [streamStatus, setStreamStatus] = useState<"completed" | "insufficient_evidence">(
    "completed"
  );
  const [streamCitations, setStreamCitations] = useState<ChatCitation[]>([]);
  const [streamPreviews, setStreamPreviews] = useState<StreamSourcePreview[]>([]);
  const [activeSource, setActiveSource] = useState<SourceViewerTarget | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [session.messages.length, streamText, pendingUserText]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const readyDocs = docsQuery.data?.items ?? [];

  const handleStop = () => {
    abortRef.current?.abort();
    setStreaming(false);
  };

  const handleSend = async (rawQuestion?: string) => {
    const question = (rawQuestion ?? input).trim();
    if (!question || streaming) {
      return;
    }

    setInput("");
    setStreamError(null);
    setPendingUserText(question);
    setStreamText("");
    setStreamStatus("completed");
    setStreamCitations([]);
    setStreamPreviews([]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChatMessage(
        session.id,
        { content: question, document_ids: session.document_ids },
        {
          signal: controller.signal,
          onMeta: (meta) => {
            setStreamPreviews(meta.sources ?? []);
            setStreamStatus(meta.sufficient_evidence ? "completed" : "insufficient_evidence");
          },
          onToken: (delta) => {
            setStreamText((prev) => prev + delta);
          },
          onCitations: (citations) => {
            setStreamCitations(citations);
          },
          onDone: (finalMessage: ChatMessageResponse) => {
            queryClient.setQueryData<ChatSessionDetailResponse>(
              chatKeys.detail(session.id),
              (prev) => {
                if (!prev) return prev;
                const userStub: ChatMessageResponse = {
                  id: `user-${Date.now()}`,
                  session_id: session.id,
                  role: "user",
                  content: question,
                  status: "completed",
                  model: null,
                  citations_json: null,
                  retrieval_json: null,
                  prompt_version: null,
                  created_at: new Date().toISOString(),
                };
                return {
                  ...prev,
                  messages: [...prev.messages, userStub, finalMessage],
                };
              }
            );
            setPendingUserText(null);
            setStreamText("");
            void queryClient.invalidateQueries({ queryKey: chatKeys.detail(session.id) });
            void queryClient.invalidateQueries({ queryKey: chatKeys.list() });
          },
          onError: (msg) => {
            setStreamError(msg);
          },
        }
      );
    } catch (error) {
      if ((error as Error).name !== "AbortError") {
        setStreamError((error as Error).message || "Failed to stream answer");
      }
      void queryClient.invalidateQueries({ queryKey: chatKeys.detail(session.id) });
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSend();
    }
  };

  const messages = session.messages;

  return (
    <div className="flex flex-col gap-4">
      {/* Scope bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-border bg-surface px-4 py-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-foreground">{session.title}</h2>
          <p className="text-xs text-muted-foreground">
            Answers cite pages from your selected documents only.
          </p>
        </div>
        <DocumentScopeSelector
          readyDocuments={readyDocs}
          selectedIds={session.document_ids}
          saving={updateMutation.isPending}
          onSaveScope={(nextIds) => updateMutation.mutate({ document_ids: nextIds })}
        />
      </div>

      {/* Messages area */}
      <div className="space-y-4">
        {messages.length === 0 && !pendingUserText ? (
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2 text-primary">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                <span className="text-sm font-semibold">Ask your study materials</span>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Ask for explanations, definitions, comparisons, or worked examples. Click any amber
                citation chip to inspect the exact PDF page.
              </p>
              {session.suggested_questions.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {session.suggested_questions.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void handleSend(prompt)}
                      className="min-h-[40px] rounded-control border border-border bg-surface-muted/60 px-3 py-2 text-left text-xs font-medium text-foreground transition-colors hover:border-primary hover:bg-primary-soft/50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              ) : null}
            </CardContent>
          </Card>
        ) : null}

        {messages.map((msg) => {
          if (msg.role === "user") {
            return (
              <div key={msg.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-card bg-primary px-4 py-3 text-sm text-primary-foreground sm:max-w-[75%]">
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                </div>
              </div>
            );
          }

          if (msg.status === "insufficient_evidence") {
            return (
              <Alert key={msg.id} variant="evidence" role="status" className="flex-col gap-2">
                <div className="flex items-center gap-2 font-semibold text-evidence">
                  <BookSearch className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Not enough evidence in selected documents</span>
                </div>
                <p className="text-sm text-foreground">{msg.content}</p>
              </Alert>
            );
          }

          const citations = msg.citations_json ?? [];
          return (
            <Card key={msg.id} className="overflow-hidden">
              <CardContent className="space-y-3 p-4">
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="neutral">Grounded answer</Badge>
                  <CopyAnswerButton text={msg.content} />
                </div>

                <MarkdownAnswer
                  content={msg.content}
                  citations={citations}
                  onSelectCitation={(c) => setActiveSource(toViewerTarget(c))}
                />

                {citations.length > 0 ? (
                  <Collapsible>
                    <CollapsibleTrigger asChild>
                      <Button variant="ghost" size="sm" className="h-8 gap-1.5 px-2 text-xs">
                        <BookOpen className="h-3.5 w-3.5 text-evidence" aria-hidden="true" />
                        <span>Sources used ({citations.length})</span>
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="mt-2 space-y-2">
                      {citations.map((c) => (
                        <div
                          key={`${msg.id}-${c.source_label}-${c.chunk_id}`}
                          className="flex flex-col gap-2 rounded-control border border-evidence-border bg-evidence-bg/60 p-3 sm:flex-row sm:items-start sm:justify-between"
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge variant="evidence">{c.source_label}</Badge>
                              <span className="text-xs font-semibold text-foreground">
                                {c.document_title} · p.{c.page_start}
                                {c.page_end !== c.page_start ? `-${c.page_end}` : ""}
                              </span>
                            </div>
                            <p className="evidence-prose text-xs text-evidence-foreground">
                              {c.excerpt}
                            </p>
                          </div>
                          <Button
                            size="sm"
                            variant="evidence"
                            onClick={() => setActiveSource(toViewerTarget(c))}
                            className="shrink-0"
                          >
                            View source
                          </Button>
                        </div>
                      ))}
                    </CollapsibleContent>
                  </Collapsible>
                ) : null}
              </CardContent>
            </Card>
          );
        })}

        {/* Active streaming turn */}
        {pendingUserText ? (
          <div className="flex justify-end">
            <div className="max-w-[85%] rounded-card bg-primary px-4 py-3 text-sm text-primary-foreground sm:max-w-[75%]">
              <p className="whitespace-pre-wrap">{pendingUserText}</p>
            </div>
          </div>
        ) : null}

        {streaming || streamText ? (
          <div aria-live="polite">
            {streamStatus === "insufficient_evidence" ? (
              <Alert variant="evidence" role="status" className="flex-col gap-2">
                <div className="flex items-center gap-2 font-semibold text-evidence">
                  <BookSearch className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Not enough evidence in selected documents</span>
                </div>
                <p className="text-sm text-foreground">{streamText}</p>
              </Alert>
            ) : (
              <Card>
                <CardContent className="space-y-3 p-4">
                  <Badge variant="default">Thinking with your sources...</Badge>
                  <MarkdownAnswer
                    content={streamText}
                    citations={streamCitations}
                    sourcePreviews={streamPreviews}
                    streaming={streaming}
                    onSelectCitation={(c) => setActiveSource(toViewerTarget(c))}
                  />
                </CardContent>
              </Card>
            )}
          </div>
        ) : null}

        {streamError ? (
          <Alert variant="danger" role="alert">
            <span>{streamError}</span>
          </Alert>
        ) : null}

        <div ref={endRef} />
      </div>

      {/* Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void handleSend();
        }}
        className="sticky bottom-16 z-20 rounded-card border border-border bg-surface p-3 shadow-card lg:bottom-4"
      >
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label htmlFor="chat-question-input" className="sr-only">
              Ask a question about your documents
            </label>
            <Textarea
              id="chat-question-input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question grounded in your PDFs... (Enter to send, Shift+Enter for new line)"
              rows={2}
              className={cn("min-h-[56px] resize-none border-0 bg-transparent p-1 focus-visible:ring-0")}
            />
          </div>
          <div className="flex shrink-0 items-center justify-end gap-2">
            {streaming ? (
              <Button type="button" variant="outline" size="sm" onClick={handleStop}>
                <Square className="h-3.5 w-3.5" />
                Stop
              </Button>
            ) : (
              <Button type="submit" size="sm" disabled={!input.trim()}>
                <Send className="h-4 w-4" />
                Ask
              </Button>
            )}
          </div>
        </div>
      </form>

      <SourceViewer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}
