import { AlertCircle } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Document as PdfDocument, Page as PdfPage, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url
).toString();

function escapeHtml(raw: string): string {
  return raw
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function buildHighlightTerms(excerpt: string): string[] {
  const tokens = excerpt
    .toLowerCase()
    .replace(/[^\w\s-]/g, " ")
    .split(/\s+/)
    .filter((word) => word.length >= 4);
  return Array.from(new Set(tokens)).slice(0, 12);
}

interface PdfPageCanvasProps {
  fileUrl: string;
  pageNumber: number;
  excerpt: string;
  onNumPagesLoaded?: (totalPages: number) => void;
}

export function PdfPageCanvas({
  fileUrl,
  pageNumber,
  excerpt,
  onNumPagesLoaded,
}: PdfPageCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState<number>(480);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const node = containerRef.current;
    if (!node || typeof ResizeObserver === "undefined") {
      return;
    }
    const updateWidth = () => {
      const next = Math.max(260, Math.floor(node.clientWidth - 16));
      setWidth(next);
    };
    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const fileSource = useMemo(
    () => ({
      url: fileUrl,
      withCredentials: true,
    }),
    [fileUrl]
  );

  const highlightTerms = useMemo(() => buildHighlightTerms(excerpt), [excerpt]);

  const renderHighlightedText = useCallback(
    (textItem: { str: string }) => {
      const safe = escapeHtml(textItem.str);
      if (highlightTerms.length === 0) {
        return safe;
      }
      const lowered = textItem.str.toLowerCase();
      const matched = highlightTerms.some((term) => lowered.includes(term));
      if (!matched) {
        return safe;
      }
      return `<mark class="rounded bg-evidence-bg px-0.5 text-evidence-foreground">${safe}</mark>`;
    },
    [highlightTerms]
  );

  if (loadError) {
    return (
      <Alert variant="danger" role="alert">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{loadError}</span>
      </Alert>
    );
  }

  return (
    <div
      ref={containerRef}
      className="flex w-full justify-center overflow-x-auto rounded-control border border-border bg-surface-muted/40 p-2"
    >
      <PdfDocument
        file={fileSource}
        loading={<Skeleton className="h-[460px] w-full rounded-control" />}
        onLoadSuccess={(doc) => {
          setLoadError(null);
          onNumPagesLoaded?.(doc.numPages);
        }}
        onLoadError={(err) => setLoadError(err.message || "Could not load PDF file")}
      >
        <PdfPage
          pageNumber={pageNumber}
          width={width}
          customTextRenderer={renderHighlightedText}
          loading={<Skeleton className="h-[460px] w-full rounded-control" />}
          renderAnnotationLayer={false}
        />
      </PdfDocument>
    </div>
  );
}

export default PdfPageCanvas;
