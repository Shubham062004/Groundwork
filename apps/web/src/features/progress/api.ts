import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { examKeys } from "@/features/exams/api";
import { api, ApiError } from "@/lib/api-client";
import type {
  ExamResponse,
  ProgressOverviewResponse,
  RecommendationResponse,
  TopicMasteryDetailResponse,
  TopicMasteryItemResponse,
} from "@/lib/api-types";

export const progressKeys = {
  all: ["progress"] as const,
  overview: () => [...progressKeys.all, "overview"] as const,
  topics: () => [...progressKeys.all, "topics"] as const,
  topicDetail: (topicId: string) => [...progressKeys.all, "topic", topicId] as const,
  recommendations: (includeCompleted: boolean) =>
    [...progressKeys.all, "recommendations", includeCompleted] as const,
};

export function useProgressOverviewQuery() {
  return useQuery<ProgressOverviewResponse, ApiError>({
    queryKey: progressKeys.overview(),
    queryFn: () => api.get<ProgressOverviewResponse>("/api/v1/progress/overview"),
  });
}

export function useTopicsProgressQuery() {
  return useQuery<TopicMasteryItemResponse[], ApiError>({
    queryKey: progressKeys.topics(),
    queryFn: () => api.get<TopicMasteryItemResponse[]>("/api/v1/progress/topics"),
  });
}

export function useTopicDetailQuery(topicId: string | undefined) {
  return useQuery<TopicMasteryDetailResponse, ApiError>({
    queryKey: progressKeys.topicDetail(topicId ?? ""),
    queryFn: () => api.get<TopicMasteryDetailResponse>(`/api/v1/progress/topics/${topicId}`),
    enabled: Boolean(topicId),
  });
}

export function useRecommendationsQuery(includeCompleted = true) {
  return useQuery<RecommendationResponse[], ApiError>({
    queryKey: progressKeys.recommendations(includeCompleted),
    queryFn: () =>
      api.get<RecommendationResponse[]>(
        `/api/v1/recommendations?include_completed=${includeCompleted}`
      ),
  });
}

export function useDismissRecommendationMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (recId) => api.post<void>(`/api/v1/recommendations/${recId}/dismiss`),
    onSuccess: () => {
      toast.info("Recommendation dismissed");
      void queryClient.invalidateQueries({ queryKey: progressKeys.all });
    },
  });
}

export function useGeneratePracticeExamMutation() {
  const queryClient = useQueryClient();
  return useMutation<
    ExamResponse,
    ApiError,
    { recommendationId: string; questionCount?: number }
  >({
    mutationFn: ({ recommendationId, questionCount = 8 }) =>
      api.post<ExamResponse>(`/api/v1/recommendations/${recommendationId}/practice`, {
        question_count: questionCount,
        duration_minutes: 15,
      }),
    onSuccess: () => {
      toast.success("Generating targeted practice exam");
      void queryClient.invalidateQueries({ queryKey: examKeys.list() });
      void queryClient.invalidateQueries({ queryKey: progressKeys.all });
    },
  });
}
