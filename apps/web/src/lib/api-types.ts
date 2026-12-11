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
