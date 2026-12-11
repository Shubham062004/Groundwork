import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { useResetPasswordMutation } from "@/features/auth/api";
import { PasswordInput } from "@/features/auth/components/PasswordInput";
import { resetPasswordSchema, type ResetPasswordFormValues } from "@/features/auth/schemas";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";
  const mutation = useResetPasswordMutation();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ResetPasswordFormValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { new_password: "", confirmPassword: "" },
  });

  const onSubmit = (values: ResetPasswordFormValues) => {
    if (!token) {
      return;
    }
    mutation.mutate({ token, new_password: values.new_password });
  };

  if (!token) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Invalid reset link</CardTitle>
          <CardDescription>
            This password reset link is missing a token or has expired.
          </CardDescription>
        </CardHeader>
        <CardFooter>
          <Button asChild className="w-full">
            <Link to="/forgot-password">Request a new reset link</Link>
          </Button>
        </CardFooter>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Choose a new password</CardTitle>
        <CardDescription>
          Resetting your password signs out all existing sessions for security.
        </CardDescription>
      </CardHeader>
      <form onSubmit={handleSubmit(onSubmit)} noValidate>
        <CardContent className="space-y-4">
          {mutation.isError ? (
            <Alert variant="danger" role="alert">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{mutation.error.message}</span>
            </Alert>
          ) : null}

          {mutation.isSuccess ? (
            <Alert variant="success" role="status">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{mutation.data.message}</span>
            </Alert>
          ) : null}

          {!mutation.isSuccess ? (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="reset-password">New password</Label>
                <PasswordInput
                  id="reset-password"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.new_password)}
                  aria-describedby={errors.new_password ? "reset-password-error" : undefined}
                  {...register("new_password")}
                />
                {errors.new_password ? (
                  <p id="reset-password-error" className="text-xs text-destructive">
                    {errors.new_password.message}
                  </p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="reset-confirm">Confirm new password</Label>
                <PasswordInput
                  id="reset-confirm"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.confirmPassword)}
                  aria-describedby={errors.confirmPassword ? "reset-confirm-error" : undefined}
                  {...register("confirmPassword")}
                />
                {errors.confirmPassword ? (
                  <p id="reset-confirm-error" className="text-xs text-destructive">
                    {errors.confirmPassword.message}
                  </p>
                ) : null}
              </div>
            </>
          ) : null}
        </CardContent>

        <CardFooter className="flex-col items-stretch gap-3">
          {mutation.isSuccess ? (
            <Button asChild>
              <Link to="/login">Sign in with new password</Link>
            </Button>
          ) : (
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? "Updating password..." : "Update password"}
            </Button>
          )}
        </CardFooter>
      </form>
    </Card>
  );
}
