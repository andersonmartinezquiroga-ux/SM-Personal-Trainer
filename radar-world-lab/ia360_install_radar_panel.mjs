/* Host integration for the existing IA 360 page.
 * Only activate after host verifies same user Supabase Auth, private HTTPS
 * gateway, and an owner-bound receipt store. No public or anonymous fallback.
 */
import { mountIa360RadarPanel } from "./ia360_radar_panel.mjs";
import { accessTokenFromSupabaseClient } from "./ia360_supabase_browser_session.mjs";

export function installRadarIntoIa360({
  document, supabase, gatewayOrigin, verifiedPrivateHost,
  verifiedUiAuthMatch, verifiedOwnerMatch, fetchImpl
}) {
  if (verifiedPrivateHost !== true || verifiedUiAuthMatch !== true ||
      verifiedOwnerMatch !== true) {
    throw new Error("ia360_private_integration_not_verified");
  }
  const host = document?.getElementById?.("ia360-radar-private-panel");
  if (!host) throw new Error("ia360_radar_panel_mount_missing");
  // Session provider comes from the existing UI's authenticated Supabase
  // client, not from arbitrary window globals, URL parameters or localStorage.
  const getAccessToken = accessTokenFromSupabaseClient(supabase);
  // A browser-level Supabase session is not proof that the private host,
  // gateway, or lab owner match. All three host gates remain mandatory.
  const recoveryStore = {
    // Never persist a cross-user task ID to browser storage. A receipt ID
    // remains in memory only; user can enter it manually after a full reload.
    last: null,
    save(id) { this.last = id; },
    load() { return this.last; }
  };
  return mountIa360RadarPanel({
    container: host, gatewayOrigin, getAccessToken, recoveryStore, fetchImpl
  });
}
