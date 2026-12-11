import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileWarning,
  Quote,
  ScanText,
} from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentPageQuery } from "@/features/documents/api";
import { useMediaQuery } from "@/hooks/useMediaQuery";

const LazyPdfPageCanvas = lazy(() => import("@/components/common/PdfPageCanvas"));

export interface SourceViewerTarget {
  sourceLabel?: string;
  documentId: string | null;
  documentTitle: string;
  pageStart: number;
  pageEnd?: number;
  excerpt: string;
  extractionMethod?: string;
  documentAvailable?: boolean;
}

interface SourceViewerProps {
  source: SourceViewerTarget | null;
  onClose: () => void;
}

export function SourceViewer({ source, onClose }: SourceViewerProps) {
  const isDesktop = useMediaQuery("(min-width: 768px)");
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number | null>(null);

  useEffect(() => {
    if (source) {
      setCurrentPage(Math.max(1, source.pageStart));
      setTotalPages(null);
    }
  }, [source]);

  const isDocAvailable = Boolean(source?.documentId) && source?.documentAvailable !== false;
  const pageQuery = useDocumentPageQuery(
    isDocAvailable ? (source?.documentId ?? undefined) : undefined,
    isDocAvailable ? currentPage : undefined
  );

  const pageRangeLabel = source
    ? source.pageEnd && source.pageEnd !== source.pageStart
      ? `pp. ${source.pageStart}–${source.pageEnd}`
      : `p. ${source.pageStart}`
    : "";

  const isOcrPage =
    pageQuery.data?.extraction_method === "ocr" || source?.extractionMethod === "ocr";

  return (
    <Sheet open={Boolean(source)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        side={isDesktop ? "right" : "bottom"}
        className={isDesktop ? "sm:w-[40vw] sm:min-w-[400px] sm:max-w-[680px]" : "h-[92vh]"}
      >
        <SheetHeader>
          <div className="flex flex-wrap items-center gap-2">
            {source?.sourceLabel ? (
              <Badge variant="evidence">{source.sourceLabel}</Badge>
            ) : null}
            <Badge variant="evidence">{pageRangeLabel}</Badge>
            {isOcrPage ? (
              <Badge variant="warning">
                <ScanText className="h-3 w-3" aria-hidden="true" />
                <span>OCR text</span>
              </Badge>
            ) : null}
            {source && !isDocAvailable ? (
              <Badge variant="neutral">
                <FileWarning className="h-3 w-3" aria-hidden="true" />
                <span>Source document deleted</span>
              </Badge>
            ) : null}
          </div>
          <SheetTitle className="truncate">{source?.documentTitle ?? "Source evidence"}</SheetTitle>
          <SheetDescription>
            Verify cited evidence directly against the stored source passage and PDF page.
          </SheetDescription>
        </SheetHeader>

        {source ? (
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {/* Excerpt card */}
            <div className="rounded-card border border-evidence-border bg-evidence-bg p-4">
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-evidence">
                <Quote className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Supporting excerpt</span>
              </div>
              <p className="evidence-prose text-sm text-evidence-foreground">{source.excerpt}</p>
            </div>

            {!isDocAvailable ? (
              <Alert variant="warning" role="status">
                <FileWarning className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  The original PDF has been deleted from your library, so the live page render is
                  unavailable. The saved snapshot excerpt above remains preserved for review.
                </span>
              </Alert>
            ) : (
              <>
                {/* Page navigation controls */}
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-border bg-surface px-3 py-2">
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={currentPage <= 1}
                      onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                      aria-label="Previous PDF page"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <span className="px-2 font-numeric text-xs font-medium">
                      Page {currentPage}
                      {totalPages ? ` / ${totalPages}` : ""}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={totalPages !== null && currentPage >= totalPages}
                      onClick={() =>
                        setCurrentPage((p) => (totalPages ? Math.min(totalPages, p + 1) : p + 1))
                      }
                      aria-label="Next PDF page"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div>

                  <Button asChild size="sm" variant="ghost">
                    <a
                      href={`/api/v1/documents/${source.documentId}/file#page=${currentPage}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Open full PDF
                    </a>
                  </Button>
                </div>

                {/* Rendered PDF page */}
                <Suspense fallback={<Skeleton className="h-[460px] w-full rounded-control" />}>
                  <LazyPdfPageCanvas
                    fileUrl={`/api/v1/documents/${source.documentId}/file`}
                    pageNumber={currentPage}
                    excerpt={source.excerpt}
                    onNumPagesLoaded={setTotalPages}
                  />
                </Suspense>

                {/* OCR text panel when page used OCR */}
                {pageQuery.data && pageQuery.data.extraction_method === "ocr" ? (
                  <div className="space-y-2 rounded-card border border-border bg-surface p-4">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="evidence">
                        <ScanText className="h-3 w-3" aria-hidden="true" />
                        <span>OCR text</span>
                      </Badge>
                      {pageQuery.data.ocr_confidence != null ? (
                        <span className="font-numeric text-xs text-muted-foreground">
                          Confidence {pageQuery.data.ocr_confidence.toFixed(0)}%
                        </span>
                      ) : null}
                    </div>
                    <pre className="evidence-prose max-h-60 overflow-y-auto whitespace-pre-wrap text-xs text-foreground">
                      {pageQuery.data.text}
                    </pre>
                  </div>
                ) : null}
              </>
            )}
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
