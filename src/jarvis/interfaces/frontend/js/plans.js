// A tidy plan, as shown in the conversation, on the home screen and in the settings.
import { api } from "./api.js";
import { button, icon, make, plural, toast } from "./ui.js";

const stateLabels = { applied: "Rangé", undone: "Annulé", dismissed: "Ignoré" };

export function planTitle(plan) {
  const [one, many] = plan.status === "applied" ? [" rangé", " rangés"] : [" à ranger", " à ranger"];
  const what = plan.kind === "mail" ? "e-mail" : "fichier";
  const place = plan.kind === "mail" ? "" : " dans « " + (plan.place.split(/[\\/]/).filter(Boolean).pop() || plan.place) + " »";
  return plural(plan.status === "applied" ? plan.moved : plan.count, what + one, what + "s" + many) + place;
}

// Redraws itself after each decision; onChange lets the screen around follow.
export function planCard(plan, { compact = false, onChange = () => {} } = {}) {
  const card = make("section", "tidy-card " + plan.status);

  function draw(current, note = "") {
    const heading = make("div", "stack-title");
    heading.append(icon(current.kind === "mail" ? "mail" : "folder"), make("strong", "", planTitle(current)));
    if (stateLabels[current.status]) heading.append(make("span", "badge" + (current.status === "applied" ? " good" : ""), stateLabels[current.status]));
    const nodes = [heading];
    if (!compact) {
      const list = make("ul", "tidy-groups");
      for (const group of current.groups) {
        const row = make("li");
        row.append(make("strong", "", group.folder), make("span", "", String(group.count)), make("small", "", group.examples.join(", ")));
        list.append(row);
      }
      nodes.push(list);
    }
    const actions = make("div", "form-actions");
    const decide = async (action, message) => {
      for (const node of actions.children) node.disabled = true;
      try {
        const result = await api.decidePlan(current.id, action);
        draw(result.plan, message(result));
        onChange();
      } catch (error) {
        toast(error.message, true);
        for (const node of actions.children) node.disabled = false;
      }
    };
    if (current.status === "pending") {
      actions.append(
        button("Ranger", "primary-button", () => decide("apply", ({ plan: done }) => plural(done.moved, "élément rangé", "éléments rangés") +
          (done.skipped ? ", " + plural(done.skipped, "laissé en place", "laissés en place") + " car modifié ou ouvert" : "") + ".")),
        button("Ignorer", "quiet-button", () => decide("dismiss", () => "Rien n’a bougé."))
      );
    } else if (current.status === "applied" && current.moved) {
      actions.append(button("Annuler le rangement", "secondary-button", () => decide("undo", ({ restored, missing }) =>
        plural(restored, "élément remis", "éléments remis") + " en place" + (missing ? ", " + plural(missing, "introuvable") : "") + ".")));
    }
    if (actions.childElementCount) nodes.push(actions);
    if (note) nodes.push(make("p", "hint", note));
    card.className = "tidy-card " + current.status;
    card.replaceChildren(...nodes);
  }

  draw(plan);
  return card;
}
