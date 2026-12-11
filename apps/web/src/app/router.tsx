import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { AppLayout } from "@/app/layouts/AppLayout";
import { AuthLayout } from "@/app/layouts/AuthLayout";
import { FocusLayout } from "@/app/layouts/FocusLayout";
import { NotFoundPage } from "@/app/pages/NotFoundPage";
import { WorkspaceBootstrapPage } from "@/app/pages/WorkspaceBootstrapPage";
import { RouteLoading } from "@/components/common/RouteLoading";
import { GuestOnlyRoute, ProtectedRoute } from "@/features/auth/components/AuthGuard";
import { ForgotPasswordPage } from "@/features/auth/pages/ForgotPasswordPage";
import { LoginPage } from "@/features/auth/pages/LoginPage";
import { RegisterPage } from "@/features/auth/pages/RegisterPage";
import { ResetPasswordPage } from "@/features/auth/pages/ResetPasswordPage";
import { setUnauthorizedHandler } from "@/lib/api-client";

const LazySectionPending = lazy(() => import("@/app/pages/SectionPendingPage"));
const LazyDocumentsPage = lazy(() => import("@/features/documents/pages/DocumentsPage"));
const LazyDocumentDetailPage = lazy(() => import("@/features/documents/pages/DocumentDetailPage"));
const LazyChatPage = lazy(() => import("@/features/chat/pages/ChatPage"));

function UnauthorizedRedirectBridge() {
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    setUnauthorizedHandler(() => {
      const publicAuthPaths = ["/login", "/register", "/forgot-password", "/reset-password"];
      if (publicAuthPaths.includes(location.pathname)) {
        return;
      }
      const next = encodeURIComponent(`${location.pathname}${location.search}`);
      navigate(`/login?next=${next}`, { replace: true });
    });
    return () => setUnauthorizedHandler(null);
  }, [location.pathname, location.search, navigate]);

  return null;
}

function LazyFallback({ title, description }: { title: string; description: string }) {
  return (
    <Suspense fallback={<RouteLoading />}>
      <LazySectionPending title={title} description={description} />
    </Suspense>
  );
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <UnauthorizedRedirectBridge />
      <Routes>
        <Route element={<AuthLayout />}>
          <Route element={<GuestOnlyRoute />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
        </Route>

        <Route element={<ProtectedRoute />}>
          <Route element={<FocusLayout />}>
            <Route
              path="/attempts/:id"
              element={<LazyFallback title="Exam attempt" description="Distraction-free exam" />}
            />
          </Route>

          <Route element={<AppLayout />}>
            <Route path="/" element={<WorkspaceBootstrapPage />} />
            <Route
              path="/dashboard"
              element={<LazyFallback title="Dashboard" description="Overview and next step" />}
            />
            <Route
              path="/documents"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyDocumentsPage />
                </Suspense>
              }
            />
            <Route
              path="/documents/:id"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyDocumentDetailPage />
                </Suspense>
              }
            />
            <Route
              path="/chat/:id"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyChatPage />
                </Suspense>
              }
            />
            <Route
              path="/exams"
              element={<LazyFallback title="Exams" description="Generated MCQ assessments" />}
            />
            <Route
              path="/exams/new"
              element={
                <LazyFallback title="Create exam" description="Configure sources and topics" />
              }
            />
            <Route
              path="/exams/:id"
              element={
                <LazyFallback title="Exam preview" description="Inspect and publish questions" />
              }
            />
            <Route
              path="/attempts/:id/result"
              element={<LazyFallback title="Exam results" description="Score and source review" />}
            />
            <Route
              path="/progress"
              element={
                <LazyFallback title="Progress" description="Topic mastery and recommendations" />
              }
            />
            <Route
              path="/progress/topics/:id"
              element={
                <LazyFallback title="Topic detail" description="Mastery evidence and mistakes" />
              }
            />
            <Route
              path="/settings"
              element={<LazyFallback title="Settings" description="Profile, sessions, and data" />}
            />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
