import React from "react";

export const STATE_FLOW = ["submitted", "masked", "triaged", "access_checked", "retrieved", "drafted",
  "awaiting_approval", "approved", "rejected", "escalated", "resolved"];

const STATE_TONE = {
  awaiting_approval: "warn", escalated: "danger", resolved: "ok", rejected: "danger", approved: "ok",
};
const KIND_TONE = {
  answer: "ok", answer_with_ticket: "info", escalation: "warn", refusal: "danger", acknowledgement: "muted",
};

export const label = (s) => (s || "").replaceAll("_", " ");

export function Badge({ children, tone = "muted", title }) {
  return <span className={`badge ${tone}`} title={title}>{children}</span>;
}

export const StateBadge = ({ state }) => <Badge tone={STATE_TONE[state] || "muted"}>{label(state)}</Badge>;
export const KindBadge = ({ kind }) => <Badge tone={KIND_TONE[kind] || "muted"}>{label(kind)}</Badge>;

export function Card({ title, right, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && (
        <header className="card-head">
          <h3>{title}</h3>
          <div>{right}</div>
        </header>
      )}
      {children}
    </section>
  );
}

export function ErrorNote({ error }) {
  return error ? <div className="error">{error}</div> : null;
}

export const time = (iso) => (iso ? new Date(iso).toLocaleString() : "");
