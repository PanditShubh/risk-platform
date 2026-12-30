import { useCallback, useEffect, useState } from "react";
import * as api from "./api.js";
import EventList from "./EventList.jsx";
import Decision from "./Decision.jsx";

const LIVE_SPEED_MS = 2000;

export default function App() {
  const [config, setConfig] = useState(null);
  const [view, setView] = useState("feed"); // "feed" or "cases"
  const [events, setEvents] = useState([]);
  const [cases, setCases] = useState([]);
  const [picked, setPicked] = useState(null); // null means: follow the newest event
  const [live, setLive] = useState(false);
  const [error, setError] = useState(false);

  const refresh = useCallback(async () => {
    const [newEvents, newCases] = await Promise.all([api.getEvents(), api.getCases()]);
    setEvents(newEvents);
    setCases(newCases);
  }, []);

  // Runs one action, reloads the lists, and shows a message if the server is down.
  const run = useCallback(
    async (action) => {
      try {
        const result = await action();
        await refresh();
        setError(false);
        return result;
      } catch {
        setError(true);
        setLive(false);
      }
    },
    [refresh]
  );

  useEffect(() => {
    run(async () => setConfig(await api.getConfig()));
  }, [run]);

  useEffect(() => {
    if (!live) return;
    const timer = setInterval(() => run(api.simulate), LIVE_SPEED_MS);
    return () => clearInterval(timer);
  }, [live, run]);

  async function playScenario(name) {
    const event = await run(() => api.runScenario(name));
    if (!event) return;
    setView("feed");
    setPicked(event);
  }

  async function startOver() {
    setLive(false);
    await run(api.reset);
    setPicked(null);
  }

  async function closeCase(id, disposition) {
    const event = await run(() => api.closeCase(id, disposition));
    if (event) setPicked(event);
  }

  function switchView(next) {
    setView(next);
    setPicked(null);
  }

  const openCases = cases.filter((c) => c.case_status === "OPEN").length;
  const list = view === "feed" ? events : cases;
  const shown = picked ?? list[0];

  return (
    <>
      <header className="top">
        <h1>Integrated Risk Platform</h1>
        <nav aria-label="Views">
          <button aria-pressed={view === "feed"} onClick={() => switchView("feed")}>
            Live feed
          </button>
          <button aria-pressed={view === "cases"} onClick={() => switchView("cases")}>
            Cases ({openCases} open)
          </button>
        </nav>
        <p className="simulated">Simulated data</p>
        <button className="quiet" onClick={startOver}>
          Clear all events
        </button>
      </header>

      <div className="controls">
        <button className="primary" onClick={() => setLive(!live)}>
          {live ? "Pause live events" : "Start live events"}
        </button>
        <div className="scenarios" role="group" aria-label="Run a scenario">
          <span>Run a scenario</span>
          {config?.scenarios.map((name) => (
            <button key={name} onClick={() => playScenario(name)}>
              {name}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p className="error" role="alert">
          The risk engine is not responding. Check that the Python server is running on port 8000,
          then try again.
        </p>
      )}

      <main>
        <section className="list" aria-label={view === "feed" ? "Events" : "Cases"}>
          {view === "feed" && picked && events.length > 0 && (
            <button className="follow" onClick={() => setPicked(null)}>
              Show the newest event
            </button>
          )}
          <EventList items={list} shownId={shown?.id} onPick={setPicked} isCases={view === "cases"} />
        </section>
        <section className="detail" aria-label="Decision">
          {shown && config ? (
            <Decision event={shown} bands={config.bands} onClose={closeCase} />
          ) : (
            <div className="empty">
              <h2>{view === "feed" ? "No events yet" : "No cases yet"}</h2>
              <p>
                {view === "feed"
                  ? "Start live events, or run the scam call scenario to see a payment get blocked."
                  : "Alerts, holds and blocks open a case here. Run the scam call scenario to create one."}
              </p>
            </div>
          )}
        </section>
      </main>
    </>
  );
}
