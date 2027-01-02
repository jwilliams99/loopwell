import { useState, useEffect } from "react";
import { transition, type Read } from "./report";
import { type Call, problem } from "./client";
export function useRead<T>(call: Call, action: string, account?: number) {
  const [state, set] = useState<Read<T>>({ phase: "loading", id: 0 });
  const id = state.id;
  function send(event: Parameters<typeof transition<T>>[1]) {
    set((old) => {
      const next = transition(old, event);
      if (next.rejected) console.debug("Ignored read", next.rejected.reason);
      return next.state;
    });
  }
  useEffect(() => {
    call<T>(action, account === undefined ? {} : { account })
      .then((value) => send({ id, type: "received", value }))
      .catch((e) => send({ id, type: "failed", error: problem(e) }));
  }, [id, call, action, account]);
  return { state, refresh: () => send({ id, type: "refresh" }) };
}
