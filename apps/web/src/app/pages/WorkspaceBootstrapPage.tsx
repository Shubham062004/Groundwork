import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowRight, FileText } from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api-client";
import type { HealthResponse } from "@/lib/api-types";

export function WorkspaceBootstrapPage() {
  const healthQuery = useQuery({
    queryKey: ["system", "health"],
    queryFn: () => api.get<HealthResponse>("/api/v1/health", { skipUnauthorizedRedirect: true }),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow={<Badge variant="evidence">Evidence you can see</Badge>}
        title="Groundwork Workspace"
        description="Private, source-grounded PDF study and MCQ examination workspace."
      />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Activity className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle>Backend Connectivity</CardTitle>
            </div>
            {healthQuery.data ? <StatusBadge status={healthQuery.data.status} /> : null}
          </div>
          <CardDescription>Live status reported by GET /api/v1/health</CardDescription>
        </CardHeader>
        <CardContent>
          {healthQuery.isPending ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Skeleton className="h-20 rounded-control" />
              <Skeleton className="h-20 rounded-control" />
              <Skeleton className="h-20 rounded-control" />
              <Skeleton className="h-20 rounded-control" />
            </div>
          ) : healthQuery.isError ? (
            <ErrorState
              title="API not reachable"
              message={healthQuery.error.message}
              onRetry={() => void healthQuery.refetch()}
            />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(healthQuery.data.checks).map(([name, check]) => (
                <div
                  key={name}
                  className="flex flex-col justify-between rounded-control border border-border bg-surface-muted/50 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium capitalize text-foreground">{name}</span>
                    <StatusBadge status={check.status} />
                  </div>
                  <p className="mt-2 font-numeric text-xs text-muted-foreground">
                    {check.latency_ms != null
                      ? `${check.latency_ms.toFixed(1)} ms`
                      : (check.detail ?? "Ready")}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <EmptyState
        icon={FileText}
        title="Study workspace ready"
        description="Accounts, PDF ingestion, grounded chat, and MCQ exams connect into this workspace as Phase 1–4 modules are added."
        action={
          <Button asChild variant="outline">
            <Link to="/documents">
              Explore navigation
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        }
      />
    </div>
  );
}
