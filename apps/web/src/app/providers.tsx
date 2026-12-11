import * as Sentry from "@sentry/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Toaster } from "sonner";

import { ErrorBoundary } from "@/components/common/ErrorBoundary";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ApiError } from "@/lib/api-client";
import { ThemeProvider } from "@/providers/ThemeProvider";

let sentryInitialized = false;

function ensureSentryInitialized(): void {
  if (sentryInitialized) {
    return;
  }
  const dsn = import.meta.env.VITE_SENTRY_DSN?.trim();
  if (dsn) {
    Sentry.init({
      dsn,
      tracesSampleRate: 0.1,
    });
  }
  sentryInitialized = true;
}

ensureSentryInitialized();

export function AppProviders({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            retry: (failureCount, error) => {
              if (error instanceof ApiError && error.status < 500) {
                return false;
              }
              return failureCount < 2;
            },
          },
          mutations: {
            retry: false,
          },
        },
      })
  );

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider delayDuration={250}>
          <ErrorBoundary>
            {children}
            <Toaster position="bottom-right" richColors closeButton />
          </ErrorBoundary>
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
