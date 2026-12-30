import { Icon } from "./Icon";

// Decorative contours, independent of market observations.
function Contours() {
  return (
    <svg className="contours" viewBox="0 0 400 148" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">
          <path d="M32 0H0V32" fill="none" stroke="currentColor" strokeOpacity=".18" />
        </pattern>
      </defs>
      <rect width="400" height="148" fill="url(#grid)" />
      {Array.from({ length: 37 }, (_, i) => {
        const t = i / 36;
        return (
          <path
            key={i}
            d={`M-10 ${76 + 60 * t} C65 ${96 - 95 * t} 70 ${8 + 142 * t} 150 ${62 + 49 * t} S255 ${-60 + 255 * t} 340 ${45 + 54 * t} Q375 ${84 + 31 * t} 415 ${48 + 24 * t}`}
            stroke="currentColor"
            fill="none"
            strokeWidth=".85"
            opacity={0.85 - 0.68 * t}
          />
        );
      })}
      <g stroke="currentColor" fill="var(--surface-card)">
        {[
          [64, 64],
          [224, 64],
          [320, 32],
          [352, 96],
        ].map(([x, y]) => (
          <circle key={x} cx={x} cy={y} r="2.6" />
        ))}
      </g>
    </svg>
  );
}
const areas = [
  ["bars", "Fundamentals", "Financial statements and key ratios"],
  ["trend", "Market activity", "Price history and technical indicators"],
  ["file", "Company filings", "Reported figures and filing dates"],
  ["news", "News & events", "Recent headlines and catalysts"],
] as const;
export function ResearchCoverage() {
  return (
    <aside className="card coverage" aria-label="Research coverage">
      <Contours />
      <div>
        <h2>
          <Icon name="layers" />
          Research coverage
        </h2>
        <ul>
          {areas.map(([icon, title, detail]) => (
            <li key={title}>
              <Icon name={icon} />
              <div>
                <strong>{title}</strong>
                <small>{detail}</small>
              </div>
            </li>
          ))}
        </ul>
        <p>Coverage depends on your question and available sources.</p>
      </div>
    </aside>
  );
}
