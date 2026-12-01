import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL;
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;

/**
 * Browser Supabase client. Uses only the public (publishable/anon) key — safe to ship to the client,
 * access is enforced by RLS. `null` when env vars are not configured (e.g. fresh clone).
 */
export const supabase: SupabaseClient | null = url && key ? createClient(url, key) : null;
