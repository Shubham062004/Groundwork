import { Compass } from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { Button } from "@/components/ui/button";

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg py-12">
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The page you requested does not exist or may have moved."
        action={
          <Button asChild>
            <Link to="/">Return to Workspace</Link>
          </Button>
        }
      />
    </div>
  );
}
