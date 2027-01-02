export type Entry = "enrol" | "recover" | "login";
export type Challenge = { ticket: string; seed: string };
export type Signed = { token: string; codes: string[] };
type Screen =
  | { step: Entry; expired?: true | "offline" }
  | { step: "confirm"; pending: Challenge; token?: string }
  | { step: "codes"; session: Signed }
  | { step: "ready"; token: string; account?: true };
export type State = Screen & { revision: number };
type Event =
  | { type: "choose"; step: Entry }
  | { type: "challenge"; pending: Challenge }
  | { type: "secured"; session: Signed }
  | { type: "authenticated"; session: { token: string } }
  | { type: "cancel" }
  | { type: "saved" }
  | { type: "replace"; pending: Challenge }
  | { type: "expire"; reason?: true | "offline" }
  | { type: "logout"; expired?: boolean | "offline" };
export type Dispatch = (event: Event) => void;
function next(state: State, event: Event): Screen | undefined {
  if (event.type === "expire") return expire(state, event.reason);
  switch (state.step) {
    case "login":
      if (event.type === "authenticated")
        return { step: "ready", token: event.session.token };
      break;
    case "enrol":
    case "recover":
      if (event.type === "challenge")
        return { step: "confirm", pending: event.pending };
      break;
    case "confirm":
      return confirmResult(state, event);
    default:
      return active(state, event);
  }
  if (event.type === "choose") return { step: event.step };
}
function expire(
  state: State,
  reason: true | "offline" = true,
): Screen | undefined {
  if (state.step === "codes" || (state.step === "confirm" && state.token))
    return { step: "login", expired: reason };
}
function confirmResult(
  state: Extract<State, { step: "confirm" }>,
  event: Event,
): Screen | undefined {
  if (event.type === "secured")
    return { step: "codes", session: event.session };
  if (event.type === "cancel" && state.token)
    return { step: "ready", token: state.token, account: true };
  if (event.type === "choose") return { step: event.step };
}
function active(state: State, event: Event): Screen | undefined {
  if (state.step === "ready" && event.type === "replace")
    return { step: "confirm", pending: event.pending, token: state.token };
  if (event.type === "logout")
    return event.expired
      ? { step: "login", expired: event.expired }
      : { step: "login" };
  if (state.step === "codes" && event.type === "saved")
    return { step: "ready", token: state.session.token };
}
export function transition(state: State, event: Event & { revision: number }) {
  const result =
    event.revision === state.revision ? next(state, event) : undefined;
  if (!result)
    return {
      state,
      rejected: {
        reason: event.revision === state.revision ? "invalid" : "stale",
        event,
      },
    };
  return { state: { ...result, revision: state.revision + 1 } };
}
