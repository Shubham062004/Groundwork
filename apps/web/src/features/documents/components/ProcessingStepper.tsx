import { AlertCircle, CheckCircle2, RotateCcw } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import type { ProcessingJobResponse } from "@/lib/api-types";
import { cn } from "@/lib/utils";

const STAGES: { key: string; label: string; minProgress: number }[] = [
  { key: "validating", label: "Uploading", minProgress: 0 },
  { key: "extracting", label: "Extracting", minProgress: 20 },
  { key: "ocr", label: "OCR", minProgress: 40 },
  { key: "indexing", label: "Indexing", minProgress: 55 },
  { key: "topics", label: "Topics", minProgress: 82 },
  { key: "done", label: "Ready", minProgress: 100 },
];

function resolveActiveIndex(stage: string | undefined, docStatus: string): number {
  if (docStatus === "ready" || stage === "done") return STAGES.length - 1;
  switch (stage) {
    case "validating":
      return 0;
    case "extracting":
      return 1;
    case "ocr":
      return 2;
    case "chunking":
    case "embedding":
    case "indexing":
      return 3;
    case "topics":
      return 4;
    default:
      return 0;
  }
}

interface ProcessingStepperProps {
  status: "uploaded" | "processing" | "ready" | "failed";
  job: ProcessingJobResponse | null;
  errorMessage?: string | null;
  onRetry?: () => void;
  retrying?: boolean;
}

export function ProcessingStepper({
  status,
  job,
  errorMessage,
  onRetry,
  retrying = false,
}: ProcessingStepperProps) {
  const progress = status === "ready" ? 100 : (job?.progress ?? 0);
  const activeIdx = resolveActiveIndex(job?.stage, status);

  if (status === "failed") {
    return (
      <Alert variant="danger" role="alert" className="items-center justify-between gap-3 py-3">
        <div className="flex items-start gap-2.5">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="text-xs">
            <p className="font-semibold">Processing failed</p>
            <p className="mt-0.5 opacity-90">
              {errorMessage || job?.error || "Could not finish processing this PDF."}
            </p>
          </div>
        </div>
        {onRetry ? (
          <Button size="sm" variant="outline" onClick={onRetry} disabled={retrying}>
            <RotateCcw className="h-3.5 w-3.5" />
            {retrying ? "Retrying..." : "Retry"}
          </Button>
        ) : null}
      </Alert>
    );
  }

  return (
    <div className="space-y-2.5" aria-live="polite">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium text-foreground">
          {status === "ready"
            ? "Ready for study & exams"
            : `${STAGES[activeIdx]?.label ?? "Processing"}...`}
        </span>
        <span className="font-numeric font-medium text-muted-foreground">{progress}%</span>
      </div>

      <Progress value={progress} aria-label="Document processing progress" />

      <ol className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
        {STAGES.map((step, index) => {
          const completed = status === "ready" || index < activeIdx;
          const active = status !== "ready" && index === activeIdx;
          return (
            <li
              key={step.key}
              className={cn(
                "flex items-center gap-1 rounded-[6px] px-2 py-1 text-[11px] font-medium",
                completed && "bg-success-bg text-success",
                active && "bg-primary-soft text-primary",
                !completed && !active && "bg-surface-muted text-muted-foreground"
              )}
            >
              {completed ? (
                <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
              ) : (
                <span
                  aria-hidden="true"
                  className={cn(
                    "h-2 w-2 shrink-0 rounded-full",
                    active ? "bg-primary animate-pulse" : "bg-border-strong"
                  )}
                />
              )}
              <span className="truncate">{step.label}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
