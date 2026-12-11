import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api, ApiError, getCsrfToken } from "@/lib/api-client";
import type {
  ChatCitation,
  ChatMessageResponse,
  ChatSessionDetailResponse,
  ChatSessionListResponse,
  ChatSessionResponse,
} from "@/lib/api-types";

export const chatKeys = {
  all: ["chat"] as const,
  list: () => [...chatKeys.all, "sessions"] as const,
  detail: (sessionId: string) => [...chatKeys.all, "session", sessionId] as const,
};

export function useChatSessionsQuery(limit = 20) {
  return useQuery<ChatSessionListResponse, ApiError>({
    queryKey: chatKeys.list(),
    queryFn: () => api.get<ChatSessionListResponse>(`/api/v1/chat/sessions?limit=${limit}`),
  });
}

export function useChatSessionQuery(sessionId: string | undefined) {
  return useQuery<ChatSessionDetailResponse, ApiError>({
    queryKey: chatKeys.detail(sessionId ?? ""),
    queryFn: () => api.get<ChatSessionDetailResponse>(`/api/v1/chat/sessions/${sessionId}`),
    enabled: Boolean(sessionId),
  });
}

export function useCreateChatSessionMutation() {
  const queryClient = useQueryClient();
  return useMutation<
    ChatSessionDetailResponse,
    ApiError,
    { title?: string; document_ids?: string[] }
  >({
    mutationFn: (payload) => api.post<ChatSessionDetailResponse>("/api/v1/chat/sessions", payload),
    onSuccess: (created) => {
      queryClient.setQueryData(chatKeys.detail(created.id), created);
      void queryClient.invalidateQueries({ queryKey: chatKeys.list() });
    },
  });
}

export function useUpdateChatSessionMutation(sessionId: string) {
  const queryClient = useQueryClient();
  return useMutation<
    ChatSessionResponse,
    ApiError,
    { title?: string; document_ids?: string[] }
  >({
    mutationFn: (payload) =>
      api.patch<ChatSessionResponse>(`/api/v1/chat/sessions/${sessionId}`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: chatKeys.detail(sessionId) });
      void queryClient.invalidateQueries({ queryKey: chatKeys.list() });
    },
  });
}

export function useDeleteChatSessionMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (sessionId) => api.delete<void>(`/api/v1/chat/sessions/${sessionId}`),
    onSuccess: (_res, sessionId) => {
      toast.success("Chat session deleted");
      queryClient.removeQueries({ queryKey: chatKeys.detail(sessionId) });
      void queryClient.invalidateQueries({ queryKey: chatKeys.list() });
    },
  });
}

export interface StreamSourcePreview {
  source_label: string;
  document_id: string;
  document_title: string;
  page_start: number;
  page_end: number;
}

export interface StreamMetaEvent {
  user_message_id: string;
  rewritten_query: string | null;
  sufficient_evidence: boolean;
  sources: StreamSourcePreview[];
}

export interface StreamCallbacks {
  signal: AbortSignal;
  onMeta: (meta: StreamMetaEvent) => void;
  onToken: (delta: string) => void;
  onCitations: (citations: ChatCitation[]) => void;
  onDone: (message: ChatMessageResponse) => void;
  onError: (message: string) => void;
}

export async function streamChatMessage(
  sessionId: string,
  payload: { content: string; document_ids?: string[] },
  callbacks: StreamCallbacks
): Promise<void> {
  const headers = new Headers({
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  });
  const csrf = getCsrfToken();
  if (csrf) {
    headers.set("X-CSRF-Token", csrf);
  }

  const response = await fetch(`/api/v1/chat/sessions/${sessionId}/messages`, {
    method: "POST",
    headers,
    credentials: "include",
    body: JSON.stringify(payload),
    signal: callbacks.signal,
  });

  if (!response.ok || !response.body) {
    let errMsg = `Request failed (${response.status})`;
    try {
      const json = (await response.json()) as { error?: { message?: string } };
      if (json.error?.message) {
        errMsg = json.error.message;
      }
    } catch {
      // Ignore parse error on non-JSON failure.
    }
    throw new ApiError(response.status, {
      code: `HTTP_${response.status}`,
      message: errMsg,
      details: {},
    });
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const processBlock = (rawBlock: string) => {
    const lines = rawBlock.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }

    if (dataLines.length === 0) {
      return;
    }

    const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    if (eventName === "meta") {
      callbacks.onMeta(parsed as unknown as StreamMetaEvent);
    } else if (eventName === "token") {
      const delta = typeof parsed.delta === "string" ? parsed.delta : "";
      if (delta) {
        callbacks.onToken(delta);
      }
    } else if (eventName === "citations") {
      const citations = Array.isArray(parsed.citations) ? (parsed.citations as ChatCitation[]) : [];
      callbacks.onCitations(citations);
    } else if (eventName === "done") {
      if (parsed.message) {
        callbacks.onDone(parsed.message as ChatMessageResponse);
      }
    } else if (eventName === "error") {
      const msg = typeof parsed.message === "string" ? parsed.message : "Streaming error";
      callbacks.onError(msg);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      if (buffer.trim()) {
        processBlock(buffer);
      }
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    for (const block of parts) {
      if (block.trim()) {
        processBlock(block);
      }
    }
  }
}
