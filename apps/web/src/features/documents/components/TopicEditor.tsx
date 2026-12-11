import { Check, GitMerge, Pencil, Tags, Trash2, X } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useDeleteTopicMutation,
  useDocumentTopicsQuery,
  useMergeTopicsMutation,
  useRenameTopicMutation,
} from "@/features/documents/api";
import type { TopicResponse } from "@/lib/api-types";

export function TopicEditor({
  documentId,
  documentReady,
}: {
  documentId: string;
  documentReady: boolean;
}) {
  const topicsQuery = useDocumentTopicsQuery(documentId, documentReady);
  const renameMutation = useRenameTopicMutation(documentId);
  const mergeMutation = useMergeTopicsMutation(documentId);
  const deleteMutation = useDeleteTopicMutation(documentId);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [mergeTargetId, setMergeTargetId] = useState<string>("");
  const [mergeDialogOpen, setMergeDialogOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<TopicResponse | null>(null);

  const topics = topicsQuery.data ?? [];

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      const next = prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id];
      if (next.length > 0 && !next.includes(mergeTargetId)) {
        setMergeTargetId(next[0]);
      }
      return next;
    });
  };

  const startEditing = (topic: TopicResponse) => {
    setEditingId(topic.id);
    setEditingName(topic.name);
  };

  const commitRename = (topicId: string) => {
    const trimmed = editingName.trim();
    if (!trimmed) return;
    renameMutation.mutate(
      { topicId, name: trimmed },
      {
        onSuccess: () => setEditingId(null),
      }
    );
  };

  const handleConfirmMerge = () => {
    if (!mergeTargetId || selectedIds.length < 2) return;
    const sources = selectedIds.filter((id) => id !== mergeTargetId);
    mergeMutation.mutate(
      { target_topic_id: mergeTargetId, source_topic_ids: sources },
      {
        onSuccess: () => {
          setMergeDialogOpen(false);
          setSelectedIds([]);
          setMergeTargetId("");
        },
      }
    );
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle>Topic Outline</CardTitle>
            <CardDescription>
              Auto-extracted topics mapped to document chunks. Rename, merge, or remove topics to
              refine exam coverage.
            </CardDescription>
          </div>
          {selectedIds.length >= 2 ? (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                if (!selectedIds.includes(mergeTargetId)) {
                  setMergeTargetId(selectedIds[0]);
                }
                setMergeDialogOpen(true);
              }}
            >
              <GitMerge className="h-4 w-4" />
              Merge {selectedIds.length} topics
            </Button>
          ) : null}
        </div>
      </CardHeader>
      <CardContent>
        {!documentReady ? (
          <p className="text-sm text-muted-foreground">
            Topics will appear automatically once indexing finishes.
          </p>
        ) : topicsQuery.isPending ? (
          <div className="space-y-2">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : topicsQuery.isError ? (
          <ErrorState
            title="Could not load topics"
            message={topicsQuery.error.message}
            onRetry={() => void topicsQuery.refetch()}
          />
        ) : topics.length === 0 ? (
          <EmptyState
            icon={Tags}
            title="No topics available"
            description="No topics remain for this document."
          />
        ) : (
          <ul className="divide-y divide-border rounded-control border border-border">
            {topics.map((topic) => {
              const isEditing = editingId === topic.id;
              const isSelected = selectedIds.includes(topic.id);
              return (
                <li
                  key={topic.id}
                  className="flex flex-col gap-3 p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => toggleSelect(topic.id)}
                      aria-label={`Select topic ${topic.name} for merge`}
                      className="h-4 w-4 rounded border-input text-primary focus:ring-ring"
                    />
                    {isEditing ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          commitRename(topic.id);
                        }}
                        className="flex min-w-0 flex-1 items-center gap-2"
                      >
                        <Input
                          value={editingName}
                          onChange={(e) => setEditingName(e.target.value)}
                          aria-label="Edit topic name"
                          maxLength={160}
                          autoFocus
                          className="min-h-[38px]"
                        />
                        <Button
                          type="submit"
                          size="icon"
                          variant="secondary"
                          disabled={renameMutation.isPending}
                          aria-label="Save topic name"
                        >
                          <Check className="h-4 w-4" />
                        </Button>
                        <Button
                          type="button"
                          size="icon"
                          variant="ghost"
                          onClick={() => setEditingId(null)}
                          aria-label="Cancel rename"
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </form>
                    ) : (
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground">
                            {topic.name}
                          </span>
                          <Badge variant={topic.source === "user" ? "default" : "neutral"}>
                            {topic.source === "user" ? "Edited" : "Auto"}
                          </Badge>
                        </div>
                        <p className="mt-0.5 font-numeric text-xs text-muted-foreground">
                          {topic.chunk_count} passage{topic.chunk_count === 1 ? "" : "s"}
                        </p>
                      </div>
                    )}
                  </div>

                  {!isEditing ? (
                    <div className="flex shrink-0 items-center gap-1">
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Rename topic ${topic.name}`}
                        onClick={() => startEditing(topic)}
                      >
                        <Pencil className="h-4 w-4" />
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete topic ${topic.name}`}
                        onClick={() => setDeleteTarget(topic)}
                        className="text-destructive hover:bg-destructive-bg"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>

      <Dialog open={mergeDialogOpen} onOpenChange={setMergeDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Merge selected topics</DialogTitle>
            <DialogDescription>
              Choose the surviving topic name. All chunks from the other selected topics will be
              reassigned to it.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            {topics
              .filter((t) => selectedIds.includes(t.id))
              .map((topic) => (
                <label
                  key={topic.id}
                  className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-control border border-border px-3 py-2 text-sm hover:bg-surface-muted"
                >
                  <input
                    type="radio"
                    name="merge-target"
                    checked={mergeTargetId === topic.id}
                    onChange={() => setMergeTargetId(topic.id)}
                  />
                  <span className="font-medium text-foreground">{topic.name}</span>
                  <span className="ml-auto font-numeric text-xs text-muted-foreground">
                    {topic.chunk_count} passages
                  </span>
                </label>
              ))}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setMergeDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleConfirmMerge} disabled={mergeMutation.isPending}>
              {mergeMutation.isPending ? "Merging..." : "Merge topics"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(deleteTarget)} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete topic?</DialogTitle>
            <DialogDescription>
              Delete &ldquo;{deleteTarget?.name}&rdquo;? Underlying PDF passages stay indexed, but
              they will no longer belong to this topic.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (!deleteTarget) return;
                deleteMutation.mutate(deleteTarget.id, {
                  onSuccess: () => {
                    setSelectedIds((prev) => prev.filter((id) => id !== deleteTarget.id));
                    setDeleteTarget(null);
                  },
                });
              }}
            >
              {deleteMutation.isPending ? "Deleting..." : "Delete topic"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
