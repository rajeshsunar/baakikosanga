/**
 * Public Supabase settings. The publishable (formerly "anon") key is designed
 * to be public — data is protected by Row Level Security, not by hiding this
 * key. Secret / service-role keys must never appear anywhere in the frontend.
 *
 * Each variable is written out in full so Next.js can inline it at build time.
 */
export const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const SUPABASE_ANON_KEY =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "";

export const isSupabaseConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
