// amazon-cognito-identity-js asks Cognito to renew a session up to six times whatever the answer, for some seven
// seconds. Its retry stops at an error marked nonRetryable, so a refusal gets the mark; no connection does not.
// Nor has it a time limit, so a connection that hangs would hold a page or a button for minutes: one is set here.

import { sessionOver } from "./shell-ui.ts";

type Answered = (err: { code?: string; message?: string; nonRetryable?: boolean } | null, data?: unknown) => void;
type Client = { request: (operation: string, params: unknown, callback: Answered) => void };

/** client: the user pool's own, which the library's types do not list. A call not answered within `limitMs` counts as
 * no connection and is not asked again; what it says later is dropped, so the library writes nothing for it. */
export function stopAtRefusal(client: unknown, limitMs = 10_000): void {
  const c = client as Client;
  const ask = c.request.bind(c);
  c.request = (operation, params, callback) => {
    let given = false;
    const wait = setTimeout(() => {
      given = true;
      callback({ code: "NetworkError", message: "No answer from Cognito", nonRetryable: true });
    }, limitMs);
    ask(operation, params, (err, data) => {
      if (given) return;
      clearTimeout(wait);
      if (err && sessionOver(err)) err.nonRetryable = true;
      callback(err, data);
    });
  };
}
