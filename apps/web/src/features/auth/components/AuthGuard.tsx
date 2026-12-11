import { Navigate, Outlet, useLocation } from "react-router-dom";

import { ErrorState } from "@/components/common/ErrorState";
import { RouteLoading } from "@/components/common/RouteLoading";
import { useCurrentUser } from "@/features/auth/api";

export function sanitizeRedirectPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/";
  }
  return raw;
}

export function ProtectedRoute() {
  const location = useLocation();
  const meQuery = useCurrentUser();

  if (meQuery.isPending) {
    return (
      <div className="mx-auto max-w-content px-4 py-8">
        <RouteLoading />
      </div>
    );
  }

  if (meQuery.isError) {
    return (
      <div className="mx-auto max-w-lg px-4 py-12">
        <ErrorState
          title="Could not verify your session"
          message={meQuery.error.message}
          onRetry={() => void meQuery.refetch()}
        />
      </div>
    );
  }

  if (!meQuery.data) {
    const returnTo = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/login?next=${returnTo}`} replace />;
  }

  return <Outlet />;
}

export function GuestOnlyRoute() {
  const location = useLocation();
  const meQuery = useCurrentUser();

  if (meQuery.isPending) {
    return <RouteLoading />;
  }

  if (meQuery.data) {
    const params = new URLSearchParams(location.search);
    const target = sanitizeRedirectPath(params.get("next"));
    return <Navigate to={target} replace />;
  }

  return <Outlet />;
}
