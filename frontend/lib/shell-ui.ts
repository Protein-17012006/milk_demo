// What the frame around every signed-in page shows, and where sign-in leads.

/** Every account lands on the Dashboard: it answers "what is on the shelf now", the first thing a viewer asks. */
export const AFTER_SIGN_IN = "/dashboard";

export type ShellState = "loading" | "to-login" | "waiting" | "ready";

/**
 * loading: the saved session is still being read, so nobody is sent anywhere yet.
 * to-login: nobody is signed in; the pages have nothing to show.
 * waiting: signed in, but no administrator has approved the account yet.
 */
export function shellState(a: { isLoading: boolean; isAuthenticated: boolean; isApproved: boolean }): ShellState {
  if (a.isLoading) return "loading";
  if (!a.isAuthenticated) return "to-login";
  return a.isApproved ? "ready" : "waiting";
}

export type RoleName = "Administrator" | "Team" | "Viewer" | "Waiting for approval";

/** The account's groups in words; with several, the one that may do most wins. */
export function roleName(groups: string[]): RoleName {
  if (groups.includes("team_admin")) return "Administrator";
  if (groups.includes("field_team")) return "Team";
  return groups.includes("datagent") ? "Viewer" : "Waiting for approval";
}

/** Whether a failed renewal means the saved session is over. A server that could not be reached, or that failed, says
 * nothing about it: the person stays logged in and the next read asks again. */
export function sessionOver(err: { code?: string; message?: string } | null | undefined): boolean {
  if (["NotAuthorizedException", "UserNotFoundException", "PasswordResetRequiredException"].includes(err?.code ?? "")) return true;
  return /please authenticate|username is null/i.test(err?.message ?? ""); // amazon-cognito-identity-js: nothing saved to renew
}
