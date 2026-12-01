import { useQuery } from "@tanstack/react-query";
import { supabase } from "@/lib/supabase";

export type SupabaseStatus = "not_configured" | "checking" | "ok" | "error";

/** Pings the Supabase Auth health endpoint: no data access, only "is the project reachable with our key". */
export function useSupabaseStatus(): { status: SupabaseStatus; refetch: () => void } {
  const query = useQuery({
    queryKey: ["supabase-health"],
    enabled: supabase !== null,
    retry: false,
    queryFn: async () => {
      const url = import.meta.env.VITE_SUPABASE_URL;
      const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? "";
      const res = await fetch(`${url}/auth/v1/health`, { headers: { apikey: key } });
      if (!res.ok) throw new Error(`Supabase health check failed: ${res.status}`);
      return true;
    },
  });

  let status: SupabaseStatus;
  if (supabase === null) status = "not_configured";
  else if (query.isFetching || query.isPending) status = "checking";
  else if (query.isSuccess) status = "ok";
  else status = "error";

  return { status, refetch: () => void query.refetch() };
}
