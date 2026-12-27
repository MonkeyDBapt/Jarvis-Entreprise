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
  async sendRequest(body, onDelta) {
    const init = json("POST", body);
    init.headers.Accept = "application/x-ndjson";
    const response = await fetch("/v1/requests", { ...init, credentials: "same-origin" });
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      throw new Error(payload?.error || "La requête a échoué (HTTP " + response.status + ").");
    }
    // One JSON object per line: pieces of the answer, then the full result.
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    let result = null;
    for (;;) {
      const { value, done } = await reader.read();
      buffer += value || "";
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const item = JSON.parse(line);
        if ("delta" in item) onDelta(item.delta);
        else result = item;
      }
      if (done) break;
    }
    if (!result) throw new Error("La connexion avec Valko a été coupée avant la fin de la réponse.");
    return result;
  },
  cancelRequest(id) {
    return request("/v1/requests/" + encodeURIComponent(id) + "/cancel", { method: "POST" });
  },
  checkUpdates() {
    return request("/v1/updates");
  },
  installUpdate() {
    return request("/v1/updates/install", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  },
  updateStatus() {
    return request("/v1/updates/status");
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
  addModel(name) {
    return request("/v1/models", json("POST", { name }));
  },
  removeModel(id) {
    return request("/v1/models/" + encodeURIComponent(id), { method: "DELETE" });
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
  tasks() {
    return request("/v1/tasks");
  },
  createTask(body) {
    return request("/v1/tasks", json("POST", body));
  },
  changeTask(id, action) {
    return request("/v1/tasks/" + encodeURIComponent(id) + "/" + action, { method: "POST" });
  },
  deleteTask(id) {
    return request("/v1/tasks/" + encodeURIComponent(id), { method: "DELETE" });
  },
  missions(limit = 100) {
    return request("/v1/missions?limit=" + encodeURIComponent(limit));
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
  skills() {
    return request("/v1/skills");
  },
  saveFolders(folders) {
    return request("/v1/skills/folders", json("POST", { folders }));
  },
  connectMail(body) {
    return request("/v1/skills/mail", json("POST", body));
  },
  startMicrosoft(address) {
    return request("/v1/skills/mail/microsoft", json("POST", { address }));
  },
  finishMicrosoft() {
    return request("/v1/skills/mail/microsoft/finish", { method: "POST" });
  },
  disconnectMail() {
    return request("/v1/skills/mail", { method: "DELETE" });
  },
  decidePlan(id, action) {
    return request("/v1/skills/plans/" + encodeURIComponent(id) + "/" + action, { method: "POST" });
  },
  system() {
    return request("/v1/system");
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
  synthesize(text, options, signal) {
    return request("/v1/voice/synthesize", { ...json("POST", { text, ...options }), signal });
  },
  transcribe(audio) {
    return request("/v1/voice/transcribe", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: audio });
  }
};
