const SESSION_STORAGE_KEY = "jarvis-session-id";

let sessionId = localStorage.getItem(SESSION_STORAGE_KEY);

if (!sessionId) {
    sessionId = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, sessionId);
}

const conversation = document.getElementById("conversation");
const composer = document.getElementById("composer");
const messageInput = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");
const runtimeStatus = document.getElementById("runtime-status");
const sessionLabel = document.getElementById("session-label");
const errorMessage = document.getElementById("error-message");
const newSessionButton = document.getElementById("new-session");
const settingsButton = document.getElementById("settings-button");

function updateSessionLabel() {
    sessionLabel.textContent = `Session ${sessionId}`;
}

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.classList.remove("hidden");
}

function hideError() {
    errorMessage.textContent = "";
    errorMessage.classList.add("hidden");
}

function addMessage(role, content) {
    const message = document.createElement("div");
    message.className = `message ${role}`;

    const roleElement = document.createElement("div");
    roleElement.className = "message-role";
    roleElement.textContent = role === "user" ? "Vous" : "JARVIS";

    const contentElement = document.createElement("div");
    contentElement.className = "message-content";
    contentElement.textContent = content;

    message.appendChild(roleElement);
    message.appendChild(contentElement);

    conversation.appendChild(message);
    conversation.scrollTop = conversation.scrollHeight;
}

function clearConversation() {
    conversation.innerHTML = "";
}

async function checkRuntime() {
    runtimeStatus.textContent = "Vérification...";
    runtimeStatus.className = "status status-loading";

    try {
        const response = await fetch("/ready");

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const data = await response.json();

        const ready = data.runtime?.ready === true;

        if (ready) {
    runtimeStatus.textContent = "JARVIS : opérationnel";
    runtimeStatus.className = "status status-ready";
        } else {
    runtimeStatus.textContent = "JARVIS : non prêt";
    runtimeStatus.className = "status status-error";
   }
    } catch (error) {
        runtimeStatus.textContent = "JARVIS : indisponible";
        runtimeStatus.className = "status status-error";
        showError(`Impossible de vérifier le runtime : ${error.message}`);
    }
}

async function loadSessions() {
    try {
        const response = await fetch("/v1/sessions");
        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const data = await response.json();
        const sessions = Array.isArray(data.sessions) ? data.sessions : [];
        const sessionList = document.getElementById("session-list");
        sessionList.innerHTML = "";

        for (const session of sessions) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "session-item";
            button.textContent = session.session_id;
            button.title = session.created_at || session.session_id;
            button.addEventListener("click", () => {
                sessionId = session.session_id;
                localStorage.setItem(SESSION_STORAGE_KEY, sessionId);
                updateSessionLabel();
                restoreSession();
            });
            sessionList.appendChild(button);
        }
    } catch (error) {
        showError(`Impossible de charger les sessions : ${error.message}`);
    }
}

async function restoreSession() {
    try {
        const response = await fetch(
            `/v1/sessions/${encodeURIComponent(sessionId)}/messages`
        );

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const data = await response.json();

        clearConversation();

        const messages = Array.isArray(data)
            ? data
            : data.messages;

        if (Array.isArray(messages)) {
            for (const message of messages) {
                const role =
                    message.role === "user" ? "user" : "assistant";

                addMessage(role, message.content);
            }
        }
    } catch (error) {
        showError(`Impossible de restaurer la session : ${error.message}`);
    }
}

async function sendMessage(message) {
    const response = await fetch("/v1/requests", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            message,
            session_id: sessionId
        })
    });

    if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
    }

    return response.json();
}

composer.addEventListener("submit", async (event) => {
    event.preventDefault();

    const message = messageInput.value.trim();

    if (!message) {
        return;
    }

    hideError();

    addMessage("user", message);

    messageInput.value = "";
    sendButton.disabled = true;

    try {
        const result = await sendMessage(message);

        if (result.success === false) {
            throw new Error(
                result.error || "JARVIS a signalé une erreur."
            );
        }

        const payload = result.payload ?? {};

const reply =
    payload.response ??
    payload.message ??
    payload.content ??
    payload.text ??
    result.response ??
    result.message ??
    result.content ??
    "JARVIS a terminé le traitement.";

addMessage("assistant", String(reply));
        await loadSessions();
    } catch (error) {
        showError(`Erreur lors de la requête : ${error.message}`);
    } finally {
        sendButton.disabled = false;
        messageInput.focus();
    }
});

messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        composer.requestSubmit();
    }
});

newSessionButton.addEventListener("click", () => {
    sessionId = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, sessionId);

    clearConversation();
    updateSessionLabel();
    hideError();

    addMessage(
        "assistant",
        "Nouvelle session créée. JARVIS est prêt."
    );

    loadSessions();
});

settingsButton.addEventListener("click", () => {
    showError("Les paramètres avancés seront intégrés dans une étape ultérieure.");
});

updateSessionLabel();
checkRuntime();
restoreSession();
loadSessions();