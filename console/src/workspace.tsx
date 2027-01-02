import { useMemo, useEffect, useState } from "react";
import { useGuard, reason } from "./guard";
import { authorised, api } from "./client";
import { Businesses } from "./businesses";
import { Settings } from "./settings";
import { Brand } from "./brand";
import { Overview } from "./overview";
import { Access, Personal, Audit } from "./accounts";
import { useRead } from "./read";
import type { Challenge } from "./flow";
import "./workspace.css";
const pages = {
  Overview: "current",
  Businesses: "business_preview",
  Access: "accounts",
  Audit: "audit",
  Settings: "settings",
  "My account": "me",
};
type Page = keyof typeof pages;
type User = { name: string; permissions: string[]; role: string };
export function Workspace({
  token,
  account,
  exit,
  replace,
}: {
  token: string;
  account?: boolean;
  exit: (expired?: boolean | "offline") => void;
  replace: (c: Challenge) => void;
}) {
  const call = useMemo(() => authorised(token, exit), [token, exit]);
  const { state, refresh } = useRead<User>(call, "me");

  const [page, go] = useState<Page>(account ? "My account" : "Overview");
  useEffect(() => {
    document.querySelector("h1")?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [page, state.phase]);
  useGuard(
    page === "Overview" && state.phase === "ready" ? undefined : token,
    exit,
  );
  async function logout() {
    try {
      await api("logout", {}, token);
      exit();
    } catch (e) {
      exit(reason(e));
    }
  }
  if (state.phase !== "ready")
    return (
      <main className="welcome">
        <Brand />
        <h1 tabIndex={-1}>Operator console</h1>
        {state.phase === "loading" ? (
          <p role="status">Checking account…</p>
        ) : (
          <>
            <p role="alert">{state.error}</p>
            <button onClick={refresh}>Try again</button>{" "}
            <button onClick={logout}>Sign out</button>
          </>
        )}
      </main>
    );
  const user = state.value;
  const available = (Object.keys(pages) as Page[]).filter((p) =>
    user.permissions.includes(pages[p]),
  );
  const views = {
    Overview: (
      <Overview call={call} trends={user.permissions.includes("trends")} />
    ),
    Businesses: <Businesses call={call} />,
    Access: <Access call={call} />,
    Audit: <Audit call={call} />,
    Settings: <Settings call={call} />,
    "My account": <Personal call={call} exit={exit} replace={replace} />,
  };
  return (
    <div className="workspace">
      <a className="skip" href="#content">
        Skip to content
      </a>
      <header>
        <div className="frame between">
          <Brand />
          <div className="byline">
            <span>
              {user.name} · {user.role}
            </span>
            <button onClick={logout}>Sign out</button>
          </div>
        </div>
        <nav className="frame" aria-label="Operator console">
          {available.map((p) => (
            <button
              key={p}
              aria-current={page === p ? "page" : undefined}
              onClick={() => go(p)}
            >
              {p}
            </button>
          ))}
        </nav>
      </header>
      <main id="content" tabIndex={-1} className="frame">
        <h1 tabIndex={-1}>{page}</h1>

        {available.includes(page) && views[page]}
      </main>
    </div>
  );
}
