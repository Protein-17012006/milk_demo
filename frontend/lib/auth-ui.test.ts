// What log in and register say, and the four rules of a new password.
import assert from "node:assert/strict";
import { test } from "node:test";
import { SYMBOLS, authErrorText, authProblem, endsSignIn, groupSecret, passwordRules, wrongCode, type AuthStep } from "./auth-ui.ts";

const STEPS: AuthStep[] = ["login", "code", "setup", "sign-up", "email-code", "forgot", "reset"];
const ELSE = "Something went wrong. Try again.";
const SLOW = "Too many tries. Wait a few minutes, then try again.";
const PASSWORD = "The password needs at least 8 characters, upper and lower case letters, a number and a symbol.";

const says = (code: string, steps: AuthStep[], text: string, message?: string) => {
  for (const step of steps) assert.equal(authErrorText(code, step, message), text, `${code} at ${step}`);
};

test("a refused log in", () => {
  says("NotAuthorizedException", ["login"], "Wrong email or password.", "Incorrect username or password.");
  says("UserNotFoundException", ["login"], "Wrong email or password.", "User does not exist.");
  says("NotAuthorizedException", ["login"], "This account is switched off. Ask an administrator.", "User is disabled.");
  says("NotAuthorizedException", STEPS, SLOW, "Password attempts exceeded");
});

test("a sign-in that ran out, and a code already used up", () => {
  says("NotAuthorizedException", ["code", "setup"], "That took too long. Log in again.", "Invalid session for the user, session is expired.");
  says("NotAuthorizedException", ["email-code"], "This email is already confirmed. Log in.", "User cannot be confirmed. Current status is CONFIRMED");
  says("InvalidParameterException", ["email-code"], "This email is already confirmed. Log in.", "User is already confirmed.");
  assert.deepEqual(STEPS.filter((s) => endsSignIn("NotAuthorizedException", s)), ["code", "setup"]);
  assert.equal(endsSignIn("CodeMismatchException", "code"), false);
});

test("codes", () => {
  says("CodeMismatchException", ["code", "setup"], "That code did not match. Try the next one.");
  says("EnableSoftwareTokenMFAException", ["code", "setup"], "That code did not match. Try the next one.", "Code mismatch");
  says("CodeMismatchException", ["email-code", "reset"], "That code did not match. Check the newest email.");
  says("ExpiredCodeException", ["code", "setup"], "That code was used already. Wait for the next one.");
  says("ExpiredCodeException", ["email-code", "reset"], "That code is too old. Send a new one.");
  // only a wrong code is emptied: what else was typed stays
  for (const code of ["CodeMismatchException", "ExpiredCodeException", "EnableSoftwareTokenMFAException"]) assert.equal(wrongCode(code), true);
  for (const code of ["NetworkError", "InvalidPasswordException", "LimitExceededException", ""]) assert.equal(wrongCode(code), false);
});

test("an address, a password, a limit, no connection", () => {
  says("UsernameExistsException", ["sign-up"], "This email already has an account. Log in instead.");
  says("InvalidPasswordException", STEPS, PASSWORD, "Password did not conform with policy: Password must have symbol characters");
  says("InvalidParameterException", ["sign-up", "forgot"], "Check the email address.", "Invalid email address format.");
  // Cognito refuses a very short password as a bad parameter, and that is not about the email
  says("InvalidParameterException", ["sign-up", "reset"], PASSWORD, "Value at 'password' failed to satisfy constraint: Member must have length greater than or equal to 6");
  for (const code of ["LimitExceededException", "TooManyRequestsException", "TooManyFailedAttemptsException"]) says(code, STEPS, SLOW);
  says("CodeDeliveryFailureException", STEPS, "The code could not be sent. Check the email address.");
  says("NetworkError", STEPS, "No connection. Try again.", "Network error");
});

test("the forgot step has no password box, so it never talks about one", () => {
  says("InvalidParameterException", ["forgot"], "Check the email address.", "Cannot reset password for the user as there is no registered/verified email or phone_number");
  says("InvalidParameterException", ["setup"], PASSWORD, "Value at 'password' failed to satisfy constraint");
  says("InvalidParameterException", ["login", "code"], ELSE, "Value at 'password' failed to satisfy constraint");
});

test("a password only an administrator can reset", () => {
  const ask = "Ask an administrator to reset your password.";
  says("NotAuthorizedException", ["login"], ask, "Temporary password has expired and must be reset by an administrator.");
  says("NotAuthorizedException", ["forgot"], ask, "User password cannot be reset in the current state.");
});

test("anything else gets one plain sentence, never AWS's own words", () => {
  const raw = "arn:aws:lambda trigger exploded";
  for (const code of ["InternalErrorException", "UserLambdaValidationException", "", "constructor", "toString"]) says(code, STEPS, ELSE, raw);
  says("UserNotFoundException", ["code", "reset", "email-code"], ELSE, "User does not exist.");
});

test("a thrown thing of any shape ends in one of the sentences", () => {
  assert.equal(authProblem({ code: "NetworkError", message: "Network error" }, "login"), "No connection. Try again.");
  assert.equal(authProblem(new TypeError("x is not a function"), "login"), ELSE);
  assert.equal(authProblem(null, "code"), ELSE);
  assert.equal(authProblem("User is not confirmed.", "code"), ELSE);
});

const met = (password: string) => passwordRules(password).map((r) => r.ok);

test("the four rules of a password", () => {
  assert.deepEqual(passwordRules("").map((r) => r.text), ["At least 8 characters", "Upper and lower case letters", "A number", "A symbol"]);
  assert.deepEqual(met(""), [false, false, false, false]);
  assert.deepEqual(met("Aa1!aaaa"), [true, true, true, true]);
  assert.deepEqual(met("Aa1!aaa"), [false, true, true, true]);
  assert.deepEqual(met("Aa1ậaaaa"), [true, true, true, false]);
  assert.deepEqual(met("Ậậ١!aaaa"), [true, false, false, true]); // only ASCII letters and digits
});

test("the symbols are the user pool's own list", () => {
  assert.equal(SYMBOLS.length, 32);
  assert.equal(new Set(SYMBOLS).size, 32);
  for (const c of SYMBOLS) assert.equal(met(`Aa1aaaaa${c}`)[3], true, c);
  for (const c of [" ", "€", "£", "ậ"]) assert.equal(met(`Aa1aaaaa${c}`)[3], false, c);
});

test("the key of an authenticator, in groups of four", () => {
  assert.equal(groupSecret("ABCDEFGHIJ"), "ABCD EFGH IJ");
  assert.equal(groupSecret("ABCDEFGH"), "ABCD EFGH");
});
