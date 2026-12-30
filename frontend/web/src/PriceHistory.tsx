import { ResearchSnapshot } from "./api";

export function PriceHistory({ snapshots }: { snapshots: ResearchSnapshot[] }) {
  const payload = snapshots.find((s) => s.lane === "ohlcv" && s.status === "completed")?.payload;
  const raw = payload?.candles;
  if (!Array.isArray(raw)) return null;
  const candles = raw.filter(
    (c): c is { timestamp: string; close: number } =>
      typeof c?.timestamp === "string" &&
      typeof c?.close === "number" &&
      Number.isFinite(c.close) &&
      c.close > 0,
  );
  if (candles.length < 2) return null;
  const values = candles.slice(-120);
  const low = Math.min(...values.map((c) => c.close)),
    high = Math.max(...values.map((c) => c.close));
  const y = (close: number) => (high === low ? 100 : 184 - ((close - low) / (high - low)) * 168);
  const ticks = high === low ? [low] : [high, (low + high) / 2, low];
  const last = values.at(-1)!;
  const points = values
    .map((c, i) => `${10 + (i * 505) / (values.length - 1)},${y(c.close)}`)
    .join(" ");
  return (
    <section className="card" aria-label="Historical closing prices">
      <h2>Historical closing prices</h2>
      <p>
        Last {values.length} observations · {String(payload?.provider ?? "Provider unavailable")} ·{" "}
        {String(payload?.currency ?? "currency unavailable")} ·{" "}
        {String(payload?.adjustment_policy ?? "adjustment unavailable")}
      </p>
      <div className="price-plot">
        <svg
          className="history-chart"
          viewBox="0 0 530 200"
          preserveAspectRatio="none"
          role="img"
          aria-label={`Historical prices from ${values[0].timestamp} to ${values.at(-1)!.timestamp}; range ${low} to ${high}. No future predictions.`}
        >
          {ticks.map((v, i) => (
            <g key={i} aria-hidden="true">
              <line
                x1="10"
                x2="522"
                y1={y(v)}
                y2={y(v)}
                stroke="var(--chart-grid)"
                strokeDasharray="4 4"
              />
            </g>
          ))}
          <polyline
            vectorEffect="non-scaling-stroke"
            points={points}
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          />
          <circle cx="515" cy={y(last.close)} r="3.5" fill="currentColor" />
        </svg>
        <div className="price-scale" aria-hidden="true">
          {ticks.map((v, i) => (
            <small key={i}>
              {v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}
            </small>
          ))}
        </div>
      </div>
      <div className="chart-period">
        <small>{values[0].timestamp.slice(0, 10)}</small>
        <small>{last.timestamp.slice(0, 10)}</small>
      </div>
      <p>Historical observations only; not a guaranteed future price path.</p>
      <details>
        <summary>Show chart values</summary>
        <table>
          <caption>Historical prices</caption>
          <thead>
            <tr>
              <th scope="col">Timestamp</th>
              <th scope="col" className="numeric">
                Close
              </th>
            </tr>
          </thead>
          <tbody>
            {values.map((c) => (
              <tr key={c.timestamp}>
                <td>{c.timestamp}</td>
                <td className="numeric">{c.close}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
