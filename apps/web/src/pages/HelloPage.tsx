import { roundForDisplay } from "@meal-prep/engine";
import { Button } from "@/components/ui/button";
import { uk } from "@/i18n/uk";
import { useSupabaseStatus, type SupabaseStatus } from "@/lib/supabase-health";
import { cn } from "@/lib/utils";

const t = uk.hello;

const statusText: Record<SupabaseStatus, string> = {
  not_configured: t.supabaseNotConfigured,
  checking: t.supabaseChecking,
  ok: t.supabaseOk,
  error: t.supabaseError,
};

const statusDot: Record<SupabaseStatus, string> = {
  not_configured: "bg-muted-foreground",
  checking: "bg-amber-500",
  ok: "bg-emerald-500",
  error: "bg-destructive",
};

export function HelloPage() {
  const { status, refetch } = useSupabaseStatus();

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-6 px-4 py-10">
      <span className="self-start rounded-full bg-secondary px-3 py-1 text-xs text-muted-foreground">
        {t.awaitingDesign}
      </span>
      <header className="flex flex-col gap-2">
        <h1 className="text-3xl font-semibold tracking-tight">{t.title}</h1>
        <p className="text-muted-foreground">{t.subtitle}</p>
      </header>

      <ul className="flex flex-col gap-3 rounded-xl border p-4 text-sm">
        <li className="flex items-center gap-2">
          <span className="size-2 shrink-0 rounded-full bg-emerald-500" />
          <span className="font-medium">{t.engineLabel}:</span>
          <span>{t.engineOk(roundForDisplay(452.6, "kcal"))}</span>
        </li>
        <li className="flex items-center gap-2">
          <span className={cn("size-2 shrink-0 rounded-full", statusDot[status])} />
          <span className="font-medium">{t.supabaseLabel}:</span>
          <span data-testid="supabase-status">{statusText[status]}</span>
        </li>
      </ul>

      {status === "error" && (
        <Button variant="outline" onClick={refetch}>
          {t.retry}
        </Button>
      )}
    </main>
  );
}
