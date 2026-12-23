// One act of the log-in and sign-up steps: its busy button, its sentence when refused, and the wait before another code.

import { useCallback, useEffect, useState } from "react";
import { authProblem, errorParts, type AuthStep } from "@/lib/auth-ui";
import { readTurns } from "@/lib/read-turn";

/** failed: true when it has dealt with the refusal itself, so no sentence is shown here. */
type Failed = (code: string, err: unknown) => boolean | void;

export function useAct() {
  const [turns] = useState(readTurns);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  // An answer that comes after the person went elsewhere must change nothing.
  useEffect(() => () => void turns("act"), [turns]);

  const clear = useCallback(() => {
    turns("act");
    setBusy(false);
    setProblem(null);
  }, [turns]);

  const run = useCallback(
    async <T,>(step: AuthStep, ask: () => Promise<T>, then: (answer: T) => void, failed?: Failed) => {
      const latest = turns("act");
      setBusy(true);
      setProblem(null);
      try {
        const answer = await ask();
        if (latest()) then(answer);
      } catch (err) {
        if (latest() && failed?.(errorParts(err).code, err) !== true) setProblem(authProblem(err, step));
      } finally {
        if (latest()) setBusy(false);
      }
    },
    [turns],
  );

  return { busy, problem, setProblem, clear, run };
}

/** After a code was sent, the next one can be asked for 30 seconds later. */
export function useCooldown(justSent: boolean) {
  const [sends, setSends] = useState(justSent ? 1 : 0);
  const [over, setOver] = useState(0);
  useEffect(() => {
    if (!sends) return;
    const wait = setTimeout(() => setOver(sends), 30_000);
    return () => clearTimeout(wait);
  }, [sends]);
  return { cooling: sends > over, start: () => setSends((n) => n + 1) };
}
