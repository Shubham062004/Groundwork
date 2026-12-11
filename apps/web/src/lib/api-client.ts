import type { ApiErrorBody, ApiErrorEnvelope } from "@/lib/api-types";

const CSRF_COOKIE_NAME = "gw_csrf";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.details = body.details;
  }
}

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const prefix = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export function getCsrfToken(): string | null {
  return getCookie(CSRF_COOKIE_NAME);
}

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

const AUTH_EXEMPT_PREFIXES = ["/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/password"];

function shouldTriggerUnauthorizedRedirect(path: string): boolean {
  return !AUTH_EXEMPT_PREFIXES.some((prefix) => path.startsWith(prefix));
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipUnauthorizedRedirect?: boolean;
}

async function parseErrorBody(response: Response): Promise<ApiErrorBody> {
  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    if (data.error && typeof data.error.code === "string" && typeof data.error.message === "string") {
      return {
        code: data.error.code,
        message: data.error.message,
        details: data.error.details ?? {},
      };
    }
  } catch {
    // Response is not JSON; fall back to HTTP status text.
  }
  return {
    code: `HTTP_${response.status}`,
    message: response.statusText || "Request failed",
    details: {},
  };
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers: customHeaders, method = "GET", skipUnauthorizedRedirect, ...rest } = options;
  const upperMethod = method.toUpperCase();
  const headers = new Headers(customHeaders);

  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (!["GET", "HEAD", "OPTIONS"].includes(upperMethod)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(path, {
    ...rest,
    method: upperMethod,
    headers,
    credentials: "include",
    body:
      body === undefined
        ? undefined
        : isFormData
          ? (body as FormData)
          : JSON.stringify(body),
  });

  if (!response.ok) {
    const errorBody = await parseErrorBody(response);
    if (
      response.status === 401 &&
      !skipUnauthorizedRedirect &&
      shouldTriggerUnauthorizedRedirect(path) &&
      unauthorizedHandler
    ) {
      unauthorizedHandler();
    }
    throw new ApiError(response.status, errorBody);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return (await response.text()) as unknown as T;
  }
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "POST", body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "DELETE" }),
  upload: <T>(path: string, formData: FormData, options?: RequestOptions) =>
    apiRequest<T>(path, { ...options, method: "POST", body: formData }),
};
