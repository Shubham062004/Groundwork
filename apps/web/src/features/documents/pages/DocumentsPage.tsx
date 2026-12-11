import { FileText } from "lucide-react";
import { useState } from "react";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDocumentsInfiniteQuery } from "@/features/documents/api";
import { DocumentCard } from "@/features/documents/components/DocumentCard";
import { UploadDropzone } from "@/features/documents/components/UploadDropzone";

export function DocumentsPage() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const docsQuery = useDocumentsInfiniteQuery({ status: statusFilter });

  const docs = docsQuery.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        description="Upload study PDFs, monitor extraction and indexing stages, and manage your topic outlines."
      />

      <UploadDropzone />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs value={statusFilter} onValueChange={setStatusFilter}>
          <TabsList aria-label="Filter documents by status">
            <TabsTrigger value="all">All</TabsTrigger>
            <TabsTrigger value="ready">Ready</TabsTrigger>
            <TabsTrigger value="processing">Processing</TabsTrigger>
            <TabsTrigger value="failed">Failed</TabsTrigger>
          </TabsList>
        </Tabs>
        {docsQuery.data ? (
          <p className="text-xs text-muted-foreground">
            Showing <span className="font-numeric font-medium">{docs.length}</span> document(s)
          </p>
        ) : null}
      </div>

      {docsQuery.isPending ? (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-28 w-full rounded-card" />
          <Skeleton className="h-28 w-full rounded-card" />
        </div>
      ) : docsQuery.isError ? (
        <ErrorState
          title="Could not load documents"
          message={docsQuery.error.message}
          onRetry={() => void docsQuery.refetch()}
        />
      ) : docs.length === 0 ? (
        <EmptyState
          icon={FileText}
          title={
            statusFilter === "all" ? "No documents uploaded yet" : `No ${statusFilter} documents`
          }
          description={
            statusFilter === "all"
              ? "Drop a lecture handout, textbook chapter, or notes PDF above to get started."
              : "Switch tabs or upload a new PDF above."
          }
        />
      ) : (
        <div className="space-y-3">
          {docs.map((doc) => (
            <DocumentCard key={doc.id} document={doc} />
          ))}

          {docsQuery.hasNextPage ? (
            <div className="flex justify-center pt-2">
              <Button
                variant="outline"
                onClick={() => void docsQuery.fetchNextPage()}
                disabled={docsQuery.isFetchingNextPage}
              >
                {docsQuery.isFetchingNextPage ? "Loading..." : "Load more documents"}
              </Button>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}

export default DocumentsPage;
