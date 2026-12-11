import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError } from "@/lib/api-client";
import type { AuthResponse, MessageResponse, UserResponse } from "@/lib/api-types";

export const authKeys = {
  all: ["auth"] as const,
  me: () => [...authKeys.all, "me"] as const,
  sessions: () => [...authKeys.all, "sessions"] as const,
};

export function useCurrentUser() {
  return useQuery<UserResponse | null, ApiError>({
    queryKey: authKeys.me(),
    queryFn: async () => {
      try {
        return await api.get<UserResponse>("/api/v1/me", {
          skipUnauthorizedRedirect: true,
        });
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          return null;
        }
        throw error;
      }
    },
    staleTime: 60_000,
    retry: false,
  });
}

export function useLoginMutation() {
  const queryClient = useQueryClient();
  return useMutation<AuthResponse, ApiError, { email: string; password: string }>({
    mutationFn: (payload) => api.post<AuthResponse>("/api/v1/auth/login", payload),
    onSuccess: (data) => {
      queryClient.setQueryData(authKeys.me(), data.user);
    },
  });
}

export function useRegisterMutation() {
  const queryClient = useQueryClient();
  return useMutation<AuthResponse, ApiError, { name: string; email: string; password: string }>({
    mutationFn: (payload) => api.post<AuthResponse>("/api/v1/auth/register", payload),
    onSuccess: (data) => {
      queryClient.setQueryData(authKeys.me(), data.user);
    },
  });
}

export function useLogoutMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, void>({
    mutationFn: () => api.post<void>("/api/v1/auth/logout"),
    onSettled: () => {
      queryClient.setQueryData(authKeys.me(), null);
      queryClient.clear();
    },
  });
}

export function useLogoutAllMutation() {
  const queryClient = useQueryClient();
  return useMutation<void, ApiError, void>({
    mutationFn: () => api.post<void>("/api/v1/auth/logout-all"),
    onSettled: () => {
      queryClient.setQueryData(authKeys.me(), null);
      queryClient.clear();
    },
  });
}

export function useForgotPasswordMutation() {
  return useMutation<MessageResponse, ApiError, { email: string }>({
    mutationFn: (payload) => api.post<MessageResponse>("/api/v1/auth/password/forgot", payload),
  });
}

export function useResetPasswordMutation() {
  return useMutation<MessageResponse, ApiError, { token: string; new_password: string }>({
    mutationFn: (payload) => api.post<MessageResponse>("/api/v1/auth/password/reset", payload),
  });
}
