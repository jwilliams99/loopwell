import { useLayoutEffect } from "react";
import { api, RequestError } from "./client";
export type Reason = true | "offline";
export function reason(error: unknown): Reason {
  return error instanceof RequestError && error.status === 401
    ? true
    : "offline";
}
// Authenticated pages without an activity poll must also stop displaying private data.
export function useGuard(
  token: string | undefined,
  exit: (reason: Reason) => void,
) {
  useLayoutEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let timer = window.setTimeout(check, 10000);
    async function check() {
      try {
        await api("current", {}, token);
        if (!controller.signal.aborted) timer = window.setTimeout(check, 10000);
      } catch (e) {
        if (!controller.signal.aborted) exit(reason(e));
      }
    }
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [token, exit]);
}
