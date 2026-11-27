import React, { useEffect, useState } from "react";
import { api, setSupportToken } from "./api.js";
import Portal from "./Portal.jsx";
import Desk from "./Desk.jsx";
import Insights from "./Insights.jsx";
import Agents from "./Agents.jsx";

const TABS = [
  { id: "portal", label: "Participant portal" },
  { id: "desk", label: "Support desk" },
  { id: "insights", label: "Insights" },
  { id: "agents", label: "Agents & governance" },
];

export default function App() {
  const [tab, setTab] = useState("portal");
  const [health, setHealth] = useState(null);
  const [token, setToken] = useState("support-demo-token");
  const [reviewer, setReviewer] = useState("support");

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth({ ok: false })); }, []);
  useEffect(() => setSupportToken(token), [token]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">◆</span>
          <div>
            <strong>ChallengeDesk</strong>
            <small>Agentic support desk for an AI build challenge · demo project</small>
          </div>
        </div>
        <nav>
          {TABS.map((t) => (
            <button key={t.id} className={tab === t.id ? "tab active" : "tab"} onClick={() => setTab(t.id)}>{t.label}</button>
          ))}
        </nav>
        <div className="env">
          {health && (
            <span className={`dot ${health.ok ? "on" : "off"}`}>
              {health.ok ? `AI: ${health.llm_provider}${health.llm_provider === "offline" ? " (rule-based)" : ` · ${health.llm_model}`}` : "backend offline"}
            </span>
          )}
          {tab !== "portal" && (
            <>
              <label className="minilabel">Your name
                <input className="mini" name="reviewer" autoComplete="off" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
              </label>
              <label className="minilabel">Support token
                <input className="mini" name="support-token" autoComplete="off" spellCheck={false} value={token} onChange={(e) => setToken(e.target.value)} />
              </label>
            </>
          )}
        </div>
      </header>
      <main>
        {tab === "portal" && <Portal />}
        {tab === "desk" && <Desk reviewer={reviewer} />}
        {tab === "insights" && <Insights />}
        {tab === "agents" && <Agents />}
      </main>
      <footer>Fictional demo data. Not affiliated with any real company or competition.</footer>
    </div>
  );
}
