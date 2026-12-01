document.addEventListener("DOMContentLoaded", () => {
  function resolveCsrfToken() {
    if (typeof window.getCookie === "function") {
      const fromCookie = window.getCookie("csrftoken");
      if (fromCookie) return fromCookie;
    }
    const input = document.querySelector('[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  function swapToFriendsBadge(container) {
    const actions = container.querySelector(".d-flex.gap-2");
    if (!actions) return;
    actions.innerHTML = '<span class="badge bg-success p-2">Amigos</span>';
  }

  function swapToAddFriendButton(container, userId) {
    const actions = container.querySelector(".d-flex.gap-2");
    const safeId = Number.parseInt(userId || container.dataset.userId, 10);
    if (!actions || !Number.isFinite(safeId) || safeId <= 0) return;

    const form = document.createElement("form");
    form.method = "post";
    form.action = `/perfis/solicitacao/enviar/${safeId}/`;

    const csrfInput = document.createElement("input");
    csrfInput.type = "hidden";
    csrfInput.name = "csrfmiddlewaretoken";
    csrfInput.value = resolveCsrfToken();

    const submitBtn = document.createElement("button");
    submitBtn.type = "submit";
    submitBtn.className = "btn btn-sm btn-outline-primary btn-pedido";
    submitBtn.textContent = "Adicionar amigo";

    form.appendChild(csrfInput);
    form.appendChild(submitBtn);
    actions.replaceChildren(form);
  }

  function handleNotificationPayload(data) {
    if (!data || typeof data !== "object") return;

    const titulo = String(data.titulo || "").toLowerCase();
    const msg = String(data.mensagem || "").toLowerCase();

    const isAccepted =
      titulo.includes("amizade aceita") ||
      msg.includes("aceitou sua solicitação de amizade") ||
      msg.includes("aceitou sua solicitacao de amizade");

    if (isAccepted) {
      const username = String(data.solicitante_username || data.remetente || "").trim();
      if (username) {
        const userCards = document.querySelectorAll(".list-group-item.card-usuario");
        userCards.forEach((container) => {
          const profileTrigger = container.querySelector("h5 [data-profile-modal]");
          if (!profileTrigger) return;
          const cardUsername = (profileTrigger.textContent || "").trim();
          if (cardUsername === username) {
            swapToFriendsBadge(container);
          }
        });
      }
      return;
    }

    const isRejected =
      titulo.includes("pedido de amizade recusado") ||
      msg.includes("recusou sua solicitação de amizade") ||
      msg.includes("recusou sua solicitacao de amizade") ||
      msg.includes("recusou seu pedido de amizade") ||
      (msg.includes("pedido de") && msg.includes("recusado"));

    if (isRejected) {
      let username = String(data.receptor_username || data.remetente || "").trim();
      if (!username || username.toLowerCase() === "sistema") {
        const usernameMatch = String(data.mensagem || "").match(/([a-zA-Z0-9_]+)/);
        username = usernameMatch ? usernameMatch[1] : "";
      }
      if (!username) return;

      const botoes = document.querySelectorAll(".list-group-item .btn.btn-secondary[disabled]");
      botoes.forEach((btn) => {
        const container = btn.closest(".list-group-item");
        if (!container) return;
        const profileTrigger = container.querySelector("h5 [data-profile-modal]");
        const cardUsername = (profileTrigger ? profileTrigger.textContent : "").trim();
        if (cardUsername === username) {
          swapToAddFriendButton(container, btn.dataset.userid || container.dataset.userId || "");
        }
      });
    }
  }

  document.addEventListener("esportefy:notification", (e) => {
    const payload = e && e.detail ? e.detail : null;
    handleNotificationPayload(payload);
  });
});
