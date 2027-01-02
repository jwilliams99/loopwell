import { createRoot } from "react-dom/client";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  transition,
  type Entry,
  type Challenge,
  type Signed,
  type Dispatch,
  type State,
} from "./flow";
import { api, problem, RequestError } from "./client";
import { useGuard, type Reason } from "./guard";
import { Workspace } from "./workspace";
import { Brand } from "./brand";
import "./main.css";

type Send = { dispatch: Dispatch };
const copy = {
  login: [
    "Sign in",
    "Enter your operator credentials and the code from your authenticator.",
  ],
  enrol: [
    "Set up your account",
    "Use the setup code from your terminal or an invitation from an administrator.",
  ],
  recover: [
    "Recover access",
    "Enter your password and one unused recovery code to replace your authenticator.",
  ],
  confirm: [
    "Link your authenticator",
    "Add this key to your authenticator. Enter its six-digit code within 10 minutes.",
  ],
  codes: [
    "Save your recovery codes",
    "Keep these single-use codes offline. Each one can restore access with your password.",
  ],
};

export function Otp() {
  return (
    <label>
      Authenticator code
      <input
        name="otp"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        spellCheck={false}
        placeholder="123456…"
        required
      />
    </label>
  );
}

function EntryFields({ step }: { step: Entry }) {
  return (
    <>
      {step !== "login" && (
        <label>
          {step === "enrol" ? "Setup or invitation code" : "Recovery code"}
          <input
            type="password"
            autoComplete="off"
            name="code"
            required
            maxLength={256}
          />
        </label>
      )}
      <label>
        Operator name
        <input
          autoCapitalize="none"
          spellCheck={false}
          name="name"
          autoComplete="username"
          required
          maxLength={48}
          pattern={"[a-z][a-z0-9_\\-]{2,47}"}
          aria-describedby={step === "enrol" ? "rules" : undefined}
        />
      </label>
      {step === "enrol" && (
        <small id="rules">
          Start with a letter. Use 3–48 lowercase letters, digits, hyphens or
          underscores.
        </small>
      )}
      <label>
        Password
        <input
          type="password"
          name="password"
          required
          autoComplete={step === "enrol" ? "new-password" : "current-password"}
          minLength={step === "enrol" ? 15 : 1}
          maxLength={256}
          aria-describedby={step === "enrol" ? "length" : undefined}
        />
      </label>
      {step === "enrol" && (
        <small id="length">
          Use at least 15 characters and a unique password.
        </small>
      )}
      {step === "login" && <Otp />}
    </>
  );
}

export function Factor({ pending }: { pending: Challenge }) {
  return (
    <>
      <div className="key">
        <span>Setup key</span>
        <code translate="no" data-testid="seed">
          {pending.seed}
        </code>
        <small>Time-based · SHA-256 · 6 digits · 30 seconds</small>
      </div>
      <Otp />
    </>
  );
}

export function Backup({
  codes,
  done,
  label,
}: {
  codes: string[];
  done: () => void;
  label: string;
}) {
  const [saved, setSaved] = useState(false);
  return (
    <>
      <ul translate="no" className="codes" data-testid="codes">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <label className="check">
        <input
          type="checkbox"
          checked={saved}
          onChange={(e) => setSaved(e.currentTarget.checked)}
        />
        I’ve saved these codes offline
      </label>
      <button className="primary" disabled={!saved} onClick={done}>
        {label}
      </button>
    </>
  );
}

type FormState = Exclude<State, { step: "ready" } | { step: "codes" }>;
async function submit(state: FormState, fields: FormData, dispatch: Dispatch) {
  const data = Object.fromEntries(fields);
  switch (state.step) {
    case "login":
      dispatch({
        type: "authenticated",
        session: await api<{ token: string }>("login", data),
      });
      break;
    case "confirm":
      dispatch({
        type: "secured",
        session: await api<Signed>(
          "confirm",
          {
            ...data,
            ticket: state.pending.ticket,
          },
          state.token,
        ),
      });
      break;
    default:
      dispatch({
        type: "challenge",
        pending: await api<Challenge>(state.step, data),
      });
  }
}

function entryProblem(state: FormState, e: unknown) {
  if (
    state.step === "confirm" &&
    state.token &&
    e instanceof RequestError &&
    e.status === 403
  )
    return "Try the next code or cancel and sign in again to start a new five-minute verification window.";
  return entryError(state.step, e);
}
function entryError(step: FormState["step"], e: unknown) {
  if (!(e instanceof RequestError) || e.status !== 403) return problem(e);
  switch (step) {
    case "confirm":
      return "Try the next code. If 10 minutes have passed, restart with a new setup code, invitation or unused recovery code.";
    case "enrol":
      return "Check the operator name and code. Request a fresh invitation or issue a new setup code in the terminal if needed.";
    default:
      return "Check your operator name, password and code. Use a fresh code for each attempt.";
  }
}
function Back({ state, dispatch }: Send & { state: FormState }) {
  if (state.step === "confirm" && state.token)
    return (
      <button type="button" onClick={() => dispatch({ type: "cancel" })}>
        Cancel replacement
      </button>
    );
  return (
    <button
      type="button"
      onClick={() => {
        if (
          state.step !== "confirm" ||
          window.confirm(
            "Leave setup? Your code has been used. You’ll need a new setup code, invitation or unused recovery code to start again.",
          )
        )
          dispatch({ type: "choose", step: "login" });
      }}
    >
      Back to sign in
    </button>
  );
}
function Form({ state, dispatch }: Send & { state: FormState }) {
  const [busy, setBusy] = useState(false);
  // Confirmation replaces the bearer atomically. Retire checks for the old token first.
  useEntryGuard(
    busy ? undefined : protectedToken(state),
    dispatch,
    state.revision,
  );
  const [error, setError] = useState("");
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      await submit(state, new FormData(event.currentTarget), dispatch);
    } catch (e) {
      setError(entryProblem(state, e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send}>
      <fieldset className="fields" disabled={busy}>
        {state.step === "confirm" ? (
          <Factor pending={state.pending} />
        ) : (
          <EntryFields step={state.step} />
        )}
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        {busy
          ? "Checking…"
          : {
              login: "Sign in",
              enrol: "Continue",
              recover: "Continue",
              confirm: "Verify code",
            }[state.step]}
      </button>
      <fieldset disabled={busy} className="links">
        {state.step === "login" ? (
          <>
            <button
              type="button"
              onClick={() => dispatch({ type: "choose", step: "enrol" })}
            >
              Set up or join
            </button>
            <button
              type="button"
              onClick={() => dispatch({ type: "choose", step: "recover" })}
            >
              Recover access
            </button>
          </>
        ) : (
          <Back state={state} dispatch={dispatch} />
        )}
      </fieldset>
    </form>
  );
}

function useEntryGuard(
  token: string | undefined,
  dispatch: Dispatch,
  revision: number,
) {
  const expire = useCallback(
    (reason: Reason) => dispatch({ type: "expire", reason }),
    [revision],
  );
  useGuard(token, expire);
}
function protectedToken(state: State) {
  if (state.step === "confirm") return state.token;
}
function EntryScreen({
  state,
  dispatch,
}: Send & { state: Exclude<State, { step: "ready" }> }) {
  useEntryGuard(
    state.step === "codes" ? state.session.token : undefined,
    dispatch,
    state.revision,
  );
  const [title, intro] =
    state.step === "confirm" && state.token
      ? [
          "Replace your authenticator",
          "Keep your existing authenticator until verification succeeds. Finish within 5 minutes of signing in.",
        ]
      : copy[state.step];
  const index =
    state.step === "confirm" ? 1 : Number(state.step === "codes") * 2;
  return (
    <main className="entry">
      <aside>
        <Brand />
        <div className="identity">
          <svg
            className="rings"
            aria-hidden="true"
            viewBox="-250 -250 500 500"
            fill="none"
            stroke="#a1d9ff"
            strokeWidth="1.25"
          >
            {Array.from({ length: 22 }, (_, i) => (
              <ellipse
                key={i}
                cx="40"
                cy="0"
                rx="210"
                ry="132"
                transform={`rotate(${(i - 10) * 5})`}
              />
            ))}
          </svg>
          <div>
            <strong>Operator console</strong>
            <p>Local access to your Loopwell installation.</p>
          </div>
        </div>
      </aside>
      <section className="sheet">
        <div className="task">
          {state.step !== "login" && (
            <ol className="steps">
              {["Account", "Authenticator", "Recovery"].map((item, i) => (
                <li
                  key={item}
                  aria-current={index === i ? "step" : undefined}
                  className={i <= index ? "active" : ""}
                >
                  {item}
                </li>
              ))}
            </ol>
          )}
          <h1 tabIndex={-1}>{title}</h1>
          <p>{intro}</p>
          {state.step === "login" && state.expired && (
            <p role="alert">
              {state.expired === "offline"
                ? "Signed out locally. Loopwell could not confirm server sign-out. When connected, sign in and revoke the previous session."
                : "Your session has ended. Please sign in again."}
            </p>
          )}
          {state.step === "codes" ? (
            <Backup
              label="Open console"
              codes={state.session.codes}
              done={() => dispatch({ type: "saved" })}
            />
          ) : (
            <Form state={state} dispatch={dispatch} />
          )}
        </div>
      </section>
    </main>
  );
}

function App() {
  const [state, setState] = useState<State>({ step: "login", revision: 0 });
  const dispatch: Dispatch = (event) =>
    setState((current) => {
      const outcome = transition(current, {
        ...event,
        revision: state.revision,
      });
      if (outcome.rejected)
        console.debug("Ignored form transition", outcome.rejected.reason);
      return outcome.state;
    });
  useEffect(() => {
    if (state.revision) document.querySelector("h1")?.focus();
  }, [state.revision]);
  const exit = useCallback(
    (expired: boolean | "offline" = false) =>
      dispatch({ type: "logout", expired }),
    [state.revision],
  );
  if (state.step === "ready")
    return (
      <Workspace
        account={state.account}
        token={state.token}
        exit={exit}
        replace={(pending) => dispatch({ type: "replace", pending })}
      />
    );
  return <EntryScreen key={state.revision} state={state} dispatch={dispatch} />;
}
createRoot(document.getElementById("root")!).render(<App />);
