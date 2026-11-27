import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { Badge, Card, ErrorNote, KindBadge, StateBadge, label, time } from "./ui.jsx";

const PATH = ["submitted", "masked", "triaged", "access_checked", "retrieved", "drafted", "awaiting_approval", "approved", "rejected", "escalated", "resolved"];

function Highlight({ text, quote }) {
  const flat = text.replace(/\s+/g, " ");
  const q = (quote || "").replace(/\s+/g, " ").replace(/[.\s]+$/, "");
  const i = q ? flat.toLowerCase().indexOf(q.toLowerCase()) : -1;
  if (i < 0) return <span>{flat}</span>;
  return <span>{flat.slice(0, i)}<mark>{flat.slice(i, i + q.length)}</mark>{flat.slice(i + q.length)}</span>;
}

function Lifecycle({ events, state }) {
  const visited = new Set(events.map((e) => e.to_state).filter(Boolean));
  const shown = PATH.filter((s) => visited.has(s) || !["access_checked", "rejected", "approved", "escalated"].includes(s));
  return (
    <ol className="lifecycle">
      {shown.map((s) => (
        <li key={s} className={`${visited.has(s) ? "done" : ""} ${s === state ? "current" : ""}`}>{label(s)}</li>
      ))}
    </ol>
  );
}

export default function QuestionDetail({ id, reviewer, onChange }) {
  const [q, setQ] = useState(null);
  const [reply, setReply] = useState("");
  const [reason, setReason] = useState("");
  const [direct, setDirect] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => api.get(id).then((d) => { setQ(d); setReply(d.draft?.human_edit?.final_reply || d.draft?.reply || ""); setError(""); })
    .catch((e) => setError(e.message));
  useEffect(() => { setQ(null); setReason(""); setDirect(""); load(); }, [id]);

  const act = async (fn) => {
    setBusy(true); setError("");
    try { await fn(); await load(); onChange(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  if (!q) return error ? <ErrorNote error={error} /> : <p className="empty">Loading…</p>;
  const d = q.draft || {};
  const passages = q.retrieval?.passages || [];
  const cited = new Set((d.citations || []).map((c) => c.chunk_id));
  const quoteFor = (cid) => (d.citations || []).find((c) => c.chunk_id === cid)?.quote;
  const pending = q.state === "awaiting_approval";

  return (
    <div className="qdetail">
      <div className="dhead">
        <div>
          <h2>{q.subject}</h2>
          <div className="qmeta">
            <span>{q.participant_email}</span><span>· {time(q.created_at)}</span><span>· {q.id}</span>
          </div>
        </div>
        <StateBadge state={q.state} />
      </div>
      <Lifecycle events={q.events} state={q.state} />
      <ErrorNote error={error} />

      <div className="grid two">
        <Card title="1 · Participant message (PII-masked)">
          <p className="msg">{q.masked_text}</p>
          {q.pii_found.length > 0 && (
            <p className="small">Masked before any AI saw it: {q.pii_found.map((p, i) => <Badge key={i} tone="info">{p.kind}</Badge>)}</p>
          )}
          {q.flags.length > 0 && (
            <div className="flagbox">
              {q.flags.map((f, i) => <div key={i}>⚑ <strong>{label(f.type)}</strong> — matched “{f.match}”</div>)}
            </div>
          )}
        </Card>
        <Card title="2 · Triage">
          <div className="kv">
            <span>Category</span><Badge>{label(q.triage?.category)}</Badge>
            <span>Urgency</span><Badge tone={q.urgency === "high" ? "danger" : "muted"}>{q.urgency}</Badge>
            <span>Decided by</span><span>{q.triage?.source === "llm" ? `AI (${q.triage.model})` : "rule-based fallback"}</span>
          </div>
          {q.triage?.fallback_reason && <p className="small warn-text">Fallback because: {q.triage.fallback_reason}</p>}
          <p className="small muted">{q.triage?.reason}</p>
        </Card>
      </div>

      {q.access && (
        <Card title="3 · Access check (deterministic — no AI)">
          <div className="kv">
            <span>Diagnosis</span><Badge tone={q.access.diagnosis === "active" ? "ok" : "warn"}>{label(q.access.diagnosis)}</Badge>
            <span>Next action</span><span>{label(q.access.action)}</span>
          </div>
          <p className="small">{q.access.summary}</p>
        </Card>
      )}

      {q.retrieval && (
        <Card title="4 · Documentation search"
          right={<span className="small">best {q.retrieval.best_score} · threshold {q.retrieval.threshold}</span>}>
          <p className="small muted">Query: “{q.retrieval.query}”</p>
          {passages.length === 0 && <p className="empty">No matching passages.</p>}
          {passages.map((p) => (
            <div key={p.chunk_id} className={`passage ${cited.has(p.chunk_id) ? "cited" : ""}`}>
              <div className="phead">
                <span><strong>{p.doc_title}</strong> › {p.section} <code>{p.chunk_id}</code></span>
                <span className="scorebar"><span className="track"><i style={{ width: `${Math.min(100, p.score * 100)}%` }} className={p.score >= q.retrieval.threshold ? "pass" : "fail"} /></span>{p.score}</span>
              </div>
              {cited.has(p.chunk_id) && <p className="ptext"><Highlight text={p.text} quote={quoteFor(p.chunk_id)} /></p>}
            </div>
          ))}
        </Card>
      )}

      <Card title="5 · Drafted response" right={<KindBadge kind={d.kind} />}>
        <p className="small muted">Generated by {d.generated_by}</p>
        {d.reasons?.length > 0 && <ul className="reasons">{d.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
        {(d.citations || []).length > 0 && (
          <p className="small">Citations verified in code: {d.citations.map((c) => <Badge key={c.chunk_id} tone="ok raw">✓ {c.chunk_id}</Badge>)}</p>
        )}
        <div className="draftlabel">AI draft (generated automatically)</div>
        <div className="draftbox">{d.reply}</div>
        {pending && (
          <>
            <div className="draftlabel">Your reply: edit if needed, then approve</div>
            <textarea rows={5} value={reply} onChange={(e) => setReply(e.target.value)} aria-label="Reply to send" />
          </>
        )}
        {!pending && d.human_edit && (
          <>
            <div className="draftlabel">Sent reply · edited by {d.human_edit.reviewer} <Badge tone="warn">edited, not citation-checked</Badge></div>
            <div className="draftbox edited">{d.human_edit.final_reply}</div>
          </>
        )}
        {!pending && !d.human_edit && q.replies.length > 0 && <p className="small muted">Sent exactly as drafted.</p>}
        {d.ticket && (
          <details className="ticket" open>
            <summary>Proposed ticket · <Badge tone="info">{d.ticket.kind}</Badge> {d.ticket.title}</summary>
            <pre>{d.ticket.summary}</pre>
            <small className="muted">Created only if you approve.</small>
          </details>
        )}
        {pending && (
          <div className="actions">
            <button className="primary" disabled={busy} onClick={() => act(() => api.approve(id, reviewer, reply))}>
              {reply !== d.reply ? "Approve edited reply" : "Approve & send"}
            </button>
            <input placeholder="Reason for rejecting…" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="danger" disabled={busy || reason.trim().length < 3} onClick={() => act(() => api.reject(id, reviewer, reason))}>Reject & escalate</button>
          </div>
        )}
      </Card>

      {(q.replies.length > 0 || q.tickets.length > 0 || q.state === "escalated") && (
        <div className="grid two">
          <Card title="6 · Sent to participant">
            {q.replies.length === 0 && <p className="empty">Nothing sent yet.</p>}
            {q.replies.map((r) => <div key={r.id} className="reply"><small>{r.author} · {time(r.created_at)}</small><p>{r.body}</p></div>)}
            {q.state === "escalated" && (
              <div className="actions">
                <textarea rows={3} placeholder="Write a reply as a support team member…" value={direct} onChange={(e) => setDirect(e.target.value)} />
                <button disabled={busy || direct.trim().length < 3} onClick={() => act(async () => { await api.reply(id, reviewer, direct); setDirect(""); })}>Send reply</button>
              </div>
            )}
          </Card>
          <Card title="7 · Tickets">
            {q.tickets.length === 0 && <p className="empty">No tickets.</p>}
            {q.tickets.map((t) => (
              <div key={t.id} className="tk">
                <div><code>{t.id}</code> <Badge tone="info">{t.kind}</Badge> <Badge>{t.priority}</Badge> <Badge tone={t.status === "open" ? "warn" : "ok"}>{t.status}</Badge></div>
                <p className="small">{t.title}</p>
                {t.status === "open" && <button className="ghost" disabled={busy} onClick={() => act(() => api.closeTicket(t.id, reviewer))}>Close ticket</button>}
              </div>
            ))}
          </Card>
        </div>
      )}

      <Card title="Audit trail (every step, who did it, and why)">
        <table className="timeline">
          <thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>State</th><th>Detail</th></tr></thead>
          <tbody>
            {q.events.map((e) => (
              <tr key={e.id} className={e.action === "tool_denied" ? "denied" : ""}>
                <td>{new Date(e.ts).toLocaleTimeString()}</td>
                <td><code>{e.actor}</code></td>
                <td>{label(e.action)}</td>
                <td>{e.to_state ? label(e.to_state) : "—"}</td>
                <td className="small">{Object.keys(e.detail || {}).length ? JSON.stringify(e.detail) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
