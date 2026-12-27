// Settings of what Valko does by itself: the mailbox, the folders and how far it may go alone.
import { api } from "../api.js";
import { ASSISTANT } from "../overview.js";
import { planCard } from "../plans.js";
import { button, byId, confirmAction, emptyNote, listItem, setStatus } from "../ui.js";

const helpPages = {
  "gmail.com": ["Gmail demande un mot de passe d’application, différent de celui du compte. La validation en deux étapes doit être activée.", "https://myaccount.google.com/apppasswords"],
  "yahoo.fr": ["Yahoo demande un mot de passe d’application, à créer dans la sécurité du compte.", "https://login.yahoo.com/account/security"],
  "icloud.com": ["Apple demande un mot de passe pour application, à créer dans la connexion et sécurité du compte.", "https://account.apple.com"]
};
helpPages["googlemail.com"] = helpPages["gmail.com"];
helpPages["yahoo.com"] = helpPages["yahoo.fr"];
helpPages["me.com"] = helpPages["icloud.com"];
const microsoftDomain = /^(outlook|hotmail|live|msn)\.[a-z.]+$/;
const autonomy = {
  files: { id: "auto-files", resource: "valko:files", what: "Valko déplacera les fichiers isolés de vos dossiers ouverts dans des sous-dossiers, sans vous demander." },
  mail: { id: "auto-mail", resource: "valko:mail", what: "Valko déplacera les newsletters, factures et avis de livraison dans des dossiers « Valko » de votre messagerie, sans vous demander." }
};

export function initSkillsView() {
  let state = null;
  const mailStatus = (message, isError) => setStatus("mail-status", message, isError);
  const folderStatus = (message, isError) => setStatus("folder-status", message, isError);

  function renderMail() {
    const { mail } = state;
    byId("mail-form").hidden = Boolean(mail);
    byId("mail-account").replaceChildren(...(mail ? [listItem({
      title: mail.address, badge: "Reliée", tone: "good", lines: ["Lecture par " + mail.host + ". Valko n’envoie et ne supprime aucun message."],
      actions: [button("Retirer", "danger-button", async () => {
        if (!await confirmAction({ title: "Retirer cette boîte mail ?", text: "Le mot de passe est effacé de ce PC. Vos messages ne changent pas.", action: "Retirer", danger: true })) return;
        await change(() => api.disconnectMail(), mailStatus, "Boîte mail retirée.");
      })]
    })] : []));
  }

  function renderFolders() {
    const paths = state.folders.map((folder) => folder.path);
    const nodes = state.folders.map((folder) => listItem({
      title: folder.path, badge: folder.available ? "Ouvert" : "Introuvable", tone: folder.available ? "good" : "warn",
      actions: [button("Fermer", "danger-button", () => change(() => api.saveFolders(paths.filter((path) => path !== folder.path)), folderStatus, "Dossier fermé à Valko."))]
    }));
    if (!nodes.length) nodes.push(emptyNote("Aucun dossier ouvert. Valko ne voit aucun de vos fichiers."));
    byId("folder-list").replaceChildren(...nodes);
    byId("folder-suggestions").replaceChildren(...state.suggested_folders.map((folder) => {
      const node = button("Ouvrir " + folder.label, "secondary-button", () => change(() => api.saveFolders([...paths, folder.path]), folderStatus, "Dossier ouvert : " + folder.label + "."));
      node.title = folder.path;
      return node;
    }));
  }

  function renderAutonomy() {
    for (const [kind, { id }] of Object.entries(autonomy)) byId(id).setAttribute("aria-checked", String(state.autonomy[kind]));
  }

  function renderPlans() {
    byId("plan-history").replaceChildren(...state.plans.slice(0, 5).map((plan) => planCard(plan, { compact: plan.status !== "pending" })));
    if (!state.plans.length) byId("plan-history").append(emptyNote("Aucun rangement. Dites « trie mes téléchargements » ou « trie mes mails »."));
  }

  function render(next) {
    state = next;
    renderMail();
    renderFolders();
    renderAutonomy();
    renderPlans();
  }

  async function change(action, status, message) {
    try {
      render(await action());
      status(message);
      return true;
    } catch (error) {
      status(error.message, true);
      return false;
    }
  }

  async function refresh() {
    try {
      render(await api.skills());
    } catch (error) {
      folderStatus("Réglages indisponibles : " + error.message, true);
    }
  }

  function showHelp() {
    const domain = byId("mail-address").value.trim().toLowerCase().split("@")[1] || "";
    const microsoft = microsoftDomain.test(domain);
    byId("mail-password-field").hidden = microsoft;
    byId("mail-password").required = !microsoft;
    byId("mail-other").hidden = microsoft;
    byId("mail-connect").textContent = microsoft ? "Se connecter avec Microsoft" : "Relier cette boîte";
    const [text, page] = helpPages[domain] || [];
    byId("mail-help").hidden = !text;
    byId("mail-help-text").textContent = text || "";
    if (page) byId("mail-help-link").href = page;
  }

  // Microsoft refuses passwords: the owner types a code on its page while Valko waits.
  async function connectMicrosoft(address) {
    const { sign_in: signIn } = await api.startMicrosoft(address);
    byId("mail-code").textContent = signIn.code;
    byId("mail-code-link").href = signIn.page;
    byId("mail-code-box").hidden = false;
    mailStatus("En attente de votre connexion chez Microsoft…");
    try {
      for (;;) {
        await new Promise((resolve) => { setTimeout(resolve, signIn.interval * 1000); });
        const next = await api.finishMicrosoft();
        if (next.connected) return next;
      }
    } finally {
      byId("mail-code-box").hidden = true;
    }
  }

  byId("mail-address").addEventListener("input", showHelp);
  byId("mail-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = byId("mail-connect");
    submit.disabled = true;
    mailStatus("Connexion à la messagerie…");
    const address = byId("mail-address").value.trim();
    const microsoft = microsoftDomain.test(address.toLowerCase().split("@")[1] || "");
    const done = await change(() => microsoft ? connectMicrosoft(address) : api.connectMail({
      address, password: byId("mail-password").value, host: byId("mail-host").value.trim() || null
    }), mailStatus, "Boîte mail reliée. Dites « résume mes mails ».");
    submit.disabled = false;
    if (done) byId("mail-form").reset();
    byId("mail-password").value = "";
    showHelp();
  });
  byId("folder-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = byId("folder-path");
    if (await change(() => api.saveFolders([...state.folders.map((folder) => folder.path), input.value]), folderStatus, "Dossier ouvert à Valko.")) input.value = "";
  });
  for (const [kind, { id, resource, what }] of Object.entries(autonomy)) {
    byId(id).addEventListener("click", async () => {
      const open = !state?.autonomy[kind];
      if (open && !await confirmAction({
        title: "Laisser Valko ranger seul ?", text: what + " Rien n’est supprimé et chaque rangement peut s’annuler.", action: "Laisser faire"
      })) return;
      const grant = { subject_type: "principal", subject_id: ASSISTANT, action: "execute", resource, scope: "global" };
      try {
        if (open) await api.createGrant({ ...grant, expires_in_seconds: null });
        else await api.revokeGrant(grant);
      } catch (error) {
        folderStatus(error.message, true);
      }
      await refresh();
    });
  }
  return { refresh };
}
