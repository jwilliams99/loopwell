import { useEffect, useState } from "react";
import { summarise, type Feed } from "./report";
import type { Call } from "./client";
import { useRead } from "./read";

const messages: Record<string, string[]> = {
  live: ["Recording healthy", "The recorder is sealing requests."],
  missing: [
    "No activity feed",
    "Check the counter directory and enable activity publication.",
  ],
  invalid: [
    "Invalid activity feed",
    "Check the file permissions, data format and host clock.",
  ],
  failed: [
    "Recording failed",
    "Stop the simulator and check storage before restarting.",
  ],
  stale: [
    "Data delayed",
    "These are the last known totals. Check the simulator and counter mount.",
  ],
  offline: [
    "Connection lost",
    "Check the local console service. Retrying automatically.",
  ],
  restarted: [
    "Recorder restarted",
    "Totals cover only the new recording period.",
  ],
};
const number = new Intl.NumberFormat();
const clock = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
export const date = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "medium",
});
function Chart({ rows, updated }: { rows: number[][]; updated: number }) {
  const values = rows.map((r) => r.slice(0, 5).reduce((a, b) => a + b, 0));
  const peak = Math.max(...values);
  const step = 600 / values.length;
  const first = Math.floor(updated / 60) - values.length + 1;
  const stamp = (index: number) => clock.format((first + index) * 60000);
  return (
    <section className="plot">
      <h2>Requests per minute</h2>
      <p>
        Peak {number.format(peak)} · {values.length} minute intervals
      </p>
      <svg
        role="img"
        aria-label={
          "Minute counts. Peak " +
          peak +
          ". Open Minute totals for exact values."
        }
        viewBox="0 0 600 174"
        preserveAspectRatio="none"
      >
        {[2, 44, 86, 128, 170].map((y) => (
          <line key={y} x1="0" x2="600" y1={y} y2={y} stroke="#dce4f2" />
        ))}
        {values.map((v, i) => {
          const height = v ? Math.max(1, (168 * v) / peak) : 0;
          const width = Math.min(36, step * 0.73);
          return (
            <rect
              key={i}
              x={step * (i + 0.5) - width / 2}
              width={width}
              y={170 - height}
              height={height}
              rx="2"
              fill="#2055d5"
            >
              <title>
                {stamp(i)} · {number.format(v)}
              </title>
            </rect>
          );
        })}
      </svg>
      <div className="between axis">
        <span>{stamp(0)}</span>
        <span>{clock.format(updated * 1000)}</span>
      </div>
      <details>
        <summary>Minute totals</summary>
        <table>
          <thead>
            <tr>
              <th>Minute starting</th>
              <th>Requests</th>
            </tr>
          </thead>
          <tbody>
            {values.map((v, i) => (
              <tr key={i}>
                <th scope="row">{stamp(i)}</th>
                <td>{number.format(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
function Classes({ values }: { values: number[] }) {
  const names = [
    "Informational",
    "Success",
    "Redirect",
    "Client error",
    "Server error",
  ];
  return (
    <section className="classes">
      <h2>HTTP responses</h2>
      <dl>
        {values.map((value, i) => (
          <div className="between" key={i}>
            <dt>
              <span>{i + 1}xx</span> {names[i]}
            </dt>
            <dd>{number.format(value)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
function Metrics({
  feed,
  minutes,
  previous,
}: {
  feed: Feed;
  minutes: number;
  previous?: number;
}) {
  const report = summarise(feed, minutes, previous);
  const [headline, description] = messages[report.state];
  const time = report.updated;
  return (
    <>
      <section className={"health " + report.state}>
        <div role="status">
          <h2>{headline}</h2>
          <p>{description}</p>
          {report.state === "stale" && report.recording === false && (
            <strong>The last report indicated a recording failure.</strong>
          )}
        </div>
        <div>
          <span>Last update</span>
          <b>{time ? date.format(time * 1000) : "Unavailable"}</b>
        </div>
      </section>
      {report.requests !== undefined && report.bytes !== undefined && time && (
        <>
          <dl className="totals">
            <div>
              <dt>Recorded requests</dt>
              <dd>{number.format(report.requests)}</dd>
            </div>
            <div>
              <dt>Response bytes</dt>
              <dd>{number.format(report.bytes)}</dd>
            </div>
            <div>
              <dt>Counting since</dt>
              <dd>
                {clock.format(
                  Math.max(
                    report.started ?? 0,
                    (Math.floor(time / 60) + 1 - minutes) * 60,
                  ) * 1000,
                )}
              </dd>
            </div>
          </dl>
          {report.rows && report.classes && (
            <div className="panels">
              <Chart rows={report.rows} updated={time} />
              <Classes values={report.classes} />
            </div>
          )}
        </>
      )}
    </>
  );
}
export function Overview({ call, trends }: { call: Call; trends: boolean }) {
  const [minutes, setMinutes] = useState(60);
  const { state, refresh } = useRead<Feed>(call, trends ? "trends" : "current");
  const [last, setLast] = useState<Feed>();
  const [previous, setPrevious] = useState<number>();
  function update() {
    if (last?.started) setPrevious(last.started);
    refresh();
  }
  useEffect(() => {
    if (state.phase === "loading") return;
    const next: Feed =
      state.phase === "ready" ? state.value : { state: "offline" };
    setLast(next);
    const timer = setTimeout(() => {
      if (next.started) setPrevious(next.started);
      refresh();
    }, 5000);
    return () => clearTimeout(timer);
  }, [state]);
  return (
    <>
      <div className="between tools">
        <p>Last {minutes} minutes · Refreshes every 5 seconds</p>
        <div>
          {trends &&
            [15, 60].map((n) => (
              <button
                key={n}
                aria-pressed={minutes === n}
                onClick={() => setMinutes(n)}
              >
                {n} min
              </button>
            ))}
          <button onClick={update} disabled={state.phase === "loading"}>
            Refresh
          </button>
        </div>
      </div>
      {last ? (
        <Metrics feed={last} minutes={minutes} previous={previous} />
      ) : (
        <p role="status">Reading activity…</p>
      )}
      <p className="note">
        Activity counts are advisory. Verify sealed records offline for
        investigations.
      </p>
    </>
  );
}
