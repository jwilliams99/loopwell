export type Entry = "enrol" | "recover" | "login";
export type Challenge = { ticket: string; seed: string };
export type Signed = { token: string; codes: string[] };
type Screen =
  | { step: Entry; expired?: true }
  | { step: "confirm"; pending: Challenge }
  | { step: "codes"; session: Signed }
  | { step: "ready"; token: string };
export type State = Screen & { revision: number };
type Event =
  | { type: "choose"; step: Entry }
  | { type: "challenge"; pending: Challenge }
  | { type: "secured"; session: Signed }
  | { type: "authenticated"; session: { token: string } }
  | { type: "saved" }
  | { type: "logout"; expired?: boolean };
export type Dispatch = (event: Event) => void;
function next(state: State, event: Event): Screen | undefined {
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
      if (event.type === "secured")
        return { step: "codes", session: event.session };
      break;
    default:
      return active(state, event);
  }
  if (event.type === "choose") return { step: event.step };
}
function active(state: State, event: Event): Screen | undefined {
  if (event.type === "logout")
    return event.expired ? { step: "login", expired: true } : { step: "login" };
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
