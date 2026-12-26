// Helpers shared by every view.

export const byId = (id) => document.getElementById(id);

export function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

export function button(label, className, onClick) {
  const node = make("button", className, label);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

export function icon(name) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-" + name);
  node.setAttribute("class", "icon");
  node.setAttribute("aria-hidden", "true");
  node.append(use);
  return node;
}

export function formatDate(value) {
  if (!value) return "date inconnue";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return parsed.toLocaleString("fr-FR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function plural(count, singular, pluralForm) {
  return count + " " + (count > 1 ? pluralForm || singular + "s" : singular);
}

export function setStatus(id, message, isError = false) {
  const node = byId(id);
  node.textContent = message;
  node.classList.toggle("error", isError);
  node.hidden = !message;
}

// One line of a list: title, optional badge, details, and actions on the right.
export function listItem({ title, badge, tone, lines = [], actions = [] }) {
  const row = make("div", "stack-item");
  const text = make("div", "stack-text");
  const heading = make("div", "stack-title");
  heading.append(make("strong", "", title));
  if (badge) heading.append(make("span", "badge" + (tone ? " " + tone : ""), badge));
  text.append(heading);
  for (const line of lines.filter(Boolean)) text.append(make("p", "", line));
  row.append(text);
  if (actions.length) {
    const group = make("div", "row-actions");
    group.append(...actions);
    row.append(group);
  }
  return row;
}

export function emptyNote(message) {
  return make("p", "empty-note", message);
}

export function toast(message, isError = false) {
  const item = make("div", "toast" + (isError ? " error" : ""), message);
  byId("toast-region").append(item);
  window.setTimeout(() => item.remove(), isError ? 8000 : 5000);
}

// Resolves to true only when the user presses the confirmation button.
export function confirmAction({ title, text = "", action = "Confirmer", danger = false }) {
  const dialog = byId("confirm-dialog");
  byId("confirm-title").textContent = title;
  byId("confirm-text").textContent = text;
  byId("confirm-text").hidden = !text;
  const accept = byId("confirm-ok");
  accept.textContent = action;
  accept.className = danger ? "danger-button solid" : "primary-button";
  return new Promise((resolve) => {
    dialog.returnValue = "cancel";
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
    dialog.showModal();
    byId("confirm-cancel").focus();
  });
}
