import { MessageSquarePlus, MessagesSquare, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { PageHeader } from "@/components/common/PageHeader";
import { RouteLoading } from "@/components/common/RouteLoading";
import { Button } from "@/components/ui/button";
import {
  useChatSessionQuery,
  useChatSessionsQuery,
  useCreateChatSessionMutation,
  useDeleteChatSessionMutation,
} from "@/features/chat/api";
import { ChatPanel } from "@/features/chat/components/ChatPanel";
import { cn } from "@/lib/utils";

export function ChatPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const sessionsQuery = useChatSessionsQuery();
  const detailQuery = useChatSessionQuery(id);
  const createMutation = useCreateChatSessionMutation();
  const deleteMutation = useDeleteChatSessionMutation();

  const handleNewChat = () => {
    createMutation.mutate(
      {},
      {
        onSuccess: (created) => {
          navigate(`/chat/${created.id}`);
        },
      }
    );
  };

  if (detailQuery.isPending) {
    return <RouteLoading />;
  }

  if (detailQuery.isError) {
    return (
      <ErrorState
        title="Could not load chat session"
        message={detailQuery.error.message}
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const sessions = sessionsQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Study Chat"
        description="Ask source-grounded questions across your processed PDFs."
        actions={
          <Button onClick={handleNewChat} disabled={createMutation.isPending} size="sm">
            <MessageSquarePlus className="h-4 w-4" />
            New chat
          </Button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
        <aside aria-label="Chat history" className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Recent sessions
          </p>
          {sessions.length === 0 ? (
            <p className="text-xs text-muted-foreground">No previous chats yet.</p>
          ) : (
            <ul className="space-y-1">
              {sessions.map((item) => (
                <li key={item.id} className="flex items-center gap-1">
                  <Link
                    to={`/chat/${item.id}`}
                    className={cn(
                      "flex min-h-[40px] min-w-0 flex-1 items-center gap-2 rounded-control px-3 py-2 text-xs font-medium transition-colors",
                      item.id === id
                        ? "bg-primary-soft text-primary"
                        : "bg-surface text-muted-foreground hover:bg-surface-muted hover:text-foreground"
                    )}
                  >
                    <MessagesSquare className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span className="truncate">{item.title}</span>
                  </Link>
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label={`Delete chat ${item.title}`}
                    onClick={() =>
                      deleteMutation.mutate(item.id, {
                        onSuccess: () => {
                          if (item.id === id) {
                            navigate("/", { replace: true });
                          }
                        },
                      })
                    }
                    className="h-9 w-9 shrink-0 text-muted-foreground hover:text-destructive"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        <div>
          {detailQuery.data ? (
            <ChatPanel session={detailQuery.data} />
          ) : (
            <EmptyState
              icon={MessagesSquare}
              title="Select or start a chat"
              description="Start a grounded study chat session from your processed PDFs."
              action={<Button onClick={handleNewChat}>Start new chat</Button>}
            />
          )}
        </div>
      </div>
    </div>
  );
}

export default ChatPage;
