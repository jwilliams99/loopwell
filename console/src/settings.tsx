import { useEffect, useState, type FormEvent } from "react";
import { type Call, problem, RequestError } from "./client";
type Config = { version: number; simulator_port: number; console_port: number };
function Port({
  label,
  name,
  value,
}: {
  label: string;
  name: string;
  value: number;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        inputMode="numeric"
        autoComplete="off"
        name={name}
        min={1024}
        max={65535}
        required
        defaultValue={value}
      />
    </label>
  );
}
export function Settings({ call }: { call: Call }) {
  const [saved, setSaved] = useState<Config>();
  const [preview, setPreview] = useState<Config>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    call<Config>("settings")
      .then(setSaved)
      .catch((e) => setError(problem(e)));
  }, [call]);
  async function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!saved || busy) return;
    const values = new FormData(event.currentTarget);
    const config = {
      version: saved.version,
      simulator_port: Number(values.get("simulator_port")),
      console_port: Number(values.get("console_port")),
    };
    setError("");
    setBusy(true);
    setPreview(undefined);
    try {
      setPreview(await call<Config>("preview", { config }));
    } catch (e) {
      setError(
        e instanceof RequestError && e.status === 400
          ? "Choose two different ports from 1024 to 65535."
          : problem(e),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="config">
      <h2>Local settings</h2>
      <p>
        Both services run on 127.0.0.1. Check the ports before applying a
        configuration in the terminal.
      </p>
      {saved && (
        <form
          onSubmit={check}
          onChange={() => {
            setPreview(undefined);
            setError("");
          }}
        >
          <fieldset disabled={busy}>
            <Port
              label="Simulator port"
              name="simulator_port"
              value={saved.simulator_port}
            />
            <Port
              label="Console port"
              name="console_port"
              value={saved.console_port}
            />
          </fieldset>
          <button className="primary" disabled={busy}>
            {busy ? "Checking…" : "Check settings"}
          </button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      <div role="status">
        {preview && (
          <>
            <p>
              Valid settings. Download the file for a new installation and run
              the setup command with <code>--config loopwell.json</code>.
              Running services stay unchanged.
            </p>
            <a
              download="loopwell.json"
              href={
                "data:application/json;charset=utf-8," +
                encodeURIComponent(JSON.stringify(preview))
              }
            >
              Download configuration
            </a>
          </>
        )}
      </div>
    </section>
  );
}
