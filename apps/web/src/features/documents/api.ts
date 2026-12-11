import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { api, ApiError } from "@/lib/api-client";
import type {
  DocumentDetailResponse,
  DocumentListResponse,
  DocumentPageResponse,
  DocumentResponse,
  DocumentStatusResponse,
  TopicResponse,
} from "@/lib/api-types";

export const documentKeys = {
  all: ["documents"] as const,
  list: (status?: string, cursor?: string | null) =>
    [...documentKeys.all, "list", status ?? "all", cursor ?? "head"] as const,
  detail: (id: string) => [...documentKeys.all, "detail", id] as const,
  status: (id: string) => [...documentKeys.all, "status", id] as const,
  topics: (id: string) => [...documentKeys.all, "topics", id] as const,
  page: (id: string, pageNumber: number) =>
    [...documentKeys.all, "page", id, pageNumber] as const,
};

export function useDocumentsQuery(params?: { status?: string; limit?: number }) {
  const statusFilter = params?.status;
  const limit = params?.limit ?? 20;

  return useQuery<DocumentListResponse, ApiError>({
    queryKey: documentKeys.list(statusFilter, null),
    queryFn: () => {
      const search = new URLSearchParams();
      search.set("limit", String(limit));
      if (statusFilter && statusFilter !== "all") {
        search.set("status", statusFilter);
      }
      return api.get<DocumentListResponse>(`/api/v1/documents?${search.toString()}`);
    },
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      const hasActive = items.some((d) => d.status === "uploaded" || d.status === "processing");
      return hasActive ? 2500 : false;
    },
  });
}

export function useDocumentsInfiniteQuery(params?: { status?: string; limit?: number }) {
  const statusFilter = params?.status;
  const limit = params?.limit ?? 20;

  return useInfiniteQuery<DocumentListResponse, ApiError>({
    queryKey: [...documentKeys.all, "infinite", statusFilter ?? "all", limit],
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => (lastPage.has_more ? lastPage.next_cursor : undefined),
    queryFn: ({ pageParam }) => {
      const search = new URLSearchParams();
      search.set("limit", String(limit));
      if (statusFilter && statusFilter !== "all") {
        search.set("status", statusFilter);
      }
      if (typeof pageParam === "string" && pageParam) {
        search.set("cursor", pageParam);
      }
      return api.get<DocumentListResponse>(`/api/v1/documents?${search.toString()}`);
    },
    refetchInterval: (query) => {
      const items = query.state.data?.pages.flatMap((p) => p.items) ?? [];
      const hasActive = items.some((d) => d.status === "uploaded" || d.status === "processing");
      return hasActive ? 2500 : false;
    },
  });
}

export function useDocumentDetailQuery(documentId: string | undefined) {
  return useQuery<DocumentDetailResponse, ApiError>({
    queryKey: documentKeys.detail(documentId ?? ""),
    queryFn: () => api.get<DocumentDetailResponse>(`/api/v1/documents/${documentId}`),
    enabled: Boolean(documentId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "uploaded" || status === "processing" ? 2500 : false;
    },
  });
}

export function useDocumentStatusPolling(doc: DocumentResponse | undefined) {
  const queryClient = useQueryClient();
  const prevStatusRef = useRef<string | undefined>(doc?.status);
  const pollCountRef = useRef(0);

  const isPending = doc?.status === "uploaded" || doc?.status === "processing";

  const statusQuery = useQuery<DocumentStatusResponse, ApiError>({
    queryKey: documentKeys.status(doc?.id ?? ""),
    queryFn: () => api.get<DocumentStatusResponse>(`/api/v1/documents/${doc?.id}/status`),
    enabled: Boolean(doc?.id && isPending),
    refetchInterval: () => {
      pollCountRef.current += 1;
      if (pollCountRef.current <= 5) return 1500;
      if (pollCountRef.current <= 15) return 3000;
      return 5000;
    },
  });

  useEffect(() => {
    const nextStatus = statusQuery.data?.status ?? doc?.status;
    if (
      doc &&
      (prevStatusRef.current === "uploaded" || prevStatusRef.current === "processing") &&
      nextStatus === "ready"
    ) {
      toast.success(`${doc.title} is ready`);
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    } else if (
      doc &&
      (prevStatusRef.current === "uploaded" || prevStatusRef.current === "processing") &&
      nextStatus === "failed"
    ) {
      toast.error(`${doc.title} failed to process`);
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    }
    prevStatusRef.current = nextStatus;
  }, [doc, queryClient, statusQuery.data?.status]);

  return statusQuery;
}

export function useDocumentTopicsQuery(documentId: string | undefined, enabled = true) {
  return useQuery<TopicResponse[], ApiError>({
    queryKey: documentKeys.topics(documentId ?? ""),
    queryFn: () => api.get<TopicResponse[]>(`/api/v1/documents/${documentId}/topics`),
    enabled: Boolean(documentId) && enabled,
  });
}

export function useDocumentPageQuery(
  documentId: string | undefined,
  pageNumber: number | undefined
) {
  return useQuery<DocumentPageResponse, ApiError>({
    queryKey: documentKeys.page(documentId ?? "", pageNumber ?? 1),
    queryFn: () =>
      api.get<DocumentPageResponse>(`/api/v1/documents/${documentId}/pages/${pageNumber}`),
    enabled: Boolean(documentId) && Boolean(pageNumber && pageNumber >= 1),
  });
}

export function useUploadDocumentMutation() {
  const queryClient = useQueryClient();
  return useMutation<DocumentResponse, ApiError, { file: File; title?: string }>({
    mutationFn: ({ file, title }) => {
      const formData = new FormData();
      formData.append("file", file);
      if (title && title.trim()) {
        formData.append("title", title.trim());
      }
      return api.upload<DocumentResponse>("/api/v1/documents", formData);
    },
    onSuccess: (created) => {
      toast.success(`Uploaded ${created.original_filename}`);
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    },
  });
}

export function useRetryDocumentMutation() {
  const queryClient = useQueryClient();
  return useMutation<DocumentResponse, ApiError, string>({
    mutationFn: (documentId) => api.post<DocumentResponse>(`/api/v1/documents/${documentId}/retry`),
    onSuccess: () => {
      toast.info("Re-queued document for processing");
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    },
  });
}

export function useRenameDocumentMutation() {
  const queryClient = useQueryClient();
  return useMutation<DocumentResponse, ApiError, { documentId: string; title: string }>({
    mutationFn: ({ documentId, title }) =>
      api.patch<DocumentResponse>(`/api/v1/documents/${documentId}`, { title }),
    onSuccess: () => {
      toast.success("Document title updated");
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    },
  });
}

export function useDeleteDocumentMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (documentId) => api.delete<void>(`/api/v1/documents/${documentId}`),
    onSuccess: () => {
      toast.success("Document deleted");
      void queryClient.invalidateQueries({ queryKey: documentKeys.all });
    },
  });
}

export function useRenameTopicMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation<TopicResponse, ApiError, { topicId: string; name: string }>({
    mutationFn: ({ topicId, name }) =>
      api.patch<TopicResponse>(`/api/v1/topics/${topicId}`, { name }),
    onSuccess: () => {
      toast.success("Topic renamed");
      void queryClient.invalidateQueries({ queryKey: documentKeys.topics(documentId) });
    },
  });
}

export function useMergeTopicsMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation<
    TopicResponse,
    ApiError,
    { target_topic_id: string; source_topic_ids: string[] }
  >({
    mutationFn: (payload) => api.post<TopicResponse>("/api/v1/topics/merge", payload),
    onSuccess: () => {
      toast.success("Topics merged");
      void queryClient.invalidateQueries({ queryKey: documentKeys.topics(documentId) });
      void queryClient.invalidateQueries({ queryKey: documentKeys.detail(documentId) });
    },
  });
}

export function useDeleteTopicMutation(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (topicId) => api.delete<void>(`/api/v1/topics/${topicId}`),
    onSuccess: () => {
      toast.success("Topic deleted");
      void queryClient.invalidateQueries({ queryKey: documentKeys.topics(documentId) });
      void queryClient.invalidateQueries({ queryKey: documentKeys.detail(documentId) });
    },
  });
}
