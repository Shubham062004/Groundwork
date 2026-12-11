import { Fragment, type ReactNode } from "react";

import type { ChatCitation } from "@/lib/api-types";
import type { StreamSourcePreview } from "@/features/chat/api";

interface MarkdownAnswerProps {
  content: string;
  citations: ChatCitation[];
  sourcePreviews?: StreamSourcePreview[];
  streaming?: boolean;
  onSelectCitation: (citation: ChatCitation) => void;
}

const TOKEN_RE = /(\[S\d+\]|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;

function formatChipLabel(citation: ChatCitation): string {
  const shortTitle =
    citation.document_title.length > 22
      ? `${citation.document_title.slice(0, 20).trimEnd()}…`
      : citation.document_title;
  const pageText =
    citation.page_start === citation.page_end
      ? `p.${citation.page_start}`
      : `pp.${citation.page_start}-${citation.page_end}`;
  return `${shortTitle} · ${pageText}`;
}

export function MarkdownAnswer({
  content,
  citations,
  sourcePreviews = [],
  streaming = false,
  onSelectCitation,
}: MarkdownAnswerProps) {
  const byLabel = new Map<string, ChatCitation>();
  for (const c of citations) {
    byLabel.set(c.source_label, c);
  }
  const previewByLabel = new Map<string, StreamSourcePreview>();
  for (const p of sourcePreviews) {
    previewByLabel.set(p.source_label, p);
  }

  const renderInline = (text: string, keyPrefix: string): ReactNode[] => {
    const parts = text.split(TOKEN_RE);
    return parts.map((part, idx) => {
      const key = `${keyPrefix}-${idx}`;
      if (/^\[S\d+\]$/.test(part)) {
        const label = part.slice(1, -1);
        const resolved = byLabel.get(label);
        if (resolved) {
          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelectCitation(resolved)}
              className="mx-0.5 inline-flex items-center gap-1 rounded-full border border-evidence-border bg-evidence-bg px-2 py-0.5 align-baseline text-xs font-medium text-evidence transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span>{formatChipLabel(resolved)}</span>
            </button>
          );
        }
        const preview = previewByLabel.get(label);
        if (preview) {
          return (
            <span
              key={key}
              className="mx-0.5 inline-flex items-center rounded-full border border-evidence-border bg-evidence-bg px-2 py-0.5 text-xs font-medium text-evidence"
            >
              {preview.document_title} · p.{preview.page_start}
            </span>
          );
        }
        return (
          <span
            key={key}
            className="mx-0.5 inline-flex items-center rounded-full border border-border bg-surface-muted px-1.5 py-0.5 font-numeric text-xs text-muted-foreground"
          >
            {part}
          </span>
        );
      }
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={key}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
        return <em key={key}>{part.slice(1, -1)}</em>;
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return (
          <code
            key={key}
            className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-[0.85em] text-foreground"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <Fragment key={key}>{part}</Fragment>;
    });
  };

  // Split fenced code blocks first so internal lines are rendered verbatim.
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-3 text-sm leading-relaxed text-foreground">
      {segments.map((segment, segIdx) => {
        if (segment.startsWith("```") && segment.endsWith("```")) {
          const inner = segment.replace(/^```[^\n]*\n?/, "").replace(/```$/, "");
          return (
            <pre
              key={`code-${segIdx}`}
              className="overflow-x-auto rounded-control border border-border bg-surface-muted p-3 font-mono text-xs"
            >
              <code>{inner}</code>
            </pre>
          );
        }

        const blocks = segment
          .split(/\n{2,}/)
          .map((b) => b.trim())
          .filter(Boolean);

        return blocks.map((block, bIdx) => {
          const blockKey = `${segIdx}-${bIdx}`;
          const lines = block.split("\n");

          if (lines.every((ln) => /^[-*]\s+/.test(ln.trim()))) {
            return (
              <ul key={blockKey} className="list-disc space-y-1.5 pl-5">
                {lines.map((ln, li) => (
                  <li key={`${blockKey}-li-${li}`}>
                    {renderInline(ln.trim().replace(/^[-*]\s+/, ""), `${blockKey}-${li}`)}
                  </li>
                ))}
              </ul>
            );
          }

          if (lines.every((ln) => /^\d+[.)]\s+/.test(ln.trim()))) {
            return (
              <ol key={blockKey} className="list-decimal space-y-1.5 pl-5">
                {lines.map((ln, li) => (
                  <li key={`${blockKey}-ol-${li}`}>
                    {renderInline(ln.trim().replace(/^\d+[.)]\s+/, ""), `${blockKey}-${li}`)}
                  </li>
                ))}
              </ol>
            );
          }

          if (lines.length === 1 && /^#{1,3}\s+/.test(lines[0])) {
            const headingText = lines[0].replace(/^#{1,3}\s+/, "");
            return (
              <h4 key={blockKey} className="text-base font-semibold text-foreground">
                {renderInline(headingText, blockKey)}
              </h4>
            );
          }

          return (
            <p key={blockKey} className="whitespace-pre-wrap">
              {renderInline(block, blockKey)}
            </p>
          );
        });
      })}

      {streaming ? (
        <span
          aria-hidden="true"
          className="inline-block h-4 w-2 animate-pulse rounded-sm bg-primary align-middle"
        />
      ) : null}
    </div>
  );
}
