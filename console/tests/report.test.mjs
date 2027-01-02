import assert from "node:assert/strict";
import test from "node:test";
import { summarise, transition } from "../src/report.ts";
test("states, source restarts and partial windows", () => {
  for (const state of ["missing", "invalid", "offline"]) {
    const result = summarise({ state }, 15);
    assert.equal(result.requests, undefined);
    assert.equal(result.state, state);
  }
  const rows = Array.from({ length: 60 }, (_, i) => [0, i, 0, 1, 0, 100]);
  const source = {
    state: "live",
    started: 1,
    updated: 3600,
    requests: 1830,
    bytes: 6000,
    rows,
  };
  assert.equal(summarise(source, 60).requests, 1830);
  assert.equal(summarise(source, 15).requests, 795);
  assert.deepEqual(summarise(source, 15).classes, [0, 780, 0, 15, 0]);
  assert.equal(summarise({ ...source, rows: undefined }, 15).requests, 1830);
  assert.equal(summarise({ ...source, rows: rows.slice(-1) }, 60).requests, 60);
  assert.equal(summarise(source, 60, 2).state, "restarted");
  for (const state of ["failed", "stale"])
    assert.equal(summarise({ ...source, state }, 60, 2).state, state);
});
test("a superseded read never replaces the active view", () => {
  for (const phase of ["loading", "ready", "error"]) {
    for (const type of ["refresh", "received", "failed"]) {
      const old = { phase, id: 4 };
      const event = { type, id: 4, value: 1, error: "Offline" };
      const valid =
        phase === "loading" ? type !== "refresh" : type === "refresh";
      const outcome = transition(old, event);
      assert.equal(outcome.rejected?.reason, valid ? undefined : "invalid");
      assert.equal(
        transition(old, { ...event, id: 3 }).rejected.reason,
        "stale",
      );
    }
  }
});
