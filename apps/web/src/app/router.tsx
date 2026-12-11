import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { AppLayout } from "@/app/layouts/AppLayout";
import { AuthLayout } from "@/app/layouts/AuthLayout";
import { FocusLayout } from "@/app/layouts/FocusLayout";
import { NotFoundPage } from "@/app/pages/NotFoundPage";
import { WorkspaceBootstrapPage } from "@/app/pages/WorkspaceBootstrapPage";
import { RouteLoading } from "@/components/common/RouteLoading";
import { setUnauthorizedHandler } from "@/lib/api-client";

const LazySectionPending = lazy(() => import("@/app/pages/SectionPendingPage"));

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
          <Route
            path="/login"
            element={<LazyFallback title="Sign in" description="Account authentication" />}
          />
          <Route
            path="/register"
            element={<LazyFallback title="Create account" description="Student registration" />}
          />
          <Route
            path="/forgot-password"
            element={<LazyFallback title="Reset password" description="Password recovery" />}
          />
          <Route
            path="/reset-password"
            element={<LazyFallback title="Choose new password" description="Password recovery" />}
          />
        </Route>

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
            element={<LazyFallback title="Documents" description="Uploaded PDF library" />}
          />
          <Route
            path="/documents/:id"
            element={<LazyFallback title="Document detail" description="Pages, warnings, and topics" />}
          />
          <Route
            path="/chat/:id"
            element={<LazyFallback title="Study chat" description="Source-grounded Q&A" />}
          />
          <Route
            path="/exams"
            element={<LazyFallback title="Exams" description="Generated MCQ assessments" />}
          />
          <Route
            path="/exams/new"
            element={<LazyFallback title="Create exam" description="Configure sources and topics" />}
          />
          <Route
            path="/exams/:id"
            element={<LazyFallback title="Exam preview" description="Inspect and publish questions" />}
          />
          <Route
            path="/attempts/:id/result"
            element={<LazyFallback title="Exam results" description="Score and source review" />}
          />
          <Route
            path="/progress"
            element={<LazyFallback title="Progress" description="Topic mastery and recommendations" />}
          />
          <Route
            path="/progress/topics/:id"
            element={<LazyFallback title="Topic detail" description="Mastery evidence and mistakes" />}
          />
          <Route
            path="/settings"
            element={<LazyFallback title="Settings" description="Profile, sessions, and data" />}
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
