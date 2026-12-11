import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { AppLayout } from "@/app/layouts/AppLayout";
import { AuthLayout } from "@/app/layouts/AuthLayout";
import { FocusLayout } from "@/app/layouts/FocusLayout";
import { NotFoundPage } from "@/app/pages/NotFoundPage";
import { WorkspacePage } from "@/app/pages/WorkspacePage";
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
const LazyExamsPage = lazy(() => import("@/features/exams/pages/ExamsPage"));
const LazyExamNewPage = lazy(() => import("@/features/exams/pages/ExamNewPage"));
const LazyExamDetailPage = lazy(() => import("@/features/exams/pages/ExamDetailPage"));
const LazyAttemptPage = lazy(() => import("@/features/attempts/pages/AttemptPage"));
const LazyAttemptResultPage = lazy(() => import("@/features/results/pages/AttemptResultPage"));
const LazyProgressPage = lazy(() => import("@/features/progress/pages/ProgressPage"));
const LazyTopicDetailPage = lazy(() => import("@/features/progress/pages/TopicDetailPage"));
const LazyDashboardPage = lazy(() => import("@/features/progress/pages/DashboardPage"));
const LazySettingsPage = lazy(() => import("@/features/settings/pages/SettingsPage"));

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
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyAttemptPage />
                </Suspense>
              }
            />
          </Route>

          <Route element={<AppLayout />}>
            <Route path="/" element={<WorkspacePage />} />
            <Route
              path="/dashboard"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyDashboardPage />
                </Suspense>
              }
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
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyExamsPage />
                </Suspense>
              }
            />
            <Route
              path="/exams/new"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyExamNewPage />
                </Suspense>
              }
            />
            <Route
              path="/exams/:id"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyExamDetailPage />
                </Suspense>
              }
            />
            <Route
              path="/attempts/:id/result"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyAttemptResultPage />
                </Suspense>
              }
            />
            <Route
              path="/progress"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyProgressPage />
                </Suspense>
              }
            />
            <Route
              path="/progress/topics/:id"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazyTopicDetailPage />
                </Suspense>
              }
            />
            <Route
              path="/settings"
              element={
                <Suspense fallback={<RouteLoading />}>
                  <LazySettingsPage />
                </Suspense>
              }
            />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
