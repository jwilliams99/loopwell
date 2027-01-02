import { useRef, useEffect, useState, type FormEvent } from "react";
import { problem, type Call } from "./client";
import { useRead } from "./read";
import { date } from "./overview";
import type { Challenge } from "./flow";

type Account = { id: number; name: string; role: string; enabled: number };
type Props = { call: Call };
type Session = { id: number; issued: number; seen: number };
function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(problem(e));
    } finally {
      setBusy(false);
    }
  }
  return { run, busy, alert: error && <p role="alert">{error}</p> };
}
function Roles({
  label,
  value,
  change,
}: {
  label: string;
  value?: string;
  change?: (role: string) => void;
}) {
  return (
    <label>
      {label}
      <select
        onChange={(e) => change?.(e.target.value)}
        name="role"
        autoComplete="off"
        defaultValue={value ?? "viewer"}
      >
        <option value="viewer">Read-only</option>
        <option value="analyst">Analyst</option>
        <option value="admin">Administrator</option>
      </select>
    </label>
  );
}
function Invite({ call }: Props) {
  const [code, setCode] = useState("");
  const { run, busy, alert } = useAction();
  function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    void run(async () =>
      setCode((await call<{ code: string }>("invite", data)).code),
    );
  }
  return (
    <section className="invite">
      <h2>Invite an operator</h2>
      {code ? (
        <div role="status">
          <p>Share this single-use code privately. It expires in 10 minutes.</p>
          <code data-testid="invite" translate="no">
            {code}
          </code>
          <button onClick={() => setCode("")}>Dismiss code</button>
        </div>
      ) : (
        <>
          <p>
            Use 3–48 lowercase letters, digits, hyphens or underscores. Start
            with a letter.
          </p>
          <form onSubmit={invite}>
            <label>
              Invitation name
              <input
                name="name"
                required
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                pattern={"[a-z][a-z0-9_\\-]{2,47}"}
              />
            </label>
            <Roles label="Invitation role" />
            <button className="primary" disabled={busy}>
              Create invitation
            </button>
          </form>
        </>
      )}
      {alert}
    </section>
  );
}
function Sessions({ call, account }: { call: Call; account?: number }) {
  const { state, refresh } = useRead<{ sessions: Session[] }>(
    call,
    account ? "user_sessions" : "sessions",
    account,
  );
  const { run, busy, alert } = useAction();
  function revoke(id: number) {
    if (window.confirm("Revoke session " + id + "? This may sign you out."))
      void run(async () => {
        await call("revoke", { session: id });
        refresh();
      });
  }
  return (
    <section>
      <h2>Active sessions</h2>
      {state.phase === "loading" && <p role="status">Checking sessions…</p>}
      {state.phase === "error" && <p role="alert">{state.error}</p>}
      {state.phase === "ready" && (
        <>
          {state.value.sessions.length === 0 && <p>No active sessions.</p>}
          {state.value.sessions.map((s) => (
            <div className="between row" key={s.id}>
              <p>
                Session {s.id} · Last active {date.format(s.seen * 1000)}
              </p>
              <button disabled={busy} onClick={() => revoke(s.id)}>
                Revoke session {s.id}
              </button>
            </div>
          ))}
        </>
      )}
      {alert}
    </section>
  );
}
function Manage({
  call,
  account,
  done,
}: Props & { account: Account; done: () => void }) {
  const { run, busy, alert } = useAction();
  const [choice, setChoice] = useState(account.role);
  function apply(role?: string) {
    if (role === account.role) return;
    const message = role
      ? `Change ${account.name} to ${role} and end all their sessions?`
      : `Permanently disable ${account.name} and end all their sessions?`;
    if (!window.confirm(message)) return;
    void run(async () => {
      await call(role ? "role" : "disable", {
        account: account.id,
        ...(role ? { role } : {}),
      });
      done();
    });
  }
  return (
    <div className="manage">
      <h2 id="managed" tabIndex={-1}>
        Manage {account.name}
      </h2>
      <p>
        Keep at least one active administrator. Changes cancel this operator’s
        sessions and pending invitations.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          apply(String(new FormData(e.currentTarget).get("role")));
        }}
      >
        <Roles label="New role" value={account.role} change={setChoice} />
        <button disabled={busy || choice === account.role} className="primary">
          Change role
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => apply()}
          className="danger"
        >
          Disable account
        </button>
      </form>
      {alert}
      <Sessions call={call} account={account.id} />
      <button disabled={busy} onClick={done}>
        Back to operators
      </button>
    </div>
  );
}
export function Access({ call }: Props) {
  const { state, refresh } = useRead<{ accounts: Account[] }>(call, "accounts");
  const [selected, select] = useState<Account>();
  const returning = useRef<number>(0);
  useEffect(() => {
    if (selected) {
      document.getElementById("managed")?.focus();
      returning.current = selected.id;
    } else if (state.phase === "ready" && returning.current) {
      document.getElementById("operator-" + returning.current)?.focus();
      returning.current = 0;
    }
  }, [selected, state.phase]);
  if (selected)
    return (
      <Manage
        account={selected}
        call={call}
        done={() => {
          select(undefined);
          refresh();
        }}
      />
    );
  return (
    <>
      <Invite call={call} />
      <section>
        <div className="between">
          <h2>Operators</h2>
          <button onClick={refresh} disabled={state.phase === "loading"}>
            Refresh list
          </button>
        </div>
        {state.phase === "error" && <p role="alert">{state.error}</p>}
        {state.phase === "loading" && <p role="status">Reading operators…</p>}
        {state.phase === "ready" &&
          state.value.accounts.map((person) => (
            <div
              key={person.id}
              id={"operator-" + person.id}
              tabIndex={-1}
              className="row between"
            >
              <div>
                <b>{person.name}</b>
                <p>
                  Operator {person.id} · {person.role}
                </p>
              </div>
              {person.enabled ? (
                <button
                  aria-label={"Manage " + person.name}
                  onClick={() => select(person)}
                >
                  Manage
                </button>
              ) : (
                <span>Disabled</span>
              )}
            </div>
          ))}
      </section>
    </>
  );
}
export function Personal({
  call,
  replace,
  exit,
}: Props & { replace: (c: Challenge) => void; exit: () => void }) {
  const { run, busy, alert } = useAction();
  function update(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    if (window.confirm("Change your password and sign out all sessions?"))
      void run(async () => {
        await call("password", data);
        exit();
      });
  }
  return (
    <>
      <p>Sign in again if your last verification was over 5 minutes ago.</p>
      <section>
        <h2>Password and authentication</h2>
        <form onSubmit={update}>
          <label>
            New password
            <input
              required
              type="password"
              name="password"
              autoComplete="new-password"
              minLength={15}
              maxLength={256}
            />
          </label>
          <small>
            Use a unique password of at least 15 characters. This signs you out
            everywhere.
          </small>
          <button disabled={busy} className="primary">
            Change password
          </button>
        </form>
        <p>
          Replacing your authenticator cancels old recovery codes and sessions
          once verified.
        </p>
        <button
          disabled={busy}
          onClick={() =>
            run(async () => replace(await call<Challenge>("factor")))
          }
        >
          Replace authenticator
        </button>
        {alert}
      </section>
      <Sessions call={call} />
    </>
  );
}

const actions: Record<string, string> = {
  role: "Role change",
  disable: "Account disablement",
  accounts: "Operator list",
  initialised: "Initial setup",
  reconciled: "Access restored",
  sessions: "Personal sessions",
  me: "Account details",
  current: "Activity totals",
  trends: "Activity trends",
  settings: "Settings",
  preview: "Settings preview",
  business_choices: "Business choices",
  business_preview: "Business preview",
  audit: "Audit history",
  invite: "Invitation",
  confirm: "Authenticator verification",
  enrol: "Enrolment",
  recover: "Recovery",
  factor: "Authenticator change",
  login: "Sign-in",
  logout: "Sign-out",
  password: "Password change",
  revoke: "Session revocation",
  bootstrap: "Setup code",
  startup: "Service start",
  user_sessions: "Session list",
};
type RecordRow = [number, number | null, string, number | null, number];
export function Audit({ call }: Props) {
  const { state, refresh } = useRead<{ history: RecordRow[] }>(call, "audit");
  const [limit, setLimit] = useState(50);
  return (
    <>
      <div className="between">
        <p>Most recent first · Up to 30 days or 10,000 events</p>
        <button onClick={refresh} disabled={state.phase === "loading"}>
          Refresh history
        </button>
      </div>
      {state.phase === "loading" && <p role="status">Reading history…</p>}
      {state.phase === "error" && <p role="alert">{state.error}</p>}
      {state.phase === "ready" && (
        <section>
          {state.value.history.length === 0 && <p>No events yet.</p>}
          {state.value.history
            .slice(0, limit)
            .map(([at, actor, action, target, ok], i) => (
              <div className="row history" key={i}>
                <span>{date.format(at * 1000)}</span>
                <b>{actions[action] ?? action}</b>
                <span>
                  {actor ? "Operator " + actor : "System or guest"}
                  {target
                    ? " → " +
                      (action === "revoke" ? "Session " : "Operator ") +
                      target
                    : ""}
                </span>
                <strong className={ok ? "allowed" : "danger"}>
                  {ok ? "Allowed" : "Denied"}
                </strong>
              </div>
            ))}
          {state.value.history.length > limit && (
            <button onClick={() => setLimit(limit + 50)}>
              Show more events
            </button>
          )}
        </section>
      )}
    </>
  );
}
