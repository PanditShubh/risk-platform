import { actionClass, describe, time } from "./format.js";

const MAX = 1000;
const percent = (points) => `${(points / MAX) * 100}%`;

// The 0-1000 track. Thin lines mark where each action begins.
function Track({ bands, children }) {
  return (
    <div className="track">
      {children}
      {bands.filter((b) => b.min > 0).map((b) => (
        <i key={b.min} className="limit" style={{ left: percent(b.min) }} />
      ))}
    </div>
  );
}

export default function Decision({ event, bands, onClose }) {
  const total = event.reasons.reduce((sum, r) => sum + r.points, 0);
  const lowToHigh = [...bands].reverse();
  const isBonus = (reason) => reason.id.startsWith("COR");

  let start = 0;
  const segments = event.reasons.map((r) => {
    const segment = { ...r, from: start, to: Math.min(start + r.points, MAX) };
    start = segment.to;
    return segment;
  });

  return (
    <article className={actionClass(event.action)} data-testid="decision">
      <header className="verdict">
        <div>
          <h2>{event.customer}</h2>
          <p>
            {describe(event)} at {time(event.ts)}
          </p>
        </div>
        <p className="score">
          <strong data-testid="score">{event.score}</strong>
          <span className="action" data-testid="action">{event.action}</span>
        </p>
      </header>

      <div className="scale">
        <Track bands={bands}>
          {segments.filter((s) => s.to > s.from).map((s) => (
            <b
              key={s.id}
              className={isBonus(s) ? "segment bonus" : "segment"}
              style={{ left: percent(s.from), width: percent(s.to - s.from) }}
              title={`${s.reason}: +${s.points}`}
            />
          ))}
        </Track>
        <div className="bands" aria-hidden="true">
          {lowToHigh.map((b, i) => (
            <span key={b.min} style={{ width: percent((lowToHigh[i + 1]?.min ?? MAX) - b.min) }}>
              <em>{b.min}</em>
              {b.action}
            </span>
          ))}
        </div>
      </div>

      <h3>Why this score</h3>
      {event.reasons.length === 0 ? (
        <p>No rule matched this event.</p>
      ) : (
        <ul className="reasons">
          {event.reasons.map((r) => (
            <li key={r.id} className={isBonus(r) ? "bonus" : undefined}>
              <span className="points">+{r.points}</span>
              <span>{r.reason}</span>
              <span className="rule">{r.id}</span>
            </li>
          ))}
        </ul>
      )}
      {total > MAX && <p className="note">The points add up to {total}. The score stops at {MAX}.</p>}

      <h3>Four separate tools or one engine</h3>
      <div className="compare" data-testid="compare">
        {Object.entries(event.standalone).map(([product, alone]) => (
          <div key={product} className={`line ${actionClass(alone.action)}`}>
            <span>{product} alone</span>
            <Track bands={bands}>
              {alone.score > 0 && <b className="segment" style={{ left: 0, width: percent(alone.score) }} />}
            </Track>
            <span className="number">{alone.score}</span>
            <span className="action">{alone.action}</span>
          </div>
        ))}
        <div className={`line engine ${actionClass(event.action)}`}>
          <span>One engine</span>
          <Track bands={bands}>
            {event.score > 0 && <b className="segment bonus" style={{ left: 0, width: percent(event.score) }} />}
          </Track>
          <span className="number">{event.score}</span>
          <span className="action">{event.action}</span>
        </div>
      </div>

      {event.case_id && (
        <footer className="case">
          <h3>Case {event.case_id}</h3>
          {event.case_status === "OPEN" ? (
            <>
              <p>What did the investigation find?</p>
              <button onClick={() => onClose(event.case_id, "FRAUD")}>Close as fraud</button>
              <button onClick={() => onClose(event.case_id, "GENUINE")}>Close as genuine</button>
            </>
          ) : (
            <p>Closed as {event.disposition.toLowerCase()}.</p>
          )}
        </footer>
      )}
    </article>
  );
}
