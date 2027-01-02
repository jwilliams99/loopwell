import { useState, useEffect } from "react";
import { transition, type Read } from "./report";
import { type Call, problem } from "./client";
export function useRead<T>(
  call: Call,
  action: string,
  params?: number | { config: Record<string, string> },
) {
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
    call<T>(
      action,
      typeof params === "number" ? { account: params } : (params ?? {}),
    )
      .then((value) => send({ id, type: "received", value }))
      .catch((e) => send({ id, type: "failed", error: problem(e) }));
  }, [id, call, action, params]);
  return { state, refresh: () => send({ id, type: "refresh" }) };
}
