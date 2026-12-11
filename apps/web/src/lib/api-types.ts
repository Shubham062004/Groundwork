export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface DependencyCheck {
  status: "ok" | "degraded" | "error";
  latency_ms?: number | null;
  detail?: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded" | "error";
  service: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyCheck>;
}

export interface UserResponse {
  id: string;
  name: string;
  email: string;
  role: string;
  status: string;
  email_verified_at: string | null;
  created_at: string;
}

export interface AuthResponse {
  user: UserResponse;
}

export interface MessageResponse {
  message: string;
}

export interface SessionInfoResponse {
  id: string;
  user_agent: string | null;
  last_seen_at: string;
  expires_at: string;
  created_at: string;
  is_current: boolean;
}
