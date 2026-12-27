import { api } from "./api.js";
import { describeApproval, clock, isToday, readActivity, shorten } from "./overview.js";
import { planTitle } from "./plans.js";
import { button, byId, emptyNote, make, plural } from "./ui.js";

// Nothing is stored on the server: the list is rebuilt from approvals, missions and
// scheduled tasks, and this browser remembers what was already read.
const READ_KEY = "valko-notifications-read";
const VERSION_KEY = "valko-seen-version";
const DAY = 86400000;
const KEPT_DAYS = 7;
const MAX_SHOWN = 20;

function load(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) || fallback;
  } catch {
    return fallback;
  }
}

function missionNotice(mission) {
  const title = {
    completed: ["Mission terminée", "good"], failed: ["Mission en échec", "bad"], timed_out: ["Mission hors délai", "bad"],
    waiting_approval: ["Une mission attend votre accord", "warn"],
    waiting_reconciliation: ["Une mission est à vérifier", "warn"]
  }[mission.status];
  return title && {
    key: "mission:" + mission.id + ":" + mission.status, date: mission.updated_at, title: title[0], tone: title[1],
    detail: shorten(mission.goal), view: "missions", target: mission.id
  };
}

function taskNotice(task) {
  return task.last_run_at && task.status !== "running" && {
    key: "task:" + task.id + ":" + task.last_run_at, date: task.last_run_at,
    title: task.last_error ? "Tâche planifiée en échec" : "Tâche planifiée terminée", tone: task.last_error ? "bad" : "good",
    detail: shorten(task.message) + (task.last_error ? ". " + task.last_error : ""), view: "missions"
  };
}

export function initNotifications({ open, onApprovals }) {
  const toggle = byId("notifications-toggle");
  const panel = byId("notifications-panel");
  const state = load(READ_KEY, null) || { since: Date.now() - DAY, keys: [] };
  let notices = [];
  let ticket = 0;
  let drawn = "";

  const isRead = (notice) => state.keys.includes(notice.key) || (!notice.pending && Date.parse(notice.date) <= state.since);

  function save() {
    // Keys of notices that no longer exist are dropped, so the list cannot grow.
    state.keys = state.keys.filter((key) => notices.some((notice) => notice.key === key));
    localStorage.setItem(READ_KEY, JSON.stringify(state));
  }

  function markRead(read) {
    for (const notice of read) if (!isRead(notice)) state.keys.push(notice.key);
    save();
    render();
  }

  function show(visible) {
    panel.hidden = !visible;
    toggle.setAttribute("aria-expanded", String(visible));
    if (visible) refresh();
  }

  function render() {
    const unread = notices.filter((notice) => !isRead(notice)).length;
    const signature = JSON.stringify([notices, state]);
    if (signature === drawn) return;
    drawn = signature;
    byId("notifications-count").textContent = unread > 9 ? "9+" : String(unread);
    byId("notifications-count").hidden = !unread;
    toggle.setAttribute("aria-label", "Notifications" + (unread ? ", " + plural(unread, "non lue", "non lues") : ""));
    byId("notifications-read").hidden = !unread;
    const list = byId("notification-list");
    list.replaceChildren();
    if (!notices.length) list.append(emptyNote("Rien de nouveau. Les accords à donner, les missions et les tâches apparaîtront ici."));
    for (const notice of notices) {
      const row = button("", "notification" + (isRead(notice) ? "" : " unread"), () => {
        markRead([notice]);
        show(false);
        open(notice.view, notice.target);
      });
      const text = make("span", "notification-text");
      text.append(make("strong", "", notice.title), make("span", "", notice.detail));
      const time = isToday(notice.date) ? clock(notice.date)
        : new Date(notice.date).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
      row.append(make("i", "mark " + notice.tone), text, make("time", "", time));
      list.append(row);
    }
  }

  async function refresh() {
    const current = ++ticket;
    const data = await readActivity();
    if (current !== ticket) return;
    onApprovals(data.approvals ? data.approvals.length : 0);
    // An unreachable server says nothing about what was already listed.
    if (!data.approvals && !data.missions && !data.tasks) return;
    const oldest = Date.now() - KEPT_DAYS * DAY;
    notices = [
      ...(data.approvals || []).map((item) => {
        const { who, wish } = describeApproval(item, data.agents);
        return { key: "approval:" + item.request_id, date: item.created_at, title: who + " attend votre accord", tone: "warn", detail: wish, view: "security", pending: true };
      }),
      ...(data.plans || []).filter((plan) => plan.status === "pending").map((plan) => ({
        key: "plan:" + plan.id, date: plan.created_at, title: "Un rangement attend votre accord", tone: "warn", detail: planTitle(plan), view: "home", pending: true
      })),
      ...(data.missions || []).map(missionNotice),
      ...(data.tasks || []).map(taskNotice),
      load(VERSION_KEY, null)?.notice
    ]
      .filter((notice) => notice && Date.parse(notice.date) > oldest)
      .sort((a, b) => Date.parse(b.date) - Date.parse(a.date))
      .slice(0, MAX_SHOWN);
    render();
  }

  async function noticeNewVersion() {
    try {
      const { version } = await api.health();
      if (!version || load(VERSION_KEY, null)?.version === version) return;
      localStorage.setItem(VERSION_KEY, JSON.stringify({
        version,
        notice: { key: "version:" + version, date: new Date().toISOString(), title: "Valko " + version + " est installé", tone: "", detail: "Cette version est maintenant ouverte.", view: "home" }
      }));
    } catch {
      // The status line of the sidebar already reports an unreachable server.
    }
  }

  toggle.addEventListener("click", () => show(panel.hidden));
  byId("notifications-read").addEventListener("click", () => {
    markRead(notices);
    toggle.focus();
  });
  document.addEventListener("click", (event) => {
    // A redrawn row is already detached here: composedPath still knows where the click was.
    if (!panel.hidden && !event.composedPath().includes(byId("notifications"))) show(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || panel.hidden) return;
    show(false);
    toggle.focus();
  });

  noticeNewVersion().then(refresh);
  return { refresh };
}
