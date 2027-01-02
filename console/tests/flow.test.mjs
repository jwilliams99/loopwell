import assert from "node:assert/strict";
import test from "node:test";
import { transition } from "../src/flow.ts";

test("every entry step admits only its corresponding result", () => {
  const steps = ["login", "enrol", "recover", "confirm", "codes", "ready"];
  const actions = [
    "choose",
    "challenge",
    "secured",
    "authenticated",
    "saved",
    "logout",
    "replace",
    "cancel",
    "expire",
  ];
  const matrix = {
    login: ["choose", "authenticated"],
    enrol: ["choose", "challenge"],
    recover: ["choose", "challenge"],
    confirm: ["choose", "secured"],
    codes: ["saved", "logout", "expire"],
    ready: ["logout", "replace"],
  };
  for (const step of steps) {
    for (const type of actions) {
      const state = { step, revision: 9, session: { token: "synthetic" } };
      const event = {
        type,
        revision: 9,
        step: "enrol",
        session: { token: "synthetic", codes: [] },
        pending: {},
      };
      const result = transition(state, event);
      if (matrix[step].includes(type)) {
        assert.equal(result.rejected, undefined);
        assert.notEqual(result.state, state);
      } else {
        assert.equal(result.state, state);
        assert.equal(result.rejected.reason, "invalid");
      }
      const stale = transition(state, { ...event, revision: 8 });
      assert.equal(stale.state, state);
      assert.equal(stale.rejected.reason, "stale");
    }
  }
});

test("saving codes and signing out discard sensitive values", () => {
  let state = {
    step: "codes",
    revision: 0,
    session: { token: "synthetic", codes: ["once"] },
  };
  state = transition(state, { type: "saved", revision: 0 }).state;
  assert.equal(state.token, "synthetic");
  assert.equal(JSON.stringify(state).includes("once"), false);
  assert.deepEqual(transition(state, { type: "logout", revision: 1 }).state, {
    step: "login",
    revision: 2,
  });
});

test("cancelling a replacement retains the authorised session only", () => {
  const pending = {
    step: "confirm",
    token: "synthetic",
    pending: { seed: "temp" },
    revision: 2,
  };
  assert.deepEqual(transition(pending, { type: "cancel", revision: 2 }).state, {
    step: "ready",
    token: "synthetic",
    account: true,
    revision: 3,
  });
});

test("offline logout drops all privileged state and warns of an unverified server session", () => {
  const { state } = transition(
    { step: "ready", token: "synthetic", revision: 2 },
    { type: "logout", expired: "offline", revision: 2 },
  );
  assert.deepEqual(state, { step: "login", expired: "offline", revision: 3 });
});

test("revocation discards replacement seeds", () => {
  const before = {
    step: "confirm",
    token: "synthetic",
    pending: { seed: "test" },
    revision: 1,
  };
  assert.deepEqual(transition(before, { type: "expire", revision: 1 }).state, {
    step: "login",
    expired: true,
    revision: 2,
  });
});
