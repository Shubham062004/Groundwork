import {
  BookOpenCheck,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileText,
  Home,
  LayoutDashboard,
  LogOut,
  MoreHorizontal,
  Settings,
  TrendingUp,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { useCurrentUser, useLogoutMutation } from "@/features/auth/api";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Home;
  end?: boolean;
}

const DESKTOP_NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Workspace", icon: Home, end: true },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/exams", label: "Exams", icon: ClipboardCheck },
  { to: "/progress", label: "Progress", icon: TrendingUp },
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/settings", label: "Settings", icon: Settings },
];

const MOBILE_PRIMARY_TABS: NavItem[] = [
  { to: "/", label: "Workspace", icon: Home, end: true },
  { to: "/documents", label: "Docs", icon: FileText },
  { to: "/exams", label: "Exams", icon: ClipboardCheck },
  { to: "/progress", label: "Progress", icon: TrendingUp },
];

const MOBILE_MORE_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout({ footerSlot }: { footerSlot?: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const navigate = useNavigate();
  const meQuery = useCurrentUser();
  const logoutMutation = useLogoutMutation();

  const handleLogout = () => {
    logoutMutation.mutate(undefined, {
      onSettled: () => {
        setMoreOpen(false);
        navigate("/login", { replace: true });
      },
    });
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Desktop collapsible sidebar */}
      <aside
        aria-label="Primary sidebar"
        className={cn(
          "hidden lg:flex lg:flex-col lg:shrink-0 border-r border-border bg-surface transition-[width] duration-ui",
          collapsed ? "lg:w-[76px]" : "lg:w-[244px]"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-border px-4">
          <Link
            to="/"
            className="flex min-h-[44px] items-center gap-2.5 font-semibold tracking-tight text-foreground"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-control bg-primary text-primary-foreground">
              <BookOpenCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            {!collapsed ? <span className="text-base">Groundwork</span> : null}
          </Link>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </Button>
        </div>

        <nav aria-label="Primary navigation" className="flex-1 space-y-1 p-3">
          {DESKTOP_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  cn(
                    "flex min-h-[44px] items-center gap-3 rounded-control px-3 py-2 text-sm font-medium transition-colors duration-ui",
                    collapsed && "justify-center px-0",
                    isActive
                      ? "bg-primary-soft text-primary"
                      : "text-muted-foreground hover:bg-surface-muted hover:text-foreground"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!collapsed ? <span>{item.label}</span> : null}
              </NavLink>
            );
          })}
        </nav>

        <div className="space-y-2 border-t border-border p-3">
          <div className={cn("flex items-center", collapsed ? "justify-center" : "justify-between")}>
            {!collapsed ? (
              <span className="text-xs font-medium text-muted-foreground">Appearance</span>
            ) : null}
            <ThemeToggle />
          </div>

          {meQuery.data ? (
            <div className={cn("flex items-center gap-2", collapsed && "justify-center")}>
              {!collapsed ? (
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-foreground">
                    {meQuery.data.name}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">{meQuery.data.email}</p>
                </div>
              ) : null}
              <Button
                variant="ghost"
                size="icon"
                onClick={handleLogout}
                disabled={logoutMutation.isPending}
                aria-label="Sign out"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          ) : null}

          {footerSlot ? <div className="mt-2">{footerSlot}</div> : null}
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-surface/95 px-4 backdrop-blur lg:hidden">
          <Link
            to="/"
            className="flex min-h-[44px] items-center gap-2 font-semibold tracking-tight text-foreground"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-control bg-primary text-primary-foreground">
              <BookOpenCheck className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>Groundwork</span>
          </Link>
          <ThemeToggle />
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-content flex-1 px-4 py-6 pb-24 focus:outline-none sm:px-6 lg:px-8 lg:py-8 lg:pb-10"
        >
          <Outlet />
        </main>
      </div>

      {/* Mobile bottom tab bar: 4 primary items + More sheet */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-5 border-t border-border bg-surface/95 backdrop-blur lg:hidden"
      >
        {MOBILE_PRIMARY_TABS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  "flex min-h-[56px] flex-col items-center justify-center gap-1 px-1 py-1.5 text-[11px] font-medium transition-colors",
                  isActive ? "text-primary" : "text-muted-foreground hover:text-foreground"
                )
              }
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
              <span className="truncate">{item.label}</span>
            </NavLink>
          );
        })}

        <Sheet open={moreOpen} onOpenChange={setMoreOpen}>
          <SheetTrigger asChild>
            <button
              type="button"
              className="flex min-h-[56px] flex-col items-center justify-center gap-1 px-1 py-1.5 text-[11px] font-medium text-muted-foreground hover:text-foreground"
            >
              <MoreHorizontal className="h-5 w-5" aria-hidden="true" />
              <span>More</span>
            </button>
          </SheetTrigger>
          <SheetContent side="bottom">
            <SheetHeader>
              <SheetTitle>More sections</SheetTitle>
              <SheetDescription>
                {meQuery.data ? `Signed in as ${meQuery.data.email}` : "Navigation & account"}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-2 p-5">
              {MOBILE_MORE_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setMoreOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex min-h-[48px] items-center gap-3 rounded-control px-4 py-2 text-sm font-medium",
                        isActive
                          ? "bg-primary-soft text-primary"
                          : "bg-surface-muted text-foreground hover:bg-border"
                      )
                    }
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}

              {meQuery.data ? (
                <Button
                  variant="outline"
                  onClick={handleLogout}
                  disabled={logoutMutation.isPending}
                  className="mt-2 w-full justify-start gap-3"
                >
                  <LogOut className="h-4 w-4" />
                  <span>{logoutMutation.isPending ? "Signing out..." : "Sign out"}</span>
                </Button>
              ) : null}
            </div>
          </SheetContent>
        </Sheet>
      </nav>
    </div>
  );
}
