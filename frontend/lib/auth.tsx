"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  AuthenticationDetails,
  CognitoIdToken,
  CognitoUser,
  CognitoUserAttribute,
  CognitoUserPool,
  CognitoUserSession,
} from "amazon-cognito-identity-js";
import { stopAtRefusal } from "./cognito-retry";
import { AWS_CONFIG } from "./config";
import { sessionOver } from "./shell-ui";

export type CognitoGroup = "team_admin" | "field_team" | "datagent";

export interface AuthUser {
  sub: string;
  email: string;
  groups: CognitoGroup[];
  approved: boolean;
}

export type SignInResult =
  | { status: "SIGNED_IN"; user: AuthUser }
  | { status: "NEW_PASSWORD_REQUIRED"; email: string }
  | { status: "TOTP_REQUIRED"; email: string }
  // MFA is required by the user pool but this user has no authenticator yet (Cognito MFA_SETUP).
  | { status: "MFA_SETUP_REQUIRED"; email: string; secretCode: string; otpauthUri: string };

const TOTP_ISSUER = "Project A";

/** The new password was accepted, and only the step after it failed. */
export const PASSWORD_SAVED = "PasswordSavedSetupFailed";

/** What a log-in or sign-up act was refused with. code is Cognito's name for it ("NetworkError" when it could not be
 * reached); lib/auth-ui.ts turns it into the sentence on the page, so AWS's own words never get there. */
export class AuthError extends Error {
  code: string;
  constructor(code: string, message = "") {
    super(message);
    this.name = "AuthError";
    this.code = code;
  }
}

/** The library's errors are plain objects or errors; its name for them is in `code`. */
function refusal(err: unknown): AuthError {
  const e = (err ?? {}) as { code?: string; name?: string; message?: string };
  return new AuthError(e.code ?? e.name ?? "", e.message ?? "");
}

/** The sign-in that a code or a new password belonged to is gone. */
const gone = () => new AuthError("NotAuthorizedException", "No sign-in is waiting");

/** otpauth:// URI that authenticator apps read from a QR code (Key URI Format). */
export function buildOtpauthUri(email: string, secretCode: string): string {
  const label = `${encodeURIComponent(TOTP_ISSUER)}:${encodeURIComponent(email)}`;
  return `otpauth://totp/${label}?secret=${secretCode}&issuer=${encodeURIComponent(TOTP_ISSUER)}`;
}

interface AuthContextValue {
  user: AuthUser | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isApproved: boolean;
  hasGroup: (...allowed: CognitoGroup[]) => boolean;
  getIdToken: (forceRefresh?: boolean) => Promise<string | null>;
  signIn: (email: string, password: string) => Promise<SignInResult>;
  completeNewPassword: (newPassword: string) => Promise<SignInResult>;
  submitTotpCode: (code: string) => Promise<SignInResult>;
  verifyTotpSetup: (code: string) => Promise<SignInResult>;
  signUp: (email: string, password: string) => Promise<{ userConfirmed: boolean }>;
  confirmSignUp: (email: string, code: string) => Promise<void>;
  resendConfirmationCode: (email: string) => Promise<void>;
  forgotPassword: (email: string) => Promise<void>;
  confirmForgotPassword: (
    email: string,
    code: string,
    newPassword: string
  ) => Promise<void>;
  signOut: () => void;
}

const VALID_GROUPS = new Set<CognitoGroup>([
  "team_admin",
  "field_team",
  "datagent",
]);

function getUserPool(): CognitoUserPool {
  const pool = new CognitoUserPool({
    UserPoolId: AWS_CONFIG.cognitoUserPoolId,
    ClientId: AWS_CONFIG.cognitoClientId,
  });
  stopAtRefusal((pool as unknown as { client: unknown }).client);
  return pool;
}

function extractUser(token: CognitoIdToken): AuthUser {
  const payload = token.decodePayload() as Record<string, unknown>;
  const rawGroups = payload["cognito:groups"];
  const list = Array.isArray(rawGroups)
    ? rawGroups.map(String)
    : typeof rawGroups === "string" && rawGroups
      ? rawGroups.split(",").map((g) => g.trim())
      : [];

  const groups = list.filter((g): g is CognitoGroup =>
    VALID_GROUPS.has(g as CognitoGroup)
  );

  return {
    sub: String(payload["sub"] ?? ""),
    email: String(payload["email"] ?? payload["cognito:username"] ?? ""),
    groups,
    approved: groups.length > 0,
  };
}

/** Who the saved token says is logged in, for when it has run out and could not be renewed to ask. */
function savedUser(account: CognitoUser): AuthUser | null {
  const key = `CognitoIdentityServiceProvider.${AWS_CONFIG.cognitoClientId}.${account.getUsername()}.idToken`;
  const token = window.localStorage.getItem(key);
  return token ? extractUser(new CognitoIdToken({ IdToken: token })) : null;
}

/** Asks Cognito for a new TOTP secret for a user in the MFA_SETUP challenge. */
function startTotpSetup(
  cognitoUser: CognitoUser,
  email: string,
  resolve: (result: SignInResult) => void,
  reject: (err: AuthError) => void
): void {
  cognitoUser.associateSoftwareToken({
    associateSecretCode: (secretCode) =>
      resolve({
        status: "MFA_SETUP_REQUIRED",
        email,
        secretCode,
        otpauthUri: buildOtpauthUri(email, secretCode),
      }),
    onFailure: (err) => {
      const why = refusal(err);
      // On the first step "not authorized" would read as a wrong password, which was just accepted.
      reject(why.code === "NotAuthorizedException" ? new AuthError("SetupFailed", why.message) : why);
    },
  });
}

/**
 * A renewal that Cognito answers after its account has logged out: the library has already written the tokens back
 * into this browser. Takes them out again, and names the account that is logged in now, if any, as the last one.
 */
function dropLateSession(late: CognitoUser, loggedInAs: string | null): void {
  if (late.getUsername() === loggedInAs) return; // the same person is back: the tokens are theirs
  late.signOut();
  if (loggedInAs) {
    window.localStorage.setItem(`CognitoIdentityServiceProvider.${AWS_CONFIG.cognitoClientId}.LastAuthUser`, loggedInAs);
  }
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const pendingChallengeUserRef = useRef<CognitoUser | null>(null);
  const pendingChallengeAttrsRef = useRef<Record<string, unknown>>({});
  const pendingChallengeEmailRef = useRef(""); // as typed: after SRP the library's own name is an id
  const attempts = useRef(0); // goes up with every signIn: an older one's late answer must not replace a newer one's
  const logins = useRef(0); // goes up with every log in and log out: what was asked before belongs to another session
  const loggedInAs = useRef<string | null>(null); // the library's name of the account

  const enter = useCallback((cognitoUser: CognitoUser, session: CognitoUserSession): AuthUser => {
    logins.current += 1;
    loggedInAs.current = cognitoUser.getUsername();
    pendingChallengeUserRef.current = null;
    const authUser = extractUser(session.getIdToken());
    setUser(authUser);
    return authUser;
  }, []);

  // Restore the saved Cognito session on opening
  useEffect(() => {
    let active = true;
    const settle = (found: AuthUser | null) => {
      if (!active) return;
      setUser(found);
      setIsLoading(false);
    };
    const nobody = () => queueMicrotask(() => settle(null)); // said after this pass of drawing, not during it
    try {
      const current = getUserPool().getCurrentUser();
      if (current) {
        current.getSession((err: Error | null, session: CognitoUserSession | null) => {
          // A server that could not be reached says nothing about the session: stay logged in, as the reads do.
          const found = err ? (sessionOver(err) ? null : savedUser(current)) : session?.isValid() ? extractUser(session.getIdToken()) : null;
          if (found && active) loggedInAs.current = current.getUsername();
          settle(found);
        });
      } else {
        nobody();
      }
    } catch {
      nobody();
    }
    return () => {
      active = false;
    };
  }, []);

  const getIdToken = useCallback(
    async (forceRefresh = false): Promise<string | null> => {
      const pool = getUserPool();
      const current = pool.getCurrentUser();
      if (!current) return null;

      const asked = logins.current;
      const tooLate = () => {
        if (asked === logins.current) return false;
        dropLateSession(current, loggedInAs.current);
        return true;
      };
      return new Promise<string | null>((resolve) => {
        current.getSession(
          (err: Error | null, session: CognitoUserSession | null) => {
            if (tooLate()) {
              resolve(null);
              return;
            }
            if (err || !session) {
              if (sessionOver(err)) setUser(null);
              resolve(null);
              return;
            }
            if (!forceRefresh && session.isValid()) {
              resolve(session.getIdToken().getJwtToken());
              return;
            }
            const refreshToken = session.getRefreshToken();
            current.refreshSession(
              refreshToken,
              (rErr: Error | null, refreshed: CognitoUserSession | null) => {
                if (tooLate()) {
                  resolve(null);
                  return;
                }
                if (rErr || !refreshed) {
                  if (sessionOver(rErr)) setUser(null);
                  resolve(null);
                  return;
                }
                setUser(extractUser(refreshed.getIdToken()));
                resolve(refreshed.getIdToken().getJwtToken());
              }
            );
          }
        );
      });
    },
    []
  );

  const signIn = useCallback(
    async (email: string, password: string): Promise<SignInResult> => {
      const normalized = email.trim().toLowerCase();
      const pool = getUserPool();
      const cognitoUser = new CognitoUser({ Username: normalized, Pool: pool });
      const authDetails = new AuthenticationDetails({
        Username: normalized,
        Password: password,
      });

      const attempt = ++attempts.current;
      /** Holds the sign-in that the next step will answer. */
      const hold = () => {
        if (attempt !== attempts.current) return;
        pendingChallengeUserRef.current = cognitoUser;
        pendingChallengeEmailRef.current = normalized;
      };

      return new Promise<SignInResult>((resolve, reject) => {
        cognitoUser.authenticateUser(authDetails, {
          onSuccess: (session) => {
            resolve({ status: "SIGNED_IN", user: enter(cognitoUser, session) });
          },
          onFailure: (err) => reject(refusal(err)),
          newPasswordRequired: (userAttributes) => {
            hold();
            const cleaned = { ...(userAttributes as Record<string, unknown>) };
            delete cleaned.email_verified;
            delete cleaned.email;
            if (attempt === attempts.current) pendingChallengeAttrsRef.current = cleaned;
            resolve({ status: "NEW_PASSWORD_REQUIRED", email: normalized });
          },
          totpRequired: () => {
            hold();
            resolve({ status: "TOTP_REQUIRED", email: normalized });
          },
          mfaSetup: () => {
            hold();
            startTotpSetup(cognitoUser, normalized, resolve, reject);
          },
        });
      });
    },
    [enter]
  );

  const completeNewPassword = useCallback(
    async (newPassword: string): Promise<SignInResult> => {
      const cognitoUser = pendingChallengeUserRef.current;
      if (!cognitoUser) {
        throw gone();
      }
      const email = pendingChallengeEmailRef.current;
      return new Promise<SignInResult>((resolve, reject) => {
        cognitoUser.completeNewPasswordChallenge(
          newPassword,
          pendingChallengeAttrsRef.current,
          {
            onSuccess: (session) => {
              resolve({ status: "SIGNED_IN", user: enter(cognitoUser, session) });
            },
            onFailure: (err) => reject(refusal(err)),
            totpRequired: () => {
              resolve({ status: "TOTP_REQUIRED", email });
            },
            mfaSetup: () => {
              startTotpSetup(cognitoUser, email, resolve, (why) => reject(new AuthError(PASSWORD_SAVED, why.message)));
            },
          }
        );
      });
    },
    [enter]
  );

  /** Confirms the first code from a newly added authenticator; signs the user in. */
  const verifyTotpSetup = useCallback(async (code: string): Promise<SignInResult> => {
    const cognitoUser = pendingChallengeUserRef.current;
    if (!cognitoUser) {
      throw gone();
    }
    return new Promise<SignInResult>((resolve, reject) => {
      cognitoUser.verifySoftwareToken(code.trim(), "Authenticator app", {
        onSuccess: (session) => {
          const authUser = enter(cognitoUser, session);
          // Make TOTP the user's preferred MFA; the pool already requires MFA, so a failure here is harmless.
          cognitoUser.setUserMfaPreference(
            null,
            { PreferredMfa: true, Enabled: true },
            () => resolve({ status: "SIGNED_IN", user: authUser })
          );
        },
        onFailure: (err) => reject(refusal(err)),
      });
    });
  }, [enter]);

  const submitTotpCode = useCallback(async (code: string): Promise<SignInResult> => {
    const cognitoUser = pendingChallengeUserRef.current;
    if (!cognitoUser) {
      throw gone();
    }
    return new Promise<SignInResult>((resolve, reject) => {
      cognitoUser.sendMFACode(
        code.trim(),
        {
          onSuccess: (session) => {
            resolve({ status: "SIGNED_IN", user: enter(cognitoUser, session) });
          },
          onFailure: (err) => reject(refusal(err)),
        },
        "SOFTWARE_TOKEN_MFA"
      );
    });
  }, [enter]);

  const signUp = useCallback(
    async (
      email: string,
      password: string
    ): Promise<{ userConfirmed: boolean }> => {
      const normalized = email.trim().toLowerCase();
      const pool = getUserPool();
      const attrs = [
        new CognitoUserAttribute({ Name: "email", Value: normalized }),
      ];

      return new Promise((resolve, reject) => {
        pool.signUp(normalized, password, attrs, [], (err, result) => {
          if (err || !result) {
            reject(refusal(err));
            return;
          }
          resolve({ userConfirmed: Boolean(result.userConfirmed) });
        });
      });
    },
    []
  );

  const confirmSignUp = useCallback(
    async (email: string, code: string): Promise<void> => {
      const pool = getUserPool();
      const cognitoUser = new CognitoUser({
        Username: email.trim().toLowerCase(),
        Pool: pool,
      });
      return new Promise((resolve, reject) => {
        cognitoUser.confirmRegistration(code.trim(), true, (err) => {
          if (err) {
            reject(refusal(err));
            return;
          }
          resolve();
        });
      });
    },
    []
  );

  const resendConfirmationCode = useCallback(
    async (email: string): Promise<void> => {
      const pool = getUserPool();
      const cognitoUser = new CognitoUser({
        Username: email.trim().toLowerCase(),
        Pool: pool,
      });
      return new Promise((resolve, reject) => {
        cognitoUser.resendConfirmationCode((err) => {
          if (err) {
            reject(refusal(err));
            return;
          }
          resolve();
        });
      });
    },
    []
  );

  const forgotPassword = useCallback(async (email: string): Promise<void> => {
    const pool = getUserPool();
    const cognitoUser = new CognitoUser({
      Username: email.trim().toLowerCase(),
      Pool: pool,
    });
    return new Promise((resolve, reject) => {
      cognitoUser.forgotPassword({
        onSuccess: () => resolve(),
        onFailure: (err) => reject(refusal(err)),
      });
    });
  }, []);

  const confirmForgotPassword = useCallback(
    async (email: string, code: string, newPassword: string): Promise<void> => {
      const pool = getUserPool();
      const cognitoUser = new CognitoUser({
        Username: email.trim().toLowerCase(),
        Pool: pool,
      });
      return new Promise((resolve, reject) => {
        cognitoUser.confirmPassword(code.trim(), newPassword, {
          onSuccess: () => resolve(),
          onFailure: (err) => reject(refusal(err)),
        });
      });
    },
    []
  );

  const signOut = useCallback(() => {
    const pool = getUserPool();
    const current = pool.getCurrentUser();
    current?.signOut();
    logins.current += 1;
    loggedInAs.current = null;
    pendingChallengeUserRef.current = null;
    setUser(null);
  }, []);

  const hasGroup = useCallback(
    (...allowed: CognitoGroup[]) => {
      if (!user) return false;
      return allowed.some((g) => user.groups.includes(g));
    },
    [user]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: Boolean(user),
      isApproved: Boolean(user?.approved),
      hasGroup,
      getIdToken,
      signIn,
      completeNewPassword,
      submitTotpCode,
      verifyTotpSetup,
      signUp,
      confirmSignUp,
      resendConfirmationCode,
      forgotPassword,
      confirmForgotPassword,
      signOut,
    }),
    [
      user,
      isLoading,
      hasGroup,
      getIdToken,
      signIn,
      completeNewPassword,
      submitTotpCode,
      verifyTotpSetup,
      signUp,
      confirmSignUp,
      resendConfirmationCode,
      forgotPassword,
      confirmForgotPassword,
      signOut,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return ctx;
}
