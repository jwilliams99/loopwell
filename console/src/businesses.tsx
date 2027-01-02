import { useState, useRef, useEffect } from "react";
import type { Call } from "./client";
import { useRead } from "./read";
import "./businesses.css";

const fields = [
  ["industry", "Industry"],
  ["size", "Company size"],
  ["complexity", "Complexity"],
] as const;
type Choices = Record<(typeof fields)[number][0], Record<string, string>>;
type Config = Record<string, string>;
type Preview = {
  definition: {
    version: number;
    industry: string;
    size: string;
    complexity: string;
    seed: string;
  };
  company: string;
  application: string;
  domain: string;
  colour: string;
  navigation: string;
  counts: { users: number; orders: number };
  employees: { id: string; name: string; role: string }[];
  order: { id: string; goods: string; currency: string; amount_cents: number };
  customer: { name: string };
};

function Sample({ data }: { data: Preview }) {
  const { order, definition } = data;
  return (
    <>
      <div className="business-brand">
        <svg width="62" height="62" viewBox="0 0 84 84" aria-hidden="true">
          <rect width="84" height="84" rx="12" fill={data.colour} />
          <path
            d="M14 56 L42 22 L70 56 L58 56 L42 36 L26 56 Z"
            fill="#e8edf2"
          />
          <circle cx="42" cy="64" r="6" fill="#e8edf2" />
        </svg>
        <div>
          <h3>{data.company}</h3>
          <p>
            {data.application} · {data.domain}
          </p>
        </div>
      </div>
      <p className="workload">
        {definition.size} · {definition.complexity} ·{" "}
        <span>{data.counts.users} employees</span> ·{" "}
        <span>{data.counts.orders} orders</span>
      </p>
      <div className="samples">
        <div>
          <h3>Sample employees</h3>
          {data.employees.map((person) => (
            <div key={person.id} className="between">
              <b>{person.name}</b>
              <span>
                {person.role === "readonly" ? "Read-only" : person.role}
              </span>
            </div>
          ))}
        </div>
        <div>
          <h3>
            {data.navigation} · {order.id}
          </h3>
          <dl>
            <div className="between">
              <dt>Customer</dt>
              <dd>{data.customer.name}</dd>
            </div>
            <div className="between">
              <dt>Goods</dt>
              <dd>{order.goods}</dd>
            </div>
            <div className="between">
              <dt>Order total</dt>
              <dd>
                {new Intl.NumberFormat("en-AU", {
                  style: "currency",
                  currency: order.currency,
                  currencyDisplay: "code",
                }).format(order.amount_cents / 100)}
              </dd>
            </div>
          </dl>
        </div>
      </div>
      <p>
        Save this definition to recreate the same fictional business. To use it,
        set <code>ARTEXPIT_BUSINESS</code> to the file path when starting a
        separate local simulator with fresh state.
      </p>
      <a
        className="primary"
        download="business.json"
        href={
          "data:application/json;charset=utf-8," +
          encodeURIComponent(JSON.stringify(definition, null, 2) + "\n")
        }
      >
        Download definition
      </a>
    </>
  );
}

function Review({
  call,
  request,
  back,
}: {
  call: Call;
  request: { config: Config };
  back: () => void;
}) {
  const { state, refresh } = useRead<Preview>(
    call,
    "business_preview",
    request,
  );
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (state.phase !== "loading") title.current?.focus();
  }, [state.phase]);
  return (
    <>
      <div className="between">
        <h2 ref={title} tabIndex={-1}>
          Preview business
        </h2>
        <span className="step">Step 2 of 2</span>
      </div>
      {state.phase === "loading" ? (
        <p role="status">Preparing fictional records…</p>
      ) : state.phase === "error" ? (
        <>
          <p role="alert">{state.error}</p>
          <button onClick={refresh}>Try again</button>
        </>
      ) : (
        <Sample data={state.value} />
      )}
      <button onClick={back}>Edit choices</button>
    </>
  );
}

export function Businesses({ call }: { call: Call }) {
  const { state, refresh } = useRead<Choices>(call, "business_choices");
  const [options, setOptions] = useState<Config>({});
  const [request, review] = useState<{ config: Config }>();
  const title = useRef<HTMLHeadingElement>(null);
  function edit() {
    review(undefined);
    requestAnimationFrame(() => title.current?.focus());
  }
  return (
    <section className="business">
      {request ? (
        <Review call={call} request={request} back={edit} />
      ) : (
        <>
          <div className="between">
            <h2 ref={title} tabIndex={-1}>
              Create a fictional business
            </h2>
            <span className="step">Step 1 of 2</span>
          </div>
          <p>
            Choose how the business operates. Leave any field on Random to let
            Loopwell choose it for you.
          </p>
          {state.phase === "loading" ? (
            <p role="status">Loading choices…</p>
          ) : state.phase === "error" ? (
            <>
              <p role="alert">{state.error}</p>
              <button onClick={refresh}>Try again</button>
            </>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                review({ config: options });
              }}
            >
              <div className="choices">
                {fields.map(([key, label]) => (
                  <label key={key}>
                    {label}
                    <select
                      name={key}
                      value={options[key] ?? ""}
                      onChange={(e) => {
                        const next = { ...options };
                        if (e.target.value) next[key] = e.target.value;
                        else delete next[key];
                        setOptions(next);
                      }}
                    >
                      <option value="">Random</option>
                      {Object.entries(state.value[key]).map(([value, text]) => (
                        <option key={value} value={value}>
                          {text}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
              <div>
                <button className="primary">Preview business</button>
                <button
                  type="button"
                  onClick={() => {
                    setOptions({});
                    review({ config: {} });
                  }}
                >
                  Randomise all
                </button>
              </div>
            </form>
          )}
          <p className="note">
            You can review the branding, staff and a sample order before
            downloading. Running simulations stay unchanged.
          </p>
        </>
      )}
    </section>
  );
}
