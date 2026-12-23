// The saved session: the wait for it, late answers, other tabs. The real library, a faked fetch.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
import { stopAtRefusal } from "./cognito-retry.ts";
import { dropLateSession, otherTab, sameUser, waitFor } from "./session.ts";

const lib = createRequire(import.meta.url)("amazon-cognito-identity-js");
const jwt = (life: number) => ["{}", JSON.stringify({ exp: Math.floor(Date.now() / 1000) + life, iat: 0 }), "s"].map((x) => Buffer.from(x).toString("base64url")).join(".");
const KEY = "CognitoIdentityServiceProvider.c";
const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));
const response = (status: number, body: object) => ({ ok: status === 200, status, headers: { get: () => null }, json: async () => body });

/** A browser where anna's session has run out, and a renewal that is answered only when the test says. */
function browser() {
  const kept: Record<string, string> = {};
  const Storage = { setItem: (k: string, v: string) => (kept[k] = v), getItem: (k: string) => kept[k] ?? null, removeItem: (k: string) => delete kept[k], clear() {} };
  const pool = new lib.CognitoUserPool({ UserPoolId: "ap-southeast-1_abc", ClientId: "c", Storage });
  stopAtRefusal(pool.client); // as the app does: a refusal is answered once
  kept[`${KEY}.LastAuthUser`] = "anna";
  kept[`${KEY}.anna.idToken`] = jwt(-600);
  kept[`${KEY}.anna.accessToken`] = jwt(-600);
  kept[`${KEY}.anna.refreshToken`] = "r";
  const logIn = (name: string) => {
    const user = new lib.CognitoUser({ Username: name, Pool: pool, Storage });
    user.signInUserSession = new lib.CognitoUserSession({
      IdToken: new lib.CognitoIdToken({ IdToken: jwt(600) }),
      AccessToken: new lib.CognitoAccessToken({ AccessToken: jwt(600) }),
      RefreshToken: new lib.CognitoRefreshToken({ RefreshToken: `${name}-refresh` }),
    });
    user.cacheTokens();
    return user;
  };
  return { kept, pool, logIn };
}

/** Starts renewing anna's session, does `meanwhile`, then lets Cognito answer. */
async function lateRenewal(status: number, body: object, meanwhile: (at: ReturnType<typeof browser>) => unknown) {
  const at = browser();
  const real = globalThis.fetch;
  let answer = () => {};
  globalThis.fetch = (() => new Promise((done) => (answer = () => done(response(status, body) as Response)))) as typeof fetch;
  try {
    const late = at.pool.getCurrentUser();
    let slow = 0;
    const got = new Promise<{ code?: string } | null>((done) => {
      waitFor<{ code?: string } | null>((tell) => late.getSession(tell), 5, () => (slow += 1), done);
    });
    await pause(20);
    assert.equal(slow, 1, "told that no answer has come");
    const held = meanwhile(at) as Parameters<typeof dropLateSession>[1];
    answer();
    const err = await got;
    return { ...at, late, held, err };
  } finally {
    globalThis.fetch = real;
  }
}

const RENEWED = { AuthenticationResult: { IdToken: jwt(3600), AccessToken: jwt(3600) } };
const REFUSED = { __type: "NotAuthorizedException", message: "Refresh Token has expired" };

test("a quick answer is never called slow", async () => {
  let slow = 0;
  let got = "";
  waitFor<string>((tell) => tell("yes"), 5, () => (slow += 1), (a) => (got = a));
  await pause(20);
  assert.deepEqual([slow, got], [0, "yes"]);
});

test("a late renewal after another account logged in leaves that account's session", async () => {
  for (const [status, body] of [[200, RENEWED], [400, REFUSED]] as const) {
    const { kept, late, held } = await lateRenewal(status, body, (at) => at.logIn("bao"));
    dropLateSession(late, held);
    assert.equal(kept[`${KEY}.LastAuthUser`], "bao");
    assert.equal(kept[`${KEY}.bao.refreshToken`], "bao-refresh");
    assert.equal(`${KEY}.anna.refreshToken` in kept, false);
  }
});

test("a late refusal does not take out the tokens of the same person's new log in", async () => {
  const { kept, late, held } = await lateRenewal(400, REFUSED, (at) => at.logIn("anna"));
  dropLateSession(late, held);
  assert.equal(kept[`${KEY}.LastAuthUser`], "anna");
  assert.equal(kept[`${KEY}.anna.refreshToken`], "anna-refresh");
});

test("a late renewal after logging out leaves nothing", async () => {
  const { kept, late } = await lateRenewal(200, RENEWED, (at) => at.pool.getCurrentUser().signOut());
  dropLateSession(late, null);
  assert.deepEqual(Object.keys(kept).filter((k) => k.includes("Token") || k.endsWith("LastAuthUser")), []);
});

test("what another tab did to the session", () => {
  assert.equal(otherTab("anna", "anna"), "same");
  assert.equal(otherTab("anna", null), "gone");
  assert.equal(otherTab(null, null), "gone"); // a renewal may still be on its way
  assert.equal(otherTab("anna", "bao"), "changed");
  assert.equal(otherTab(null, "bao"), "same"); // nothing of anyone's is on show
});

test("the same user again is not a change", () => {
  const anna = { sub: "1", email: "a@example.com", groups: ["team_admin"] };
  assert.equal(sameUser(anna, { ...anna, groups: ["team_admin"] }), true);
  assert.equal(sameUser(anna, { ...anna, groups: [] }), false);
  assert.equal(sameUser(anna, { ...anna, email: "b@example.com" }), false);
  assert.equal(sameUser(null, anna), false);
});
