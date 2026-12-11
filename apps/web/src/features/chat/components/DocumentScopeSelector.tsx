import { Check, FileText, SlidersHorizontal } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import type { DocumentResponse } from "@/lib/api-types";
import { cn } from "@/lib/utils";

interface DocumentScopeSelectorProps {
  readyDocuments: DocumentResponse[];
  selectedIds: string[];
  onSaveScope: (nextIds: string[]) => void;
  saving?: boolean;
}

export function DocumentScopeSelector({
  readyDocuments,
  selectedIds,
  onSaveScope,
  saving = false,
}: DocumentScopeSelectorProps) {
  const [open, setOpen] = useState(false);
  const [draftIds, setDraftIds] = useState<string[]>(selectedIds);

  const handleOpenChange = (nextOpen: boolean) => {
    if (nextOpen) {
      setDraftIds(selectedIds);
    }
    setOpen(nextOpen);
  };

  const toggle = (id: string) => {
    setDraftIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const activeCount = selectedIds.filter((id) => readyDocuments.some((d) => d.id === id)).length;

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" className="gap-2">
          <SlidersHorizontal className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>
            Searching in:{" "}
            <strong className="font-numeric">
              {activeCount} {activeCount === 1 ? "document" : "documents"}
            </strong>
          </span>
        </Button>
      </DialogTrigger>

      <DialogContent>
        <DialogHeader>
          <DialogTitle>Select study documents</DialogTitle>
          <DialogDescription>
            Groundwork will retrieve answers strictly from the checked ready PDFs.
          </DialogDescription>
        </DialogHeader>

        {readyDocuments.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No ready documents are available yet. Upload and process a PDF first.
          </p>
        ) : (
          <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
            <div className="flex items-center justify-between pb-1 text-xs">
              <button
                type="button"
                className="font-medium text-primary hover:underline"
                onClick={() => setDraftIds(readyDocuments.map((d) => d.id))}
              >
                Select all
              </button>
              <button
                type="button"
                className="text-muted-foreground hover:text-foreground"
                onClick={() => setDraftIds([])}
              >
                Clear all
              </button>
            </div>

            {readyDocuments.map((doc) => {
              const checked = draftIds.includes(doc.id);
              return (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => toggle(doc.id)}
                  className={cn(
                    "flex min-h-[44px] w-full items-center gap-3 rounded-control border px-3 py-2 text-left text-sm transition-colors",
                    checked
                      ? "border-primary bg-primary-soft/60 text-foreground"
                      : "border-border bg-surface hover:bg-surface-muted"
                  )}
                >
                  <span
                    className={cn(
                      "flex h-5 w-5 shrink-0 items-center justify-center rounded border",
                      checked
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border-strong bg-surface"
                    )}
                  >
                    {checked ? <Check className="h-3.5 w-3.5" /> : null}
                  </span>
                  <FileText className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{doc.title}</p>
                    <p className="truncate font-numeric text-xs text-muted-foreground">
                      {doc.page_count} pages
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            disabled={saving}
            onClick={() => {
              onSaveScope(draftIds);
              setOpen(false);
            }}
          >
            {saving ? "Saving..." : "Apply scope"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
