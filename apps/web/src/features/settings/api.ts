import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { authKeys } from "@/features/auth/api";
import { api, ApiError } from "@/lib/api-client";
import type {
  AuditEventResponse,
  SessionInfoResponse,
  UserResponse,
} from "@/lib/api-types";

export function useUpdateProfileMutation() {
  const queryClient = useQueryClient();
  return useMutation<UserResponse, ApiError, { name: string }>({
    mutationFn: (payload) => api.patch<UserResponse>("/api/v1/me", payload),
    onSuccess: (user) => {
      toast.success("Profile updated");
      queryClient.setQueryData(authKeys.me(), user);
    },
  });
}

export function useChangePasswordMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, { current_password: string; new_password: string }>({
    mutationFn: (payload) => api.put<void>("/api/v1/me/password", payload),
    onSuccess: () => {
      toast.success("Password updated and other sessions signed out");
      void queryClient.invalidateQueries({ queryKey: authKeys.sessions() });
    },
  });
}

export function useSessionsQuery() {
  return useQuery<SessionInfoResponse[], ApiError>({
    queryKey: authKeys.sessions(),
    queryFn: () => api.get<SessionInfoResponse[]>("/api/v1/me/sessions"),
  });
}

export function useRevokeSessionMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (sessionId) => api.delete<void>(`/api/v1/me/sessions/${sessionId}`),
    onSuccess: () => {
      toast.success("Session revoked");
      void queryClient.invalidateQueries({ queryKey: authKeys.sessions() });
    },
  });
}

export function useAuditEventsQuery() {
  return useQuery<AuditEventResponse[], ApiError>({
    queryKey: [...authKeys.all, "audit-events"],
    queryFn: () => api.get<AuditEventResponse[]>("/api/v1/me/audit-events"),
  });
}

export function useDeleteAccountMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, { password: string }>({
    mutationFn: (payload) => api.delete<void>("/api/v1/me", { body: payload }),
    onSuccess: () => {
      queryClient.setQueryData(authKeys.me(), null);
      queryClient.clear();
    },
  });
}

export async function downloadAccountExport(): Promise<void> {
  const response = await fetch("/api/v1/me/export", {
    method: "GET",
    credentials: "include",
  });
  if (!response.ok) {
    throw new Error(`Export failed (${response.status})`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "groundwork-export.json";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
