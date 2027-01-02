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
  ];
  const matrix = {
    login: ["choose", "authenticated"],
    enrol: ["choose", "challenge"],
    recover: ["choose", "challenge"],
    confirm: ["choose", "secured"],
    codes: ["saved", "logout"],
    ready: ["logout"],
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
