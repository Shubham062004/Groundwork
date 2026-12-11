import { AlertCircle, FileUp, Loader2 } from "lucide-react";
import { useRef, useState, type DragEvent, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useUploadDocumentMutation } from "@/features/documents/api";
import { cn } from "@/lib/utils";

const MAX_MB = 50;

export function UploadDropzone({ compact = false }: { compact?: boolean }) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [clientError, setClientError] = useState<string | null>(null);
  const uploadMutation = useUploadDocumentMutation();

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    setClientError(null);
    uploadMutation.reset();

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setClientError("Only PDF files (.pdf) are supported.");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setClientError(`PDF exceeds the ${MAX_MB} MB upload limit.`);
      return;
    }

    uploadMutation.mutate({ file });
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    handleFile(file);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      inputRef.current?.click();
    }
  };

  const duplicateDocId =
    uploadMutation.error?.code === "DUPLICATE_DOCUMENT"
      ? (uploadMutation.error.details.existing_document_id as string | undefined)
      : undefined;

  const displayError = clientError ?? uploadMutation.error?.message ?? null;

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload study PDF. Press Enter or click to choose a file, or drag and drop a PDF here."
        onClick={() => inputRef.current?.click()}
        onKeyDown={handleKeyDown}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed bg-surface text-center transition-colors duration-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          compact ? "px-6 py-7" : "px-6 py-10",
          dragging
            ? "border-primary bg-primary-soft/60"
            : "border-border-strong hover:border-primary hover:bg-surface-muted/40"
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          className="sr-only"
          onChange={(event) => {
            handleFile(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-primary">
          {uploadMutation.isPending ? (
            <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
          ) : (
            <FileUp className="h-6 w-6" aria-hidden="true" />
          )}
        </div>
        <p className="text-base font-semibold text-foreground">
          {uploadMutation.isPending
            ? "Validating and uploading PDF..."
            : "Drop your study PDF here, or browse"}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          PDF up to {MAX_MB} MB and 500 pages. Native text + automatic OCR for scanned pages.
        </p>
        <div className="mt-4">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={uploadMutation.isPending}
            onClick={(e) => {
              e.stopPropagation();
              inputRef.current?.click();
            }}
          >
            Choose PDF file
          </Button>
        </div>
      </div>

      {displayError ? (
        <Alert variant="danger" role="alert" className="items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{displayError}</span>
          </div>
          {duplicateDocId ? (
            <Button asChild size="sm" variant="outline">
              <Link to={`/documents/${duplicateDocId}`}>Open existing</Link>
            </Button>
          ) : null}
        </Alert>
      ) : null}
    </div>
  );
}
