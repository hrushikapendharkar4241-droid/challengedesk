import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { Badge, Card, ErrorNote, label } from "./ui.jsx";

export default function Agents() {
  const [d, setD] = useState(null);
  const [people, setPeople] = useState([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api.agents().then(setD).catch((e) => setError(e.message));
    api.participants().then(setPeople).catch(() => {});
  }, []);
  if (!d) return <ErrorNote error={error} />;

  return (
    <div>
      <p className="lead">
        Each agent is defined declaratively in <code>backend/agents/*.yaml</code>. AI is used only where reasoning helps
        (triage, drafting, summaries). Access checks, PII masking, tickets and permissions are deterministic code, and an
        agent can only call the tools listed for it.
      </p>
      <div className="grid three">
        {d.agents.map((a) => (
          <Card key={a.name} title={a.name} right={<Badge tone={a.type === "llm" ? "info" : "muted"}>{a.type === "llm" ? "AI + fallback" : "deterministic"}</Badge>}>
            <p className="small"><strong>Intent:</strong> {a.intent}</p>
            <p className="small"><strong>Objective:</strong> {a.objective}</p>
            <p className="small"><strong>Allowed tools:</strong> {a.allowed_tools.length ? a.allowed_tools.map((t) => <code key={t}>{t}</code>) : <em>none</em>}</p>
            <details><summary className="small">Guardrails</summary><ul className="small">{a.guardrails.map((g, i) => <li key={i}>{g}</li>)}</ul></details>
          </Card>
        ))}
      </div>
      <div className="grid two">
        <Card title="Lifecycle state machine (allowed transitions)">
          <table className="timeline">
            <tbody>{Object.entries(d.lifecycle).map(([s, next]) => (
              <tr key={s}><td><code>{s}</code></td><td>→ {next.length ? next.map((n) => <code key={n}>{n}</code>) : <em>terminal</em>}</td></tr>
            ))}</tbody>
          </table>
        </Card>
        <Card title="Simulated participant registry">
          <table className="timeline">
            <thead><tr><th>Email</th><th>Team</th><th>Registered</th><th>Access</th><th>Status</th></tr></thead>
            <tbody>{people.map((p) => (
              <tr key={p.email}><td>{p.email}</td><td>{p.team}</td><td>{p.registered ? "yes" : "no"}</td><td>{p.access_provisioned ? "yes" : "no"}</td><td>{label(p.status)}</td></tr>
            ))}</tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
