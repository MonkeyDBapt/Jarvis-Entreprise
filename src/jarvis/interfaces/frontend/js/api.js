const DEFAULT_HEADERS = { Accept: "application/json" };

async function request(path, options = {}) {
  const headers = { ...DEFAULT_HEADERS, ...(options.headers || {}) };
  const init = { ...options, headers, credentials: "same-origin" };
  const response = await fetch(path, init);
  const contentType = response.headers.get("Content-Type") || "";
  let payload = null;
  if (contentType.includes("application/json")) {
    payload = await response.json();
  } else if (response.ok) {
    payload = await response.blob();
  }
  if (!response.ok) {
    const message = payload && typeof payload.error === "string"
      ? payload.error
      : "La requête a échoué (HTTP " + response.status + ").";
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return payload;
}

function json(method, body) {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const api = {
  get(path) {
    return request(path);
  },
  post(path, body) {
    return request(path, json("POST", body));
  },
  put(path, body) {
    return request(path, json("PUT", body));
  },
  delete(path) {
    return request(path, { method: "DELETE" });
  },
  health() {
    return request("/health");
  },
  ready() {
    return request("/ready");
  },
  sendRequest(body) {
    return request("/v1/requests", json("POST", body));
  },
  sessions() {
    return request("/v1/sessions");
  },
  sessionMessages(id) {
    return request("/v1/sessions/" + encodeURIComponent(id) + "/messages");
  },
  models() {
    return request("/v1/models");
  },
  agents() {
    return request("/v1/agents");
  },
  agentProfiles() {
    return request("/v1/agents/manage");
  },
  saveAgentProfiles(agents) {
    return request("/v1/agents/manage", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ agents }) });
  },
  organization() {
    return request("/v1/organization");
  },
  saveOrganization(poles) {
    return request("/v1/organization", json("POST", { poles }));
  },
  missions() {
    return request("/v1/missions?limit=100");
  },
  mission(id) {
    return request("/v1/missions/" + encodeURIComponent(id));
  },
  missionEvents(id) {
    return request("/v1/missions/" + encodeURIComponent(id) + "/events");
  },
  cancelMission(id) {
    return request("/v1/missions/" + encodeURIComponent(id) + "/cancel", { method: "POST" });
  },
  resumeMission(id) {
    return request("/v1/missions/" + encodeURIComponent(id) + "/resume", { method: "POST" });
  },
  resources() {
    return request("/v1/resources");
  },
  toolProfiles() {
    return request("/v1/tools/manage");
  },
  saveToolProfiles(tools) {
    return request("/v1/tools/manage", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tools }) });
  },
  services() {
    return request("/v1/services");
  },
  approvals(status = "pending") {
    return request("/v1/security/approvals?status=" + encodeURIComponent(status));
  },
  grants() {
    return request("/v1/security/grants");
  },
  audit(limit = 100) {
    return request("/v1/security/audit?limit=" + encodeURIComponent(limit));
  },
  decideApproval(id, body) {
    return request("/v1/security/approvals/" + encodeURIComponent(id) + "/decision", json("POST", body));
  },
  createGrant(body) {
    return request("/v1/security/grants", json("POST", body));
  },
  revokeGrant(grant) {
    const query = new URLSearchParams({
      subject_type: grant.subject_type,
      subject_id: grant.subject_id,
      action: grant.action,
      resource: grant.resource,
      scope: grant.scope
    });
    return request("/v1/security/grants?" + query.toString(), { method: "DELETE" });
  },
  memories(userId, projectId) {
    const query = new URLSearchParams({ user_id: userId });
    if (projectId) query.set("project_id", projectId);
    return request("/v1/memories?" + query.toString());
  },
  saveMemory(body) {
    return request("/v1/memories", json("POST", body));
  },
  forgetMemory(id, userId, projectId) {
    const query = new URLSearchParams({ user_id: userId });
    if (projectId) query.set("project_id", projectId);
    return request("/v1/memories/" + encodeURIComponent(id) + "?" + query.toString(), { method: "DELETE" });
  },
  exportMemories(userId) {
    return request("/v1/memories/export?user_id=" + encodeURIComponent(userId));
  },
  deleteMemories(userId, projectId) {
    const query = new URLSearchParams({ user_id: userId, confirm: "true", scope: projectId ? "project" : "profile" });
    if (projectId) query.set("project_id", projectId);
    return request("/v1/memories?" + query.toString(), { method: "DELETE" });
  },
  voiceStatus() {
    return request("/v1/voice/status");
  },
  synthesize(text) {
    return request("/v1/voice/synthesize", json("POST", { text }));
  },
  transcribe(audio) {
    return request("/v1/voice/transcribe", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: audio });
  }
};
