import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { uk } from "@/i18n/uk";

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-start justify-center gap-4 px-4">
      <h1 className="text-2xl font-semibold">{uk.notFound.title}</h1>
      <Button asChild>
        <Link to="/">{uk.notFound.backHome}</Link>
      </Button>
    </main>
  );
}
