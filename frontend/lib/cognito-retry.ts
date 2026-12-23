// amazon-cognito-identity-js asks Cognito to renew a session up to six times whatever the answer, for some seven
// seconds. Its retry stops at an error marked nonRetryable, so a refusal gets the mark; no connection does not.

import { sessionOver } from "./shell-ui.ts";

type Answered = (err: { code?: string; message?: string; nonRetryable?: boolean } | null, data?: unknown) => void;
type Client = { request: (operation: string, params: unknown, callback: Answered) => void };

/** client: the user pool's own, which the library's types do not list. */
export function stopAtRefusal(client: unknown): void {
  const c = client as Client;
  const ask = c.request.bind(c);
  c.request = (operation, params, callback) =>
    ask(operation, params, (err, data) => {
      if (err && sessionOver(err)) err.nonRetryable = true;
      callback(err, data);
    });
}
