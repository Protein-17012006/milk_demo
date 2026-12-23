// What log in and register say when something is refused, and the rules of a new password. AWS's own words never
// reach the page: only the error's name, and here and there one word of its message, pick a sentence.

/** login: email and password. code and setup: a sign-in waiting for the app's code (setup also: the temporary
 * password). The others are named after their step. */
export type AuthStep = "login" | "code" | "setup" | "sign-up" | "email-code" | "forgot" | "reset";

const TOO_MANY = "Too many tries. Wait a few minutes, then try again.";
const WEAK = "The password needs at least 8 characters, upper and lower case letters, a number and a symbol.";
const CONFIRMED = "This email is already confirmed. Log in.";
const ASK_RESET = "Ask an administrator to reset your password.";
const OTHER = "Something went wrong. Try again.";

/** A sign-in that Cognito no longer knows: only the first step can go on from there. */
export const endsSignIn = (code: string, step: AuthStep): boolean =>
  code === "NotAuthorizedException" && (step === "code" || step === "setup");

/** The code that was typed is of no more use, so its box is emptied; everything else stays. */
export const wrongCode = (code: string): boolean =>
  ["CodeMismatchException", "ExpiredCodeException", "EnableSoftwareTokenMFAException"].includes(code);

export function authErrorText(code: string, step: AuthStep, message = ""): string {
  const appCode = step === "code" || step === "setup";
  switch (code) {
    case "NotAuthorizedException":
      if (/attempts exceeded/i.test(message)) return TOO_MANY;
      if (endsSignIn(code, step)) return "That took too long. Log in again.";
      if (step === "email-code") return CONFIRMED;
      if (step === "forgot") return ASK_RESET; // Cognito resets no password for this account
      if (step !== "login") return OTHER;
      if (/temporary password/i.test(message)) return ASK_RESET; // it ran out
      return /disabled/i.test(message) ? "This account is switched off. Ask an administrator." : "Wrong email or password.";
    case "UserNotFoundException":
      return step === "login" ? "Wrong email or password." : OTHER;
    case "CodeMismatchException":
    case "EnableSoftwareTokenMFAException":
      return appCode ? "That code did not match. Try the next one." : "That code did not match. Check the newest email.";
    case "ExpiredCodeException":
      return appCode ? "That code was used already. Wait for the next one." : "That code is too old. Send a new one.";
    case "UsernameExistsException":
      return "This email already has an account. Log in instead.";
    case "InvalidPasswordException":
      return WEAK;
    case "InvalidParameterException":
      if (step === "email-code") return /already confirmed/i.test(message) ? CONFIRMED : OTHER;
      // Only where a new password is typed: the forgot step's message can say "password" about the address.
      if (/password/i.test(message) && ["sign-up", "reset", "setup"].includes(step)) return WEAK;
      return step === "sign-up" || step === "forgot" ? "Check the email address." : OTHER;
    case "LimitExceededException":
    case "TooManyRequestsException":
    case "TooManyFailedAttemptsException":
      return TOO_MANY;
    case "CodeDeliveryFailureException":
      return "The code could not be sent. Check the email address.";
    case "NetworkError":
      return "No connection. Try again.";
    default:
      return OTHER;
  }
}

/** The error's name and message, whatever was thrown. */
export function errorParts(err: unknown): { code: string; message: string } {
  const e = (typeof err === "object" && err ? err : {}) as { code?: unknown; message?: unknown };
  return { code: typeof e.code === "string" ? e.code : "", message: typeof e.message === "string" ? e.message : "" };
}

export function authProblem(err: unknown, step: AuthStep): string {
  const { code, message } = errorParts(err);
  return authErrorText(code, step, message);
}

/** The symbols the user pool counts, from AWS's guide "Adding user pool password requirements" (read 23/12/2026). */
export const SYMBOLS = "^$*.[]{}()?\"!@#%&/\\,><':;|_~`=+-";

/** To guide the typing only: Cognito decides. Letters and digits are counted as ASCII (not tried with others). */
export function passwordRules(password: string): { text: string; ok: boolean }[] {
  return [
    { text: "At least 8 characters", ok: password.length >= 8 },
    { text: "Upper and lower case letters", ok: /[a-z]/.test(password) && /[A-Z]/.test(password) },
    { text: "A number", ok: /[0-9]/.test(password) },
    { text: "A symbol", ok: [...password].some((c) => SYMBOLS.includes(c)) },
  ];
}

/** A key shown in groups of four, so it can be typed by hand. */
export const groupSecret = (secret: string): string => secret.replace(/(.{4})/g, "$1 ").trim();
