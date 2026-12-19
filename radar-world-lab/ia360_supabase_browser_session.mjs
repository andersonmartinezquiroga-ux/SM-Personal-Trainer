/* Adapter for an EXISTING Supabase JS auth client. No sign-in UI, no secret
 * key, no localStorage access and no new account creation.
 */
export function accessTokenFromSupabaseClient(supabase) {
  if (!supabase?.auth || typeof supabase.auth.getSession !== "function") {
    throw new Error("supabase_auth_not_connected");
  }
  return async () => {
    const { data, error } = await supabase.auth.getSession();
    if (error) throw new Error("session_provider_unavailable");
    return data?.session?.access_token ?? null;
  };
}
