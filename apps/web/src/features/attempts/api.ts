import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, ApiError } from "@/lib/api-client";
import type {
  AttemptAnswerStateResponse,
  AttemptDetailResponse,
  AttemptResultResponse,
  AttemptSummaryResponse,
} from "@/lib/api-types";

export const attemptKeys = {
  all: ["attempts"] as const,
  forExam: (examId: string) => [...attemptKeys.all, "exam", examId] as const,
  detail: (attemptId: string) => [...attemptKeys.all, "detail", attemptId] as const,
  result: (attemptId: string) => [...attemptKeys.all, "result", attemptId] as const,
};

export function useExamAttemptsQuery(examId: string | undefined, enabled = true) {
  return useQuery<AttemptSummaryResponse[], ApiError>({
    queryKey: attemptKeys.forExam(examId ?? ""),
    queryFn: () => api.get<AttemptSummaryResponse[]>(`/api/v1/exams/${examId}/attempts`),
    enabled: Boolean(examId) && enabled,
  });
}

export function useStartAttemptMutation() {
  const queryClient = useQueryClient();
  return useMutation<AttemptDetailResponse, ApiError, string>({
    mutationFn: (examId) =>
      api.post<AttemptDetailResponse>(`/api/v1/exams/${examId}/attempts`),
    onSuccess: (attempt) => {
      queryClient.setQueryData(attemptKeys.detail(attempt.id), attempt);
      void queryClient.invalidateQueries({ queryKey: attemptKeys.forExam(attempt.exam_id) });
    },
  });
}

export function useAttemptDetailQuery(attemptId: string | undefined) {
  return useQuery<AttemptDetailResponse, ApiError>({
    queryKey: attemptKeys.detail(attemptId ?? ""),
    queryFn: () => api.get<AttemptDetailResponse>(`/api/v1/attempts/${attemptId}`),
    enabled: Boolean(attemptId),
  });
}

export interface SaveAnswerPayload {
  questionId: string;
  selected_key: string | null;
  flagged: boolean;
  time_spent_ms: number;
}

export function useUpsertAnswerMutation(attemptId: string) {
  const queryClient = useQueryClient();
  return useMutation<AttemptAnswerStateResponse, ApiError, SaveAnswerPayload>({
    mutationFn: ({ questionId, ...body }) =>
      api.put<AttemptAnswerStateResponse>(
        `/api/v1/attempts/${attemptId}/answers/${questionId}`,
        body
      ),
    onMutate: async (variables) => {
      await queryClient.cancelQueries({ queryKey: attemptKeys.detail(attemptId) });
      const prev = queryClient.getQueryData<AttemptDetailResponse>(attemptKeys.detail(attemptId));
      if (prev) {
        const existingIdx = prev.answers.findIndex((a) => a.question_id === variables.questionId);
        const optimistic: AttemptAnswerStateResponse = {
          question_id: variables.questionId,
          selected_key: variables.selected_key,
          flagged: variables.flagged,
          time_spent_ms: variables.time_spent_ms,
          answered_at: variables.selected_key ? new Date().toISOString() : null,
        };
        const nextAnswers =
          existingIdx >= 0
            ? prev.answers.map((item, idx) => (idx === existingIdx ? optimistic : item))
            : [...prev.answers, optimistic];
        queryClient.setQueryData<AttemptDetailResponse>(attemptKeys.detail(attemptId), {
          ...prev,
          answers: nextAnswers,
        });
      }
      return { prev };
    },
    onSuccess: (saved) => {
      queryClient.setQueryData<AttemptDetailResponse>(attemptKeys.detail(attemptId), (curr) => {
        if (!curr) return curr;
        const idx = curr.answers.findIndex((a) => a.question_id === saved.question_id);
        const next =
          idx >= 0
            ? curr.answers.map((item, i) => (i === idx ? saved : item))
            : [...curr.answers, saved];
        return { ...curr, answers: next };
      });
    },
  });
}

export function useSubmitAttemptMutation(attemptId: string) {
  const queryClient = useQueryClient();
  return useMutation<AttemptResultResponse, ApiError, void>({
    mutationFn: () => api.post<AttemptResultResponse>(`/api/v1/attempts/${attemptId}/submit`),
    onSuccess: (result) => {
      toast.success("Exam submitted");
      queryClient.setQueryData(attemptKeys.result(attemptId), result);
      void queryClient.invalidateQueries({ queryKey: attemptKeys.detail(attemptId) });
      void queryClient.invalidateQueries({ queryKey: attemptKeys.forExam(result.exam_id) });
    },
  });
}

export function useAttemptResultQuery(attemptId: string | undefined) {
  return useQuery<AttemptResultResponse, ApiError>({
    queryKey: attemptKeys.result(attemptId ?? ""),
    queryFn: () => api.get<AttemptResultResponse>(`/api/v1/attempts/${attemptId}/result`),
    enabled: Boolean(attemptId),
  });
}
