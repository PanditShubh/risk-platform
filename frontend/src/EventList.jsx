import { actionClass, describe, time } from "./format.js";

const CLOSED_AS = { FRAUD: "Closed as fraud", GENUINE: "Closed as genuine" };

export default function EventList({ items, shownId, onPick, isCases }) {
  return (
    <ul>
      {items.map((event) => (
        <li key={event.id}>
          <button
            className={`row ${actionClass(event.action)}`}
            aria-current={event.id === shownId}
            onClick={() => onPick(event)}
          >
            <span className="when">{time(event.ts)}</span>
            <span className="who">
              <strong>{event.customer}</strong>
              <span>{describe(event)}</span>
              {isCases && <span>{CLOSED_AS[event.disposition] ?? "Open"}</span>}
            </span>
            <span className="result">
              <strong>{event.score}</strong>
              <span className="action">{event.action}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
