import { AlertTriangle, FileText, Pencil, ScanText, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/common/StatusBadge";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  useDeleteDocumentMutation,
  useDocumentStatusPolling,
  useRenameDocumentMutation,
  useRetryDocumentMutation,
} from "@/features/documents/api";
import { ProcessingStepper } from "@/features/documents/components/ProcessingStepper";
import type { DocumentResponse } from "@/lib/api-types";
import { formatBytes, formatRelativeDate } from "@/lib/formatters";

export function DocumentCard({ document }: { document: DocumentResponse }) {
  const statusQuery = useDocumentStatusPolling(document);
  const retryMutation = useRetryDocumentMutation();
  const renameMutation = useRenameDocumentMutation();
  const deleteMutation = useDeleteDocumentMutation();

  const [renameOpen, setRenameOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [nextTitle, setNextTitle] = useState(document.title);

  const liveStatus = statusQuery.data?.status ?? document.status;
  const liveJob = statusQuery.data?.latest_job ?? document.latest_job;
  const liveError = statusQuery.data?.error_message ?? document.error_message;
  const liveWarning = statusQuery.data?.ocr_warning ?? document.ocr_warning;

  const handleRenameSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!nextTitle.trim()) return;
    renameMutation.mutate(
      { documentId: document.id, title: nextTitle.trim() },
      { onSuccess: () => setRenameOpen(false) }
    );
  };

  return (
    <>
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/documents/${document.id}`}
                  className="inline-flex items-center gap-2 text-base font-semibold text-foreground hover:text-primary hover:underline"
                >
                  <FileText className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                  <span className="truncate">{document.title}</span>
                </Link>
                <StatusBadge status={liveStatus} />
                {document.ocr_page_count > 0 ? (
                  <Badge variant="evidence">
                    <ScanText className="h-3 w-3" aria-hidden="true" />
                    <span>{document.ocr_page_count} OCR</span>
                  </Badge>
                ) : null}
                {liveWarning ? (
                  <Badge variant="warning">
                    <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    <span>OCR warning</span>
                  </Badge>
                ) : null}
              </div>
              <p className="truncate text-xs text-muted-foreground">
                {document.original_filename} ·{" "}
                <span className="font-numeric">{document.page_count}</span> pages ·{" "}
                <span className="font-numeric">{formatBytes(document.size_bytes)}</span> · Added{" "}
                {formatRelativeDate(document.created_at)}
              </p>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-1.5">
              <Button asChild size="sm" variant="outline">
                <Link to={`/documents/${document.id}`}>Details</Link>
              </Button>
              <Button
                size="icon"
                variant="ghost"
                aria-label={`Rename ${document.title}`}
                onClick={() => {
                  setNextTitle(document.title);
                  setRenameOpen(true);
                }}
              >
                <Pencil className="h-4 w-4" />
              </Button>
              <Button
                size="icon"
                variant="ghost"
                aria-label={`Delete ${document.title}`}
                onClick={() => setDeleteOpen(true)}
                className="text-destructive hover:bg-destructive-bg"
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardHeader>

        {liveStatus !== "ready" ? (
          <CardContent>
            <ProcessingStepper
              status={liveStatus}
              job={liveJob}
              errorMessage={liveError}
              retrying={retryMutation.isPending}
              onRetry={() => retryMutation.mutate(document.id)}
            />
          </CardContent>
        ) : null}
      </Card>

      <Dialog open={renameOpen} onOpenChange={setRenameOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rename document</DialogTitle>
            <DialogDescription>Update how this study document appears across Groundwork.</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRenameSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor={`rename-${document.id}`}>Title</Label>
              <Input
                id={`rename-${document.id}`}
                value={nextTitle}
                onChange={(e) => setNextTitle(e.target.value)}
                maxLength={255}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setRenameOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={renameMutation.isPending || !nextTitle.trim()}>
                {renameMutation.isPending ? "Saving..." : "Save title"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete document?</DialogTitle>
            <DialogDescription>
              This removes the PDF file, extracted pages, embeddings, and topics for &ldquo;
              {document.title}&rdquo;. Published exams and past attempt history stay intact with saved
              source quote snapshots.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setDeleteOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={deleteMutation.isPending}
              onClick={() =>
                deleteMutation.mutate(document.id, {
                  onSuccess: () => setDeleteOpen(false),
                })
              }
            >
              {deleteMutation.isPending ? "Deleting..." : "Delete document"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
