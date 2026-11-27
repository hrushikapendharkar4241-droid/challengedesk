import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import QuestionDetail from "./QuestionDetail.jsx";
import { Badge, ErrorNote, KindBadge, StateBadge, label } from "./ui.jsx";

const FILTERS = ["awaiting_approval", "escalated", "resolved", ""];

export default function Desk({ reviewer }) {
  const [filter, setFilter] = useState("awaiting_approval");
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");

  const load = () => api.list(filter).then((r) => { setItems(r); setError(""); }).catch((e) => setError(e.message));
  useEffect(() => { load(); }, [filter]);

  return (
    <div className="desk">
      <aside className="queue">
        <div className="filters">
          {FILTERS.map((f) => (
            <button key={f || "all"} className={filter === f ? "tab active" : "tab"} onClick={() => setFilter(f)}>{f ? label(f) : "all"}</button>
          ))}
          <button className="ghost" onClick={load}>↻</button>
        </div>
        <ErrorNote error={error} />
        {items.length === 0 && !error && <p className="empty">Nothing here.</p>}
        {items.map((q) => (
          <button key={q.id} className={`qitem ${selected === q.id ? "sel" : ""}`} onClick={() => setSelected(q.id)}>
            <div className="qtop"><strong>{q.subject}</strong>{q.urgency === "high" && <Badge tone="danger">high</Badge>}</div>
            <div className="qmeta">
              <span>{q.participant_email}</span>
            </div>
            <div className="qmeta">
              <Badge>{label(q.category)}</Badge>
              {q.outcome && <KindBadge kind={q.outcome} />}
              <StateBadge state={q.state} />
              {q.flags?.length > 0 && <Badge tone="danger">⚑ flagged</Badge>}
            </div>
          </button>
        ))}
      </aside>
      <section className="detail">
        {selected ? <QuestionDetail id={selected} reviewer={reviewer} onChange={load} />
          : <p className="empty big">Select a question to see its full lifecycle.</p>}
      </section>
    </div>
  );
}
