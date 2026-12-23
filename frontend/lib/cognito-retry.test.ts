// A refused renewal ends at once; a renewal that could not reach Cognito is still asked again. The real library, a faked fetch.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
import { stopAtRefusal } from "./cognito-retry.ts";

const lib = createRequire(import.meta.url)("amazon-cognito-identity-js");
const jwt = (life: number) => ["{}", JSON.stringify({ exp: Math.floor(Date.now() / 1000) + life, iat: 0 }), "s"].map((x) => Buffer.from(x).toString("base64url")).join(".");

/** Renews a saved session that has run out, with every call answered by `answer`. */
async function renew(answer: () => Promise<unknown>, limitMs?: number) {
  let calls = 0;
  const kept: Record<string, string> = {};
  const Storage = { setItem: (k: string, v: string) => (kept[k] = v), getItem: (k: string) => kept[k] ?? null, removeItem: (k: string) => delete kept[k], clear() {} };
  const pool = new lib.CognitoUserPool({ UserPoolId: "ap-southeast-1_abc", ClientId: "c", Storage });
  stopAtRefusal(pool.client, limitMs);
  const key = "CognitoIdentityServiceProvider.c";
  kept[`${key}.LastAuthUser`] = "u";
  kept[`${key}.u.idToken`] = jwt(-600);
  kept[`${key}.u.accessToken`] = jwt(-600);
  kept[`${key}.u.refreshToken`] = "r";
  const real = globalThis.fetch;
  globalThis.fetch = (async () => (calls++, answer())) as typeof fetch;
  try {
    const err = await new Promise<{ code: string }>((done) => pool.getCurrentUser().getSession(done));
    return { code: err.code, calls, saved: `${key}.u.refreshToken` in kept };
  } finally {
    globalThis.fetch = real;
  }
}

test("a refusal is not asked again", async () => {
  const refused = async () => ({ ok: false, status: 400, headers: { get: () => null }, json: async () => ({ __type: "NotAuthorizedException", message: "Refresh Token has expired" }) });
  assert.deepEqual(await renew(refused), { code: "NotAuthorizedException", calls: 1, saved: false });
});

test("no connection is asked again, and the session is kept", async () => {
  const offline = async () => {
    throw new TypeError("Failed to fetch");
  };
  const { code, calls, saved } = await renew(offline);
  assert.equal(code, "NetworkError");
  assert.ok(calls > 1, `${calls} calls`);
  assert.equal(saved, true);
});

test("a call Cognito never answers is given up, once, and the session is kept", async () => {
  const hung = () => new Promise<never>(() => {});
  assert.deepEqual(await renew(hung, 20), { code: "NetworkError", calls: 1, saved: true });
});

test("an answer that comes after the call was given up changes nothing", async () => {
  let done = 0;
  const client = {
    request: (_o: string, _p: unknown, callback: (err: null) => void) => void setTimeout(() => callback(null), 30),
  };
  stopAtRefusal(client, 5);
  client.request("x", {}, () => (done += 1));
  await new Promise((r) => setTimeout(r, 50));
  assert.equal(done, 1);
});
