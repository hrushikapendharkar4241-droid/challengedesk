import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { Card, ErrorNote, label } from "./ui.jsx";

function Bars({ data }) {
  const entries = Object.entries(data || {}).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, v]) => v));
  if (!entries.length) return <p className="empty">No data yet.</p>;
  return (
    <div className="bars">
      {entries.map(([k, v]) => (
        <div key={k} className="bar"><span>{label(k)}</span><i style={{ width: `${(v / max) * 100}%` }} /><b>{v}</b></div>
      ))}
    </div>
  );
}

const Stat = ({ value, name }) => <div className="stat"><strong>{value ?? "—"}</strong><span>{name}</span></div>;

export default function Insights() {
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const load = () => api.insights().then(setD).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);
  if (!d) return <ErrorNote error={error} />;
  const m = d.metrics;
  const rt = m.median_first_response_s;

  return (
    <div className="insights">
      <div className="stats">
        <Stat value={m.total_questions} name="questions" />
        <Stat value={`${Math.round(m.grounded_answer_rate * 100)}%`} name="drafts answered from docs" />
        <Stat value={m.awaiting_approval} name="awaiting review" />
        <Stat value={m.open_tickets} name="open tickets" />
        <Stat value={m.approved_total ? `${m.approved_without_edit}/${m.approved_total}` : "—"} name="approved without edits" />
        <Stat value={rt == null ? "—" : rt < 120 ? `${rt}s` : `${Math.round(rt / 60)}m`} name="median first response" />
      </div>
      <Card title="Daily digest" right={<button className="ghost" onClick={load}>Refresh</button>}>
        <p>{d.summary}</p>
        <p className="small muted">Written by: {d.summary_source}. Numbers always come from code, never from the AI.</p>
      </Card>
      <div className="grid three">
        <Card title="Questions by category"><Bars data={m.by_category} /></Card>
        <Card title="Draft outcomes"><Bars data={m.by_outcome} /></Card>
        <Card title="Why questions were escalated"><Bars data={m.escalation_reasons} /></Card>
      </div>
      <div className="grid two">
        <Card title="Documentation gaps → suggested FAQ entries">
          {d.faq_suggestions.length === 0 ? <p className="empty">No gaps found yet.</p>
            : <ul>{d.faq_suggestions.map((s, i) => <li key={i}>{s}</li>)}</ul>}
        </Card>
        <Card title="Recurring terms">
          <div className="chips">{m.top_terms.map((t) => <span key={t} className="chip">{t}</span>)}</div>
          <p className="small muted">Tickets by kind: {Object.entries(m.tickets_by_kind).map(([k, v]) => `${k} ${v}`).join(" · ") || "none"}</p>
        </Card>
      </div>
    </div>
  );
}
