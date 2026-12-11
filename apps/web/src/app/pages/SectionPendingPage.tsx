import { Layers } from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { PageHeader } from "@/components/common/PageHeader";
import { Button } from "@/components/ui/button";

export function SectionPendingPage({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="space-y-6">
      <PageHeader title={title} description={description} />
      <EmptyState
        icon={Layers}
        title={`${title} is queued in the build plan`}
        description="This route shell is wired into the application router and will load its dedicated feature module in the upcoming phase."
        action={
          <Button asChild variant="outline">
            <Link to="/">Back to Workspace</Link>
          </Button>
        }
      />
    </div>
  );
}

export default SectionPendingPage;
