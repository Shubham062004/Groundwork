import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertCircle,
  Download,
  Laptop,
  LogOut,
  Moon,
  Shield,
  Sun,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useCurrentUser, useLogoutAllMutation } from "@/features/auth/api";
import { PasswordInput } from "@/features/auth/components/PasswordInput";
import {
  downloadAccountExport,
  useAuditEventsQuery,
  useChangePasswordMutation,
  useDeleteAccountMutation,
  useRevokeSessionMutation,
  useSessionsQuery,
  useUpdateProfileMutation,
} from "@/features/settings/api";
import { useTheme, type ThemePreference } from "@/hooks/useTheme";
import { formatDateTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

const profileSchema = z.object({
  name: z.string().trim().min(1, "Name is required").max(120, "Name is too long"),
});
type ProfileFormValues = z.infer<typeof profileSchema>;

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Current password is required"),
    new_password: z
      .string()
      .min(10, "New password must be at least 10 characters")
      .max(128, "Password too long"),
    confirm_password: z.string(),
  })
  .refine((d) => d.new_password === d.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });
type PasswordFormValues = z.infer<typeof passwordSchema>;

const THEME_OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: "system", label: "System", icon: Laptop },
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

export function SettingsPage() {
  const navigate = useNavigate();
  const { theme, setTheme } = useTheme();
  const meQuery = useCurrentUser();
  const sessionsQuery = useSessionsQuery();
  const auditQuery = useAuditEventsQuery();

  const updateProfileMutation = useUpdateProfileMutation();
  const changePasswordMutation = useChangePasswordMutation();
  const revokeSessionMutation = useRevokeSessionMutation();
  const logoutAllMutation = useLogoutAllMutation();
  const deleteAccountMutation = useDeleteAccountMutation();

  const [exporting, setExporting] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");

  const profileForm = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    values: { name: meQuery.data?.name ?? "" },
  });

  const passwordForm = useForm<PasswordFormValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: "", new_password: "", confirm_password: "" },
  });

  if (meQuery.isPending) {
    return <RouteLoading />;
  }

  if (meQuery.isError || !meQuery.data) {
    return (
      <ErrorState
        title="Could not load account settings"
        message={meQuery.error?.message || "Account unavailable"}
        onRetry={() => void meQuery.refetch()}
      />
    );
  }

  const user = meQuery.data;

  const handleExport = async () => {
    setExporting(true);
    try {
      await downloadAccountExport();
      toast.success("Account archive downloaded");
      void auditQuery.refetch();
    } catch (error) {
      toast.error((error as Error).message || "Export failed");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Manage your profile, theme, security sessions, and personal data controls."
      />

      {/* Profile */}
      <Card>
        <CardHeader>
          <CardTitle>Profile</CardTitle>
          <CardDescription>Your account identity inside Groundwork.</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={profileForm.handleSubmit((values) =>
              updateProfileMutation.mutate({ name: values.name })
            )}
            className="max-w-md space-y-4"
          >
            {updateProfileMutation.isError ? (
              <Alert variant="danger" role="alert">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{updateProfileMutation.error.message}</span>
              </Alert>
            ) : null}

            <div className="space-y-1.5">
              <Label htmlFor="settings-name">Full name</Label>
              <Input id="settings-name" {...profileForm.register("name")} />
              {profileForm.formState.errors.name ? (
                <p className="text-xs text-destructive">
                  {profileForm.formState.errors.name.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="settings-email">Email</Label>
              <Input id="settings-email" value={user.email} disabled />
            </div>

            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <span>Role:</span>
              <Badge variant="neutral" className="capitalize">
                {user.role}
              </Badge>
            </div>

            <Button type="submit" disabled={updateProfileMutation.isPending}>
              {updateProfileMutation.isPending ? "Saving..." : "Save profile"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Theme */}
      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose system, light, or dark theme preference.</CardDescription>
        </CardHeader>
        <CardContent>
          <div role="radiogroup" aria-label="Theme preference" className="grid max-w-md grid-cols-3 gap-2">
            {THEME_OPTIONS.map((option) => {
              const Icon = option.icon;
              const selected = theme === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => setTheme(option.value)}
                  className={cn(
                    "flex min-h-[48px] items-center justify-center gap-2 rounded-control border px-3 py-2 text-sm font-medium transition-colors",
                    selected
                      ? "border-primary bg-primary-soft text-primary"
                      : "border-border bg-surface text-foreground hover:bg-surface-muted"
                  )}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{option.label}</span>
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Password */}
      <Card>
        <CardHeader>
          <CardTitle>Change Password</CardTitle>
          <CardDescription>
            Updating your password automatically signs out all other active sessions.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={passwordForm.handleSubmit((values) =>
              changePasswordMutation.mutate(
                {
                  current_password: values.current_password,
                  new_password: values.new_password,
                },
                {
                  onSuccess: () => passwordForm.reset(),
                }
              )
            )}
            className="max-w-md space-y-4"
          >
            {changePasswordMutation.isError ? (
              <Alert variant="danger" role="alert">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{changePasswordMutation.error.message}</span>
              </Alert>
            ) : null}

            <div className="space-y-1.5">
              <Label htmlFor="settings-cur-pw">Current password</Label>
              <PasswordInput
                id="settings-cur-pw"
                autoComplete="current-password"
                {...passwordForm.register("current_password")}
              />
              {passwordForm.formState.errors.current_password ? (
                <p className="text-xs text-destructive">
                  {passwordForm.formState.errors.current_password.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="settings-new-pw">New password</Label>
              <PasswordInput
                id="settings-new-pw"
                autoComplete="new-password"
                {...passwordForm.register("new_password")}
              />
              {passwordForm.formState.errors.new_password ? (
                <p className="text-xs text-destructive">
                  {passwordForm.formState.errors.new_password.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="settings-confirm-pw">Confirm new password</Label>
              <PasswordInput
                id="settings-confirm-pw"
                autoComplete="new-password"
                {...passwordForm.register("confirm_password")}
              />
              {passwordForm.formState.errors.confirm_password ? (
                <p className="text-xs text-destructive">
                  {passwordForm.formState.errors.confirm_password.message}
                </p>
              ) : null}
            </div>

            <Button type="submit" disabled={changePasswordMutation.isPending}>
              {changePasswordMutation.isPending ? "Updating..." : "Update password"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Active Sessions */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Active Sessions</CardTitle>
              <CardDescription>
                Devices currently signed in to your account (14-day sliding sessions).
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              disabled={logoutAllMutation.isPending}
              onClick={() =>
                logoutAllMutation.mutate(undefined, {
                  onSettled: () => navigate("/login", { replace: true }),
                })
              }
            >
              <LogOut className="h-4 w-4" />
              Log out of all devices
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {sessionsQuery.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : sessionsQuery.isError ? (
            <ErrorState
              title="Could not load sessions"
              message={sessionsQuery.error.message}
              onRetry={() => void sessionsQuery.refetch()}
            />
          ) : (
            <ul className="space-y-2">
              {sessionsQuery.data.map((sess) => (
                <li
                  key={sess.id}
                  className="flex flex-col gap-2 rounded-control border border-border p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-medium">
                        {sess.user_agent || "Browser session"}
                      </span>
                      {sess.is_current ? <Badge variant="success">Current device</Badge> : null}
                    </div>
                    <p className="font-numeric text-xs text-muted-foreground">
                      Last active {formatDateTime(sess.last_seen_at)} · Expires{" "}
                      {formatDateTime(sess.expires_at)}
                    </p>
                  </div>

                  {!sess.is_current ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={revokeSessionMutation.isPending}
                      onClick={() => revokeSessionMutation.mutate(sess.id)}
                    >
                      Revoke
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Data Controls & Audit Log */}
      <Card>
        <CardHeader>
          <CardTitle>Data & Privacy</CardTitle>
          <CardDescription>
            Download a JSON archive of your documents, chats, exams, and mastery data, or permanently
            delete your account.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="flex flex-wrap gap-3">
            <Button variant="outline" onClick={() => void handleExport()} disabled={exporting}>
              <Download className="h-4 w-4" />
              {exporting ? "Preparing archive..." : "Export my data (JSON)"}
            </Button>

            <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
              <Trash2 className="h-4 w-4" />
              Delete account
            </Button>
          </div>

          {auditQuery.data && auditQuery.data.length > 0 ? (
            <div className="space-y-2 border-t border-border pt-4">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                <Shield className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Recent security & account events</span>
              </div>
              <ul className="max-h-48 space-y-1.5 overflow-y-auto text-xs">
                {auditQuery.data.slice(0, 12).map((ev) => (
                  <li
                    key={ev.id}
                    className="flex items-center justify-between gap-2 rounded bg-surface-muted/50 px-3 py-1.5"
                  >
                    <span className="font-mono">{ev.event_type}</span>
                    <span className="font-numeric text-muted-foreground">
                      {formatDateTime(ev.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete your Groundwork account?</DialogTitle>
            <DialogDescription>
              This permanently removes your account, uploaded PDFs, embeddings, chats, exams, and
              mastery records. This cannot be undone.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-3">
            {deleteAccountMutation.isError ? (
              <Alert variant="danger" role="alert">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{deleteAccountMutation.error.message}</span>
              </Alert>
            ) : null}

            <div className="space-y-1.5">
              <Label htmlFor="confirm-delete-password">Confirm with your password</Label>
              <PasswordInput
                id="confirm-delete-password"
                value={deletePassword}
                onChange={(e) => setDeletePassword(e.target.value)}
                autoComplete="current-password"
              />
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={deleteAccountMutation.isPending || !deletePassword}
              onClick={() =>
                deleteAccountMutation.mutate(
                  { password: deletePassword },
                  {
                    onSuccess: () => {
                      setDeleteOpen(false);
                      toast.success("Account deleted");
                      navigate("/login", { replace: true });
                    },
                  }
                )
              }
            >
              {deleteAccountMutation.isPending ? "Deleting..." : "Permanently delete account"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default SettingsPage;
