import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Flag,
  LayoutGrid,
  Send,
  WifiOff,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { ErrorState } from "@/components/common/ErrorState";
import { RouteLoading } from "@/components/common/RouteLoading";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import {
  useAttemptDetailQuery,
  useSubmitAttemptMutation,
  useUpsertAnswerMutation,
  type SaveAnswerPayload,
} from "@/features/attempts/api";
import { api } from "@/lib/api-client";
import type { AttemptAnswerStateResponse } from "@/lib/api-types";
import { formatDurationSeconds } from "@/lib/formatters";
import { cn } from "@/lib/utils";

function readOfflineQueue(attemptId: string): Record<string, SaveAnswerPayload> {
  try {
    const raw = window.localStorage.getItem(`gw.attempt.queue.${attemptId}`);
    if (!raw) return {};
    return JSON.parse(raw) as Record<string, SaveAnswerPayload>;
  } catch {
    return {};
  }
}

function writeOfflineQueue(attemptId: string, queue: Record<string, SaveAnswerPayload>): void {
  try {
    if (Object.keys(queue).length === 0) {
      window.localStorage.removeItem(`gw.attempt.queue.${attemptId}`);
    } else {
      window.localStorage.setItem(`gw.attempt.queue.${attemptId}`, JSON.stringify(queue));
    }
  } catch {
    // Ignore storage restriction.
  }
}

export function AttemptPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const attemptQuery = useAttemptDetailQuery(id);
  const upsertMutation = useUpsertAnswerMutation(id ?? "");
  const submitMutation = useSubmitAttemptMutation(id ?? "");

  const [currentIdx, setCurrentIdx] = useState(0);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [queuedMap, setQueuedMap] = useState<Record<string, SaveAnswerPayload>>(() =>
    id ? readOfflineQueue(id) : {}
  );
  const [remainingSeconds, setRemainingSeconds] = useState<number | null>(null);
  const [timerAnnouncement, setTimerAnnouncement] = useState("");
  const announcedMarksRef = useRef<{ fiveMin: boolean; oneMin: boolean }>({
    fiveMin: false,
    oneMin: false,
  });
  const questionStartMsRef = useRef<number>(Date.now());
  const autoSubmittedRef = useRef(false);

  const attempt = attemptQuery.data;

  // Redirect to result view once finalized
  useEffect(() => {
    if (attempt && attempt.status !== "in_progress") {
      navigate(`/attempts/${attempt.id}/result`, { replace: true });
    }
  }, [attempt, navigate]);

  // Synchronize countdown with server remaining_seconds
  useEffect(() => {
    if (!attempt || attempt.remaining_seconds === null) {
      setRemainingSeconds(null);
      return;
    }
    const deadlineClientMs = Date.now() + attempt.remaining_seconds * 1000;
    const tick = () => {
      const left = Math.max(0, Math.ceil((deadlineClientMs - Date.now()) / 1000));
      setRemainingSeconds(left);

      if (left <= 300 && left > 60 && !announcedMarksRef.current.fiveMin) {
        announcedMarksRef.current.fiveMin = true;
        setTimerAnnouncement("5 minutes remaining");
      } else if (left <= 60 && left > 0 && !announcedMarksRef.current.oneMin) {
        announcedMarksRef.current.oneMin = true;
        setTimerAnnouncement("1 minute remaining");
      }

      if (left === 0 && !autoSubmittedRef.current && attempt.status === "in_progress") {
        autoSubmittedRef.current = true;
        submitMutation.mutate(undefined, {
          onSettled: () => navigate(`/attempts/${attempt.id}/result`, { replace: true }),
        });
      }
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [attempt, navigate, submitMutation]);

  // Online / offline tracking and automatic queue replay
  const flushQueue = useCallback(async () => {
    if (!id) return;
    const entries = Object.values(readOfflineQueue(id));
    if (entries.length === 0) return;

    const remaining: Record<string, SaveAnswerPayload> = {};
    for (const item of entries) {
      try {
        await api.put(`/api/v1/attempts/${id}/answers/${item.questionId}`, {
          selected_key: item.selected_key,
          flagged: item.flagged,
          time_spent_ms: item.time_spent_ms,
        });
      } catch {
        remaining[item.questionId] = item;
      }
    }
    writeOfflineQueue(id, remaining);
    setQueuedMap(remaining);
  }, [id]);

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true);
      void flushQueue();
    };
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, [flushQueue]);

  useEffect(() => {
    questionStartMsRef.current = Date.now();
  }, [currentIdx]);

  const answersMap = useMemo(() => {
    const map = new Map<string, AttemptAnswerStateResponse>();
    for (const ans of attempt?.answers ?? []) {
      map.set(ans.question_id, ans);
    }
    for (const queued of Object.values(queuedMap)) {
      map.set(queued.questionId, {
        question_id: queued.questionId,
        selected_key: queued.selected_key,
        flagged: queued.flagged,
        time_spent_ms: queued.time_spent_ms,
        answered_at: queued.selected_key ? new Date().toISOString() : null,
      });
    }
    return map;
  }, [attempt?.answers, queuedMap]);

  const questions = attempt?.questions ?? [];
  const currentQuestion = questions[currentIdx];

  const persistAnswer = useCallback(
    (questionId: string, nextSelected: string | null, nextFlagged: boolean) => {
      if (!id) return;
      const prev = answersMap.get(questionId);
      const elapsed = Math.max(0, Date.now() - questionStartMsRef.current);
      questionStartMsRef.current = Date.now();
      const payload: SaveAnswerPayload = {
        questionId,
        selected_key: nextSelected,
        flagged: nextFlagged,
        time_spent_ms: (prev?.time_spent_ms ?? 0) + elapsed,
      };

      if (!navigator.onLine) {
        const nextQueue = { ...readOfflineQueue(id), [questionId]: payload };
        writeOfflineQueue(id, nextQueue);
        setQueuedMap(nextQueue);
        return;
      }

      upsertMutation.mutate(payload, {
        onError: () => {
          const nextQueue = { ...readOfflineQueue(id), [questionId]: payload };
          writeOfflineQueue(id, nextQueue);
          setQueuedMap(nextQueue);
        },
      });
    },
    [answersMap, id, upsertMutation]
  );

  const handleSelectOption = useCallback(
    (optionKey: string) => {
      if (!currentQuestion) return;
      const existing = answersMap.get(currentQuestion.id);
      persistAnswer(currentQuestion.id, optionKey, existing?.flagged ?? false);
    },
    [answersMap, currentQuestion, persistAnswer]
  );

  const handleToggleFlag = useCallback(() => {
    if (!currentQuestion) return;
    const existing = answersMap.get(currentQuestion.id);
    persistAnswer(
      currentQuestion.id,
      existing?.selected_key ?? null,
      !(existing?.flagged ?? false)
    );
  }, [answersMap, currentQuestion, persistAnswer]);

  // Keyboard shortcuts: 1-4 select option, N/P next/prev, F flag
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (confirmOpen || paletteOpen) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable)
      ) {
        return;
      }
      if (!currentQuestion) return;

      if (["1", "2", "3", "4"].includes(event.key)) {
        const idx = Number(event.key) - 1;
        const opt = currentQuestion.options[idx];
        if (opt) {
          event.preventDefault();
          handleSelectOption(opt.key);
        }
      } else if (event.key.toLowerCase() === "n") {
        event.preventDefault();
        setCurrentIdx((i) => Math.min(questions.length - 1, i + 1));
      } else if (event.key.toLowerCase() === "p") {
        event.preventDefault();
        setCurrentIdx((i) => Math.max(0, i - 1));
      } else if (event.key.toLowerCase() === "f") {
        event.preventDefault();
        handleToggleFlag();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    confirmOpen,
    currentQuestion,
    handleSelectOption,
    handleToggleFlag,
    paletteOpen,
    questions.length,
  ]);

  if (attemptQuery.isPending) {
    return (
      <div className="mx-auto max-w-content p-6">
        <RouteLoading />
      </div>
    );
  }

  if (attemptQuery.isError) {
    return (
      <div className="mx-auto max-w-lg p-6">
        <ErrorState
          title="Could not load attempt"
          message={attemptQuery.error.message}
          onRetry={() => void attemptQuery.refetch()}
        />
      </div>
    );
  }

  if (!attempt || !currentQuestion) {
    return null;
  }

  const currentAnswer = answersMap.get(currentQuestion.id);
  const answeredCount = questions.filter((q) => Boolean(answersMap.get(q.id)?.selected_key)).length;
  const flaggedCount = questions.filter((q) => Boolean(answersMap.get(q.id)?.flagged)).length;
  const unansweredCount = questions.length - answeredCount;
  const pendingQueueCount = Object.keys(queuedMap).length;

  const timerTone =
    remainingSeconds === null
      ? "neutral"
      : remainingSeconds <= 60
        ? "danger"
        : remainingSeconds <= 300
          ? "warning"
          : "neutral";

  const renderPaletteGrid = (closeSheet?: () => void) => (
    <div className="space-y-4">
      <div className="grid grid-cols-5 gap-2">
        {questions.map((q, idx) => {
          const ans = answersMap.get(q.id);
          const isCurrent = idx === currentIdx;
          const isAnswered = Boolean(ans?.selected_key);
          const isFlagged = Boolean(ans?.flagged);
          return (
            <button
              key={q.id}
              type="button"
              onClick={() => {
                setCurrentIdx(idx);
                closeSheet?.();
              }}
              aria-label={`Question ${idx + 1}${isAnswered ? ", answered" : ", unanswered"}${
                isFlagged ? ", flagged" : ""
              }`}
              className={cn(
                "relative flex h-11 items-center justify-center rounded-control border font-numeric text-sm font-medium transition-colors",
                isCurrent && "ring-2 ring-ring ring-offset-1",
                isAnswered
                  ? "border-primary bg-primary-soft text-primary"
                  : "border-border bg-surface text-foreground hover:bg-surface-muted"
              )}
            >
              <span>{idx + 1}</span>
              {isFlagged ? (
                <span
                  aria-hidden="true"
                  className="absolute right-1 top-1 h-2 w-2 rounded-full bg-amber-500"
                />
              ) : null}
            </button>
          );
        })}
      </div>

      <div className="space-y-1.5 border-t border-border pt-3 text-xs text-muted-foreground">
        <div className="flex justify-between">
          <span>Answered</span>
          <span className="font-numeric font-medium text-foreground">
            {answeredCount}/{questions.length}
          </span>
        </div>
        <div className="flex justify-between">
          <span>Flagged for review</span>
          <span className="font-numeric font-medium text-foreground">{flaggedCount}</span>
        </div>
      </div>

      <p className="text-[11px] text-muted-foreground">
        Shortcuts: <kbd className="rounded border px-1">1</kbd>–
        <kbd className="rounded border px-1">4</kbd> select ·{" "}
        <kbd className="rounded border px-1">N</kbd>/<kbd className="rounded border px-1">P</kbd>{" "}
        move · <kbd className="rounded border px-1">F</kbd> flag
      </p>
    </div>
  );

  return (
    <div className="min-h-screen bg-background">
      {/* Screen-reader timer milestone announcements */}
      <div className="sr-only" aria-live="polite" role="status">
        {timerAnnouncement}
      </div>

      {/* Sticky distraction-free exam bar */}
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-content flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <h1 className="truncate text-sm font-semibold text-foreground sm:text-base">
              {attempt.exam_title}
            </h1>
            <p className="font-numeric text-xs text-muted-foreground">
              Question {currentIdx + 1} of {questions.length}
            </p>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {/* Save indicator */}
            <span className="text-xs font-medium text-muted-foreground">
              {!isOnline || pendingQueueCount > 0 ? (
                <span className="inline-flex items-center gap-1 text-warning">
                  <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
                  Queued ({pendingQueueCount})
                </span>
              ) : upsertMutation.isPending ? (
                "Saving…"
              ) : (
                <span className="inline-flex items-center gap-1 text-success">
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  Saved
                </span>
              )}
            </span>

            {/* Countdown timer */}
            {remainingSeconds !== null ? (
              <Badge
                variant={timerTone}
                className="px-3 py-1 font-numeric text-sm font-semibold"
              >
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{formatDurationSeconds(remainingSeconds)}</span>
              </Badge>
            ) : (
              <Badge variant="neutral">Untimed</Badge>
            )}

            {/* Mobile palette trigger */}
            <Sheet open={paletteOpen} onOpenChange={setPaletteOpen}>
              <SheetTrigger asChild>
                <Button variant="outline" size="sm" className="lg:hidden">
                  <LayoutGrid className="h-4 w-4" />
                  <span className="font-numeric">
                    {answeredCount}/{questions.length}
                  </span>
                </Button>
              </SheetTrigger>
              <SheetContent side="right">
                <SheetHeader>
                  <SheetTitle>Question Palette</SheetTitle>
                  <SheetDescription>Jump to any question or review flagged items.</SheetDescription>
                </SheetHeader>
                <div className="p-5">{renderPaletteGrid(() => setPaletteOpen(false))}</div>
              </SheetContent>
            </Sheet>

            <Button size="sm" onClick={() => setConfirmOpen(true)}>
              <Send className="h-4 w-4" />
              Submit
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-content space-y-4 px-4 py-6 sm:px-6 lg:py-8">
        {!isOnline || pendingQueueCount > 0 ? (
          <Alert variant="warning" role="status">
            <WifiOff className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {!isOnline
                ? "You appear to be offline. Your selections are queued locally and will sync automatically when reconnected."
                : `${pendingQueueCount} answer update(s) queued for retry.`}
            </span>
          </Alert>
        ) : null}

        <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
          {/* Active Question Card */}
          <Card>
            <CardHeader className="pb-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="neutral" className="font-numeric">
                    Q{currentIdx + 1}
                  </Badge>
                  <Badge variant="default" className="capitalize">
                    {currentQuestion.difficulty}
                  </Badge>
                  {currentQuestion.topic_name ? (
                    <Badge variant="neutral">{currentQuestion.topic_name}</Badge>
                  ) : null}
                  <span className="font-numeric text-xs text-muted-foreground">
                    {currentQuestion.marks} mark{currentQuestion.marks === 1 ? "" : "s"}
                  </span>
                </div>

                <Button
                  type="button"
                  size="sm"
                  variant={currentAnswer?.flagged ? "evidence" : "outline"}
                  onClick={handleToggleFlag}
                >
                  <Flag className="h-3.5 w-3.5" />
                  {currentAnswer?.flagged ? "Flagged" : "Flag for review"}
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-6">
              <p className="text-base font-medium leading-relaxed text-foreground sm:text-lg">
                {currentQuestion.prompt}
              </p>

              <div
                role="radiogroup"
                aria-label={`Answer choices for question ${currentIdx + 1}`}
                className="space-y-3"
              >
                {currentQuestion.options.map((opt, optIndex) => {
                  const selected = currentAnswer?.selected_key === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      onClick={() => handleSelectOption(opt.key)}
                      className={cn(
                        "flex min-h-[56px] w-full items-start gap-3.5 rounded-card border p-4 text-left transition-colors duration-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        selected
                          ? "border-primary bg-primary-soft/70 text-foreground"
                          : "border-border bg-surface hover:border-primary/60 hover:bg-surface-muted/40"
                      )}
                    >
                      <span
                        className={cn(
                          "mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border font-numeric text-sm font-semibold",
                          selected
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-border-strong bg-surface text-muted-foreground"
                        )}
                      >
                        {opt.key}
                      </span>
                      <span className="flex-1 text-sm leading-relaxed sm:text-base">
                        {opt.text}
                      </span>
                      <span className="hidden font-numeric text-xs text-muted-foreground sm:inline">
                        [{optIndex + 1}]
                      </span>
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-border pt-4">
                <Button
                  type="button"
                  variant="outline"
                  disabled={currentIdx === 0}
                  onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </Button>

                {currentIdx < questions.length - 1 ? (
                  <Button
                    type="button"
                    onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                  >
                    Next
                    <ChevronRight className="h-4 w-4" />
                  </Button>
                ) : (
                  <Button type="button" onClick={() => setConfirmOpen(true)}>
                    Review & Submit
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Desktop Question Palette */}
          <aside aria-label="Question palette" className="hidden lg:block">
            <Card className="sticky top-24">
              <CardHeader className="pb-3">
                <h2 className="text-sm font-semibold text-foreground">Question Palette</h2>
              </CardHeader>
              <CardContent>{renderPaletteGrid()}</CardContent>
            </Card>
          </aside>
        </div>
      </main>

      {/* Submit Confirmation Modal */}
      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Submit exam?</DialogTitle>
            <DialogDescription>
              Once submitted, your answers are locked and scored automatically against the verified
              answer key.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-2 rounded-control border border-border bg-surface-muted/50 p-4 text-sm">
            <div className="flex justify-between">
              <span>Answered</span>
              <span className="font-numeric font-semibold text-success">
                {answeredCount} / {questions.length}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Unanswered</span>
              <span className="font-numeric font-semibold text-warning">{unansweredCount}</span>
            </div>
            <div className="flex justify-between">
              <span>Flagged for review</span>
              <span className="font-numeric font-semibold text-foreground">{flaggedCount}</span>
            </div>
          </div>

          {unansweredCount > 0 ? (
            <Alert variant="warning" role="status">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                You still have {unansweredCount} unanswered question
                {unansweredCount === 1 ? "" : "s"} (scored 0 marks).
              </span>
            </Alert>
          ) : null}

          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmOpen(false)}>
              Keep reviewing
            </Button>
            <Button
              disabled={submitMutation.isPending}
              onClick={() => {
                void flushQueue().finally(() => {
                  submitMutation.mutate(undefined, {
                    onSuccess: () => {
                      setConfirmOpen(false);
                      navigate(`/attempts/${attempt.id}/result`, { replace: true });
                    },
                  });
                });
              }}
            >
              {submitMutation.isPending ? "Submitting..." : "Confirm & Submit"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default AttemptPage;
