export type Feed = {
  state: "live" | "failed" | "stale" | "missing" | "invalid" | "offline";
  recording?: boolean;
  updated?: number;
  started?: number;
  requests?: number;
  bytes?: number;
  rows?: number[][];
};
export function summarise(feed: Feed, minutes: number, previous?: number) {
  const rows = feed.rows?.slice(-minutes);
  const classes = rows?.reduce(
    (acc, row) => acc.map((v, i) => v + row[i]),
    [0, 0, 0, 0, 0],
  );
  const restarted =
    previous !== undefined &&
    feed.started !== previous &&
    feed.state === "live";
  return {
    ...feed,
    state: restarted ? "restarted" : feed.state,
    rows,
    classes,
    requests: classes?.reduce((a, b) => a + b, 0) ?? feed.requests,
    bytes: rows?.reduce((sum, row) => sum + row[5], 0) ?? feed.bytes,
  };
}
export type Read<T> = (
  | { phase: "loading" }
  | { phase: "ready"; value: T }
  | { phase: "error"; error: string }
) & { id: number };
type Event<T> = (
  | { type: "refresh" }
  | { type: "received"; value: T }
  | { type: "failed"; error: string }
) & { id: number };
export function transition<T>(
  state: Read<T>,
  event: Event<T>,
): {
  state: Read<T>;
  rejected?: { reason: "stale" | "invalid"; event: Event<T> };
} {
  if (state.id !== event.id)
    return { state, rejected: { reason: "stale", event } };
  if (state.phase === "loading") {
    if (event.type === "received")
      return { state: { phase: "ready", id: state.id, value: event.value } };
    if (event.type === "failed")
      return { state: { phase: "error", id: state.id, error: event.error } };
  } else if (event.type === "refresh")
    return { state: { phase: "loading", id: state.id + 1 } };
  return { state, rejected: { reason: "invalid", event } };
}
