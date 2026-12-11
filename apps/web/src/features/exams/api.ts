import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { toast } from "sonner";

import { api, ApiError } from "@/lib/api-client";
import type {
  DifficultyMix,
  ExamDetailResponse,
  ExamListResponse,
  ExamResponse,
  ExamStatusResponse,
} from "@/lib/api-types";

export const examKeys = {
  all: ["exams"] as const,
  list: () => [...examKeys.all, "list"] as const,
  detail: (examId: string) => [...examKeys.all, "detail", examId] as const,
  status: (examId: string) => [...examKeys.all, "status", examId] as const,
};

export interface CreateExamPayload {
  title?: string;
  document_ids: string[];
  topic_ids: string[];
  question_count: number;
  difficulty_mix: DifficultyMix;
  duration_minutes: number | null;
  marks_per_question: number;
  negative_marking: boolean;
  mode: "standard" | "practice";
}

export function useExamsInfiniteQuery(limit = 20) {
  return useInfiniteQuery<ExamListResponse, ApiError>({
    queryKey: examKeys.list(),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => (lastPage.has_more ? lastPage.next_cursor : undefined),
    queryFn: ({ pageParam }) => {
      const search = new URLSearchParams({ limit: String(limit) });
      if (typeof pageParam === "string" && pageParam) {
        search.set("cursor", pageParam);
      }
      return api.get<ExamListResponse>(`/api/v1/exams?${search.toString()}`);
    },
    refetchInterval: (query) => {
      const items = query.state.data?.pages.flatMap((p) => p.items) ?? [];
      return items.some((exam) => exam.status === "generating") ? 2500 : false;
    },
  });
}

export function useExamDetailQuery(examId: string | undefined) {
  return useQuery<ExamDetailResponse, ApiError>({
    queryKey: examKeys.detail(examId ?? ""),
    queryFn: () => api.get<ExamDetailResponse>(`/api/v1/exams/${examId}`),
    enabled: Boolean(examId),
    refetchInterval: (query) => {
      return query.state.data?.status === "generating" ? 2000 : false;
    },
  });
}

export function useExamStatusPolling(exam: ExamDetailResponse | undefined) {
  const queryClient = useQueryClient();
  const prevStatus = useRef<string | undefined>(exam?.status);
  const pollCount = useRef(0);

  const isGenerating = exam?.status === "generating";
  const statusQuery = useQuery<ExamStatusResponse, ApiError>({
    queryKey: examKeys.status(exam?.id ?? ""),
    queryFn: () => api.get<ExamStatusResponse>(`/api/v1/exams/${exam?.id}/status`),
    enabled: Boolean(exam?.id && isGenerating),
    refetchInterval: () => {
      pollCount.current += 1;
      return pollCount.current <= 8 ? 1500 : 3000;
    },
  });

  useEffect(() => {
    const nextStatus = statusQuery.data?.status ?? exam?.status;
    if (exam && prevStatus.current === "generating" && nextStatus === "draft") {
      toast.success(`${exam.title} is ready to preview`);
      void queryClient.invalidateQueries({ queryKey: examKeys.detail(exam.id) });
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    } else if (exam && prevStatus.current === "generating" && nextStatus === "failed") {
      toast.error(`${exam.title} generation failed`);
      void queryClient.invalidateQueries({ queryKey: examKeys.detail(exam.id) });
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    }
    prevStatus.current = nextStatus;
  }, [exam, queryClient, statusQuery.data?.status]);

  return statusQuery;
}

export function useCreateExamMutation() {
  const queryClient = useQueryClient();
  return useMutation<ExamResponse, ApiError, CreateExamPayload>({
    mutationFn: (payload) => api.post<ExamResponse>("/api/v1/exams", payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    },
  });
}

export function useRemoveExamQuestionMutation(examId: string) {
  const queryClient = useQueryClient();
  return useMutation<ExamDetailResponse, ApiError, string>({
    mutationFn: (questionId) =>
      api.delete<ExamDetailResponse>(`/api/v1/exams/${examId}/questions/${questionId}`),
    onSuccess: (updated) => {
      toast.success("Question removed from draft");
      queryClient.setQueryData(examKeys.detail(examId), updated);
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    },
  });
}

export function useRegenerateExamQuestionMutation(examId: string) {
  const queryClient = useQueryClient();
  return useMutation<ExamDetailResponse, ApiError, string>({
    mutationFn: (questionId) =>
      api.post<ExamDetailResponse>(
        `/api/v1/exams/${examId}/questions/${questionId}/regenerate`
      ),
    onSuccess: (updated) => {
      toast.success("Replacement question verified");
      queryClient.setQueryData(examKeys.detail(examId), updated);
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    },
  });
}

export function usePublishExamMutation(examId: string) {
  const queryClient = useQueryClient();
  return useMutation<ExamDetailResponse, ApiError, void>({
    mutationFn: () => api.post<ExamDetailResponse>(`/api/v1/exams/${examId}/publish`),
    onSuccess: (updated) => {
      toast.success("Exam published and locked");
      queryClient.setQueryData(examKeys.detail(examId), updated);
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
    },
  });
}

export function useDeleteExamMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (examId) => api.delete<void>(`/api/v1/exams/${examId}`),
    onSuccess: () => {
      toast.success("Exam deleted");
      void queryClient.invalidateQueries({ queryKey: examKeys.all });
    },
  });
}
