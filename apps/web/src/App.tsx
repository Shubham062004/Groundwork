import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function App() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-content items-center justify-between px-4 py-3">
          <span className="text-lg font-semibold tracking-tight">Groundwork</span>
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto max-w-content px-4 py-10">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Badge variant="evidence">Evidence you can see</Badge>
            </div>
            <CardTitle>Groundwork Web Scaffold</CardTitle>
            <CardDescription>
              Design tokens, typography, accessible UI primitives, and theme switching ready.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className="evidence-prose rounded-control border border-evidence-border bg-evidence-bg p-4 text-sm text-evidence-foreground">
              Source excerpts appear in Source Serif 4 with dedicated amber evidence styling.
            </p>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}

export default App;
