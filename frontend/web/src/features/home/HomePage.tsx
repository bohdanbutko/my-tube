import { Button } from "@/components/ui/button";

export function HomePage() {
  return (
    <main className="mx-auto flex min-h-svh max-w-2xl flex-col items-start justify-center gap-4 p-8">
      <h1 className="text-3xl font-semibold">my-tube</h1>
      <p className="text-muted-foreground">
        A simplified YouTube clone, built as microservices.
      </p>
      <Button>Get started</Button>
    </main>
  );
}
