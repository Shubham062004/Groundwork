import { useQueries } from "@tanstack/react-query";
import { AlertCircle, ArrowLeft, ArrowRight, Check, FileText, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { documentKeys, useDocumentsQuery } from "@/features/documents/api";
import { useCreateExamMutation } from "@/features/exams/api";
import { api } from "@/lib/api-client";
import type { TopicResponse } from "@/lib/api-types";
import { cn } from "@/lib/utils";

const STEPS = [
  { num: 1, label: "Sources & topics" },
  { num: 2, label: "Format & timing" },
  { num: 3, label: "Review & generate" },
];

export function ExamNewPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const docsQuery = useDocumentsQuery({ status: "ready", limit: 50 });
  const createMutation = useCreateExamMutation();

  const [step, setStep] = useState(1);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(() => {
    const preselected = searchParams.get("doc");
    return preselected ? [preselected] : [];
  });
  const [selectedTopicIds, setSelectedTopicIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [questionCount, setQuestionCount] = useState(10);
  const [easyPct, setEasyPct] = useState(30);
  const [mediumPct, setMediumPct] = useState(50);
  const [timed, setTimed] = useState(true);
  const [durationMinutes, setDurationMinutes] = useState(20);
  const [marksPerQuestion, setMarksPerQuestion] = useState(1);

  const hardPct = Math.max(0, 100 - easyPct - mediumPct);
  const readyDocs = docsQuery.data?.items ?? [];

  useEffect(() => {
    if (selectedDocIds.length === 0 && readyDocs.length === 1) {
      setSelectedDocIds([readyDocs[0].id]);
    }
  }, [readyDocs, selectedDocIds.length]);

  const topicQueries = useQueries({
    queries: selectedDocIds.map((docId) => ({
      queryKey: documentKeys.topics(docId),
      queryFn: () => api.get<TopicResponse[]>(`/api/v1/documents/${docId}/topics`),
      enabled: Boolean(docId),
    })),
  });

  const allTopics = topicQueries.flatMap((q) => q.data ?? []);

  const toggleDoc = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
    setSelectedTopicIds([]);
  };

  const toggleTopic = (topicId: string) => {
    setSelectedTopicIds((prev) =>
      prev.includes(topicId) ? prev.filter((id) => id !== topicId) : [...prev, topicId]
    );
  };

  const handleEasyChange = (value: number) => {
    const clampedEasy = Math.max(0, Math.min(100, value));
    const maxMed = 100 - clampedEasy;
    setEasyPct(clampedEasy);
    if (mediumPct > maxMed) {
      setMediumPct(maxMed);
    }
  };

  const handleMediumChange = (value: number) => {
    const maxMed = 100 - easyPct;
    setMediumPct(Math.max(0, Math.min(maxMed, value)));
  };

  const handleGenerate = () => {
    createMutation.mutate(
      {
        title: title.trim() || undefined,
        document_ids: selectedDocIds,
        topic_ids: selectedTopicIds,
        question_count: questionCount,
        difficulty_mix: { easy: easyPct, medium: mediumPct, hard: hardPct },
        duration_minutes: timed ? durationMinutes : null,
        marks_per_question: marksPerQuestion,
        negative_marking: false,
        mode: "standard",
      },
      {
        onSuccess: (created) => {
          navigate(`/exams/${created.id}`);
        },
      }
    );
  };

  if (docsQuery.isPending) {
    return <RouteLoading />;
  }

  if (docsQuery.isError) {
    return (
      <ErrorState
        title="Could not load study documents"
        message={docsQuery.error.message}
        onRetry={() => void docsQuery.refetch()}
      />
    );
  }

  if (readyDocs.length === 0) {
    return (
      <div className="space-y-6">
        <PageHeader title="Create exam" description="Build a source-verified MCQ assessment." />
        <EmptyState
          icon={FileText}
          title="Upload a PDF first"
          description="You need at least one ready document before generating an exam."
          action={
            <Button asChild>
              <Link to="/documents">Go to Documents</Link>
            </Button>
          }
        />
      </div>
    );
  }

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
        title="Create Exam"
        description="Configure source documents, topics, question count, difficulty mix, and timing."
      />

      {/* Stepper header */}
      <ol className="grid gap-2 sm:grid-cols-3">
        {STEPS.map((item) => {
          const active = step === item.num;
          const completed = step > item.num;
          return (
            <li
              key={item.num}
              className={cn(
                "flex items-center gap-2.5 rounded-control border px-3.5 py-2.5 text-sm font-medium",
                active && "border-primary bg-primary-soft text-primary",
                completed && "border-success-border bg-success-bg text-success",
                !active && !completed && "border-border bg-surface text-muted-foreground"
              )}
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-current font-numeric text-xs">
                {completed ? <Check className="h-3.5 w-3.5" /> : item.num}
              </span>
              <span>{item.label}</span>
            </li>
          );
        })}
      </ol>

      {step === 1 ? (
        <Card>
          <CardHeader>
            <CardTitle>Step 1: Choose sources and topics</CardTitle>
            <CardDescription>
              Questions are distributed proportionally across your selected documents and topics.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-2">
              <Label>Ready documents ({selectedDocIds.length} selected)</Label>
              <div className="grid gap-2 sm:grid-cols-2">
                {readyDocs.map((doc) => {
                  const selected = selectedDocIds.includes(doc.id);
                  return (
                    <button
                      key={doc.id}
                      type="button"
                      onClick={() => toggleDoc(doc.id)}
                      className={cn(
                        "flex min-h-[52px] items-center gap-3 rounded-control border p-3 text-left transition-colors",
                        selected
                          ? "border-primary bg-primary-soft/60 text-foreground"
                          : "border-border bg-surface hover:bg-surface-muted"
                      )}
                    >
                      <span
                        className={cn(
                          "flex h-5 w-5 shrink-0 items-center justify-center rounded border",
                          selected
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-border-strong"
                        )}
                      >
                        {selected ? <Check className="h-3.5 w-3.5" /> : null}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium">{doc.title}</p>
                        <p className="font-numeric text-xs text-muted-foreground">
                          {doc.page_count} pages
                        </p>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {allTopics.length > 0 ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <Label>
                    Filter topics (optional — leave empty to cover all topics equally)
                  </Label>
                  {selectedTopicIds.length > 0 ? (
                    <button
                      type="button"
                      onClick={() => setSelectedTopicIds([])}
                      className="text-xs font-medium text-primary hover:underline"
                    >
                      Clear topic filter
                    </button>
                  ) : null}
                </div>
                <div className="flex flex-wrap gap-2">
                  {allTopics.map((topic) => {
                    const checked = selectedTopicIds.includes(topic.id);
                    return (
                      <button
                        key={topic.id}
                        type="button"
                        onClick={() => toggleTopic(topic.id)}
                        className={cn(
                          "min-h-[38px] rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                          checked
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-border bg-surface-muted text-foreground hover:border-primary"
                        )}
                      >
                        {topic.name} ({topic.chunk_count})
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            <div className="flex justify-end">
              <Button disabled={selectedDocIds.length === 0} onClick={() => setStep(2)}>
                Next: Format
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === 2 ? (
        <Card>
          <CardHeader>
            <CardTitle>Step 2: Exam format & difficulty</CardTitle>
            <CardDescription>
              Choose question count, difficulty distribution, and optional countdown timer.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="space-y-1.5">
              <Label htmlFor="exam-title">Exam title (optional)</Label>
              <Input
                id="exam-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Operating Systems Midterm Practice"
                maxLength={255}
              />
            </div>

            <div className="grid gap-5 sm:grid-cols-2">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="question-count-range">Question count</Label>
                  <span className="font-numeric text-sm font-semibold">{questionCount}</span>
                </div>
                <input
                  id="question-count-range"
                  type="range"
                  min={5}
                  max={50}
                  step={1}
                  value={questionCount}
                  onChange={(e) => setQuestionCount(Number(e.target.value))}
                  className="w-full accent-indigo-600"
                />
                <div className="flex justify-between font-numeric text-xs text-muted-foreground">
                  <span>5</span>
                  <span>25</span>
                  <span>50</span>
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="marks-per-q">Marks per question</Label>
                <Input
                  id="marks-per-q"
                  type="number"
                  min={0.5}
                  max={20}
                  step={0.5}
                  value={marksPerQuestion}
                  onChange={(e) => setMarksPerQuestion(Math.max(0.5, Number(e.target.value) || 1))}
                  className="font-numeric"
                />
              </div>
            </div>

            <div className="space-y-3 rounded-control border border-border bg-surface-muted/40 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label>Difficulty mix</Label>
                <div className="flex gap-2 font-numeric text-xs">
                  <Badge variant="success">Easy {easyPct}%</Badge>
                  <Badge variant="default">Medium {mediumPct}%</Badge>
                  <Badge variant="warning">Hard {hardPct}%</Badge>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="easy-mix" className="text-xs text-muted-foreground">
                    Easy (%)
                  </Label>
                  <input
                    id="easy-mix"
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={easyPct}
                    onChange={(e) => handleEasyChange(Number(e.target.value))}
                    className="w-full accent-indigo-600"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="med-mix" className="text-xs text-muted-foreground">
                    Medium (%)
                  </Label>
                  <input
                    id="med-mix"
                    type="range"
                    min={0}
                    max={100 - easyPct}
                    step={5}
                    value={mediumPct}
                    onChange={(e) => handleMediumChange(Number(e.target.value))}
                    className="w-full accent-indigo-600"
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-4 rounded-control border border-border p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <Switch
                  id="timed-switch"
                  checked={timed}
                  onCheckedChange={setTimed}
                />
                <div>
                  <Label htmlFor="timed-switch">Timed exam</Label>
                  <p className="text-xs text-muted-foreground">
                    Server-enforced countdown timer with automatic submission on expiry.
                  </p>
                </div>
              </div>

              {timed ? (
                <div className="flex items-center gap-2">
                  <Label htmlFor="duration-mins" className="text-xs">
                    Minutes
                  </Label>
                  <Input
                    id="duration-mins"
                    type="number"
                    min={1}
                    max={240}
                    value={durationMinutes}
                    onChange={(e) => setDurationMinutes(Math.max(1, Number(e.target.value) || 10))}
                    className="w-24 font-numeric"
                  />
                </div>
              ) : null}
            </div>

            <div className="flex items-center justify-between gap-2">
              <Button variant="outline" onClick={() => setStep(1)}>
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
              <Button onClick={() => setStep(3)}>
                Next: Review
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {step === 3 ? (
        <Card>
          <CardHeader>
            <CardTitle>Step 3: Review & generate</CardTitle>
            <CardDescription>
              Every generated MCQ undergoes quote verification and blind ambiguity checking before
              entering your draft preview.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {createMutation.isError ? (
              <Alert variant="danger" role="alert">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{createMutation.error.message}</span>
              </Alert>
            ) : null}

            <dl className="grid gap-3 rounded-control border border-border bg-surface-muted/40 p-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-xs text-muted-foreground">Selected documents</dt>
                <dd className="mt-0.5 font-medium">
                  {readyDocs
                    .filter((d) => selectedDocIds.includes(d.id))
                    .map((d) => d.title)
                    .join(", ")}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Topics</dt>
                <dd className="mt-0.5 font-medium">
                  {selectedTopicIds.length > 0
                    ? `${selectedTopicIds.length} selected`
                    : "All document topics"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Questions & marks</dt>
                <dd className="mt-0.5 font-numeric font-medium">
                  {questionCount} MCQs · {marksPerQuestion} mark(s) each
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Difficulty & timer</dt>
                <dd className="mt-0.5 font-numeric font-medium">
                  {easyPct}/{mediumPct}/{hardPct} (E/M/H) ·{" "}
                  {timed ? `${durationMinutes} min` : "Untimed"}
                </dd>
              </div>
            </dl>

            <div className="flex items-center justify-between gap-2">
              <Button variant="outline" onClick={() => setStep(2)}>
                <ArrowLeft className="h-4 w-4" />
                Back
              </Button>
              <Button onClick={handleGenerate} disabled={createMutation.isPending}>
                <Sparkles className="h-4 w-4" />
                {createMutation.isPending ? "Starting generation..." : "Generate exam"}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

export default ExamNewPage;
