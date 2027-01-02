import { useMemo, useEffect, useState } from "react";
import { authorised, problem } from "./client";
import { Settings } from "./settings";
import { Brand } from "./brand";
export function Workspace({
  token,
  exit,
}: {
  token: string;
  exit: (expired?: boolean) => void;
}) {
  const [user, setUser] = useState<{ name: string; permissions: string[] }>();
  const [error, setError] = useState("");
  const call = useMemo(() => authorised(token, exit), [token, exit]);
  useEffect(() => {
    call<{ name: string; permissions: string[] }>("me")
      .then(setUser)
      .catch((e) => setError(problem(e)));
  }, [call]);
  async function logout() {
    try {
      await call("logout");
      exit();
    } catch (e) {
      setError(problem(e));
    }
  }
  return (
    <main className="welcome">
      <Brand />
      <h1 tabIndex={-1}>{user ? "Account ready" : "Operator account"}</h1>
      {!user && !error && <p role="status">Checking account…</p>}
      {user && <p>Signed in as {user.name}.</p>}
      {user?.permissions.includes("preview") && <Settings call={call} />}
      {error && <p role="alert">{error}</p>}
      <button onClick={logout}>Sign out</button>
    </main>
  );
}
