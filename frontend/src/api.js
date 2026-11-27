// Tiny fetch wrapper. Support calls send the X-Support-Token header.
let supportToken = "support-demo-token";
export const setSupportToken = (t) => (supportToken = t);

async function call(path, { method = "GET", body, support = false } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (support) headers["X-Support-Token"] = supportToken;
  const res = await fetch(`/api${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  health: () => call("/health"),
  submit: (q) => call("/questions", { method: "POST", body: q }),
  myQuestions: (email) => call(`/participant/questions?email=${encodeURIComponent(email)}`),
  list: (state) => call(`/support/questions${state ? `?state=${state}` : ""}`, { support: true }),
  get: (id) => call(`/support/questions/${id}`, { support: true }),
  approve: (id, reviewer, reply) => call(`/support/questions/${id}/approve`, { method: "POST", body: { reviewer, reply }, support: true }),
  reject: (id, reviewer, reason) => call(`/support/questions/${id}/reject`, { method: "POST", body: { reviewer, reason }, support: true }),
  reply: (id, reviewer, body) => call(`/support/questions/${id}/reply`, { method: "POST", body: { reviewer, body }, support: true }),
  closeTicket: (id, reviewer) => call(`/support/tickets/${id}/close`, { method: "POST", body: { reviewer }, support: true }),
  insights: () => call("/support/insights", { support: true }),
  participants: () => call("/support/participants", { support: true }),
  agents: () => call("/support/agents", { support: true }),
};
