import { Outlet } from "react-router-dom";

export function FocusLayout() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <a href="#focus-content" className="skip-link">
        Skip to exam content
      </a>
      <div id="focus-content" tabIndex={-1} className="focus:outline-none">
        <Outlet />
      </div>
    </div>
  );
}
