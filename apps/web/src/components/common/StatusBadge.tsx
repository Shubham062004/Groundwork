import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";

export type SemanticStatus =
  | "ok"
  | "ready"
  | "published"
  | "submitted"
  | "strong"
  | "processing"
  | "generating"
  | "in_progress"
  | "developing"
  | "degraded"
  | "warning"
  | "needs_revision"
  | "expired"
  | "error"
  | "failed"
  | "draft"
  | "uploaded"
  | "not_enough_data";

const STATUS_CONFIG: Record<
  SemanticStatus,
  {
    variant: "success" | "warning" | "danger" | "default" | "neutral";
    icon: typeof CheckCircle2;
    defaultLabel: string;
    spin?: boolean;
  }
> = {
  ok: { variant: "success", icon: CheckCircle2, defaultLabel: "Healthy" },
  ready: { variant: "success", icon: CheckCircle2, defaultLabel: "Ready" },
  published: { variant: "success", icon: CheckCircle2, defaultLabel: "Published" },
  submitted: { variant: "success", icon: CheckCircle2, defaultLabel: "Submitted" },
  strong: { variant: "success", icon: CheckCircle2, defaultLabel: "Strong" },
  processing: { variant: "default", icon: Loader2, defaultLabel: "Processing", spin: true },
  generating: { variant: "default", icon: Loader2, defaultLabel: "Generating", spin: true },
  in_progress: { variant: "default", icon: Clock, defaultLabel: "In progress" },
  developing: { variant: "default", icon: Clock, defaultLabel: "Developing" },
  degraded: { variant: "warning", icon: AlertTriangle, defaultLabel: "Degraded" },
  warning: { variant: "warning", icon: AlertTriangle, defaultLabel: "Warning" },
  needs_revision: { variant: "warning", icon: AlertTriangle, defaultLabel: "Needs revision" },
  expired: { variant: "warning", icon: Clock, defaultLabel: "Expired" },
  error: { variant: "danger", icon: XCircle, defaultLabel: "Error" },
  failed: { variant: "danger", icon: XCircle, defaultLabel: "Failed" },
  draft: { variant: "neutral", icon: Clock, defaultLabel: "Draft" },
  uploaded: { variant: "neutral", icon: Clock, defaultLabel: "Queued" },
  not_enough_data: { variant: "neutral", icon: Clock, defaultLabel: "Not enough data" },
};

interface StatusBadgeProps {
  status: SemanticStatus;
  label?: string;
}

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const cfg = STATUS_CONFIG[status];
  const Icon = cfg.icon;
  return (
    <Badge variant={cfg.variant}>
      <Icon
        className={cfg.spin ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"}
        aria-hidden="true"
      />
      <span>{label ?? cfg.defaultLabel}</span>
    </Badge>
  );
}
