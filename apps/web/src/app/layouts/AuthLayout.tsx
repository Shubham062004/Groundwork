import { BookOpenCheck } from "lucide-react";
import { Link, Outlet } from "react-router-dom";

import { ThemeToggle } from "@/components/common/ThemeToggle";

export function AuthLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <a href="#auth-content" className="skip-link">
        Skip to content
      </a>
      <header className="flex h-16 items-center justify-between border-b border-border bg-surface px-4 sm:px-6">
        <Link
          to="/"
          className="flex min-h-[44px] items-center gap-2.5 font-semibold tracking-tight text-foreground"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-control bg-primary text-primary-foreground">
            <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
          </span>
          <span>Groundwork</span>
        </Link>
        <ThemeToggle />
      </header>
      <main
        id="auth-content"
        tabIndex={-1}
        className="flex flex-1 items-center justify-center px-4 py-10 focus:outline-none"
      >
        <div className="w-full max-w-md">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
