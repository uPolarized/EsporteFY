document.addEventListener('DOMContentLoaded', () => {
  // O backdrop pertence ao body; a janela deve sair do stacking context do feed.
  const modalOrigins = new WeakMap();
  document.addEventListener('show.bs.modal', event => {
    const modal = event.target;
    if (!modal.matches('.modal') || modal.parentElement === document.body) return;
    modalOrigins.set(modal, { parent:modal.parentNode, next:modal.nextSibling });
    document.body.appendChild(modal);
  });
  document.addEventListener('hidden.bs.modal', event => {
    const modal = event.target;
    const origin = modalOrigins.get(modal);
    if (!origin) return;
    if (origin.parent.isConnected) {
      origin.parent.insertBefore(modal, origin.next?.parentNode === origin.parent ? origin.next : null);
    } else {
      modal.remove();
    }
    modalOrigins.delete(modal);
  });

  const feedFilterButtons = document.querySelectorAll('.activity-filter-pill');
  const feedFilterRow = document.getElementById('feed-filter-row');
  const feedFilterEmpty = document.getElementById('feed-filter-empty');
  const feedSectionsRoot = document.getElementById('feed-sections');
  const activityFeedShell = document.querySelector('.activity-feed-shell');
  const feedToggleFilters = document.getElementById('feed-toggle-filters');
  const onlineFriendsCounter = document.querySelector('[data-online-friends-count]');
  const partidasHojeCounter = document.querySelector('[data-partidas-hoje-count]');
  const quadrasRegiaoCounter = document.querySelector('[data-quadras-regiao-count]');
  let ocultando = false;
  let activeFeedFilter = 'all';
  let regionRefreshTimer = null;
  let boundFiltroBar = null;
  const liveMatchPayloads = new Map();

  let currentViewerId = null;
  try {
    const uidNode = document.getElementById('json-user-id');
    currentViewerId = uidNode ? JSON.parse(uidNode.textContent || 'null') : null;
  } catch (_) {
    currentViewerId = null;
  }

  function escapeFeedValue(value) {
    if (typeof window.escapeHtml === 'function') {
      return window.escapeHtml(value == null ? '' : String(value));
    }
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getCsrfToken() {
    const cookieMatch = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    if (cookieMatch && cookieMatch[1]) {
      return decodeURIComponent(cookieMatch[1]);
    }

    const csrfInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return csrfInput ? csrfInput.value : '';
  }

  function applyMineMatchesVisibility() {
    const cards = document.querySelectorAll('.match-card');

    cards.forEach((card) => {
      const ehMinha = card.dataset.organizador === 'true';
      if (!ehMinha) return;

      card.style.display = ocultando ? 'none' : '';
      card.classList.remove('fade-out', 'fade-in');
    });

    const toggleBtn = document.getElementById('toggle-minhas-partidas');
    if (toggleBtn) {
      toggleBtn.innerHTML = ocultando
        ? '<i class="bi bi-eye"></i> Mostrar minhas partidas'
        : '<i class="bi bi-eye-slash"></i> Ocultar minhas partidas';
    }
  }

  function getMatchCardId(card) {
    if (!(card instanceof HTMLElement)) return '';
    return String(card.dataset.partidaId || '').trim();
  }

  function playCardMicroTransition(card, type) {
    if (!(card instanceof HTMLElement)) return;

    const map = {
      added: 'is-live-added',
      updated: 'is-live-updated',
      removing: 'is-live-removing',
    };

    const className = map[type];
    if (!className) return;

    card.classList.remove('is-live-added', 'is-live-updated', 'is-live-removing');
    // Reinicia a animação para reaplicar a mesma classe em updates consecutivos.
    // eslint-disable-next-line no-unused-expressions
    card.offsetWidth;
    card.classList.add(className);

    if (type !== 'removing') {
      window.setTimeout(() => {
        card.classList.remove(className);
      }, 360);
    }
  }

  async function refreshDashboardMetrics() {
    if (!partidasHojeCounter && !quadrasRegiaoCounter) return;

    try {
      const search = window.location.search || '';
      const response = await fetch(`/feed/dashboard-metrics/${search}`, {
        credentials: 'same-origin',
      });

      if (!response.ok) return;

      const data = await response.json();
      if (partidasHojeCounter && typeof data.partidas_hoje_count !== 'undefined') {
        partidasHojeCounter.textContent = String(data.partidas_hoje_count);
      }
      if (quadrasRegiaoCounter && typeof data.quadras_regiao_count !== 'undefined') {
        quadrasRegiaoCounter.textContent = String(data.quadras_regiao_count);
      }
    } catch (_) {
      // Silencia falha de rede para evitar flicker do painel.
    }
  }

  async function refreshOnlineFriendsCounter() {
    if (!onlineFriendsCounter) return;

    try {
      const response = await fetch('/perfis/api/online-players/?limit=40', {
        credentials: 'same-origin',
      });

      if (!response.ok) return;

      const data = await response.json();
      const players = Array.isArray(data.players) ? data.players : [];
      const friendsOnline = players.filter((player) => Boolean(player.is_online) && Boolean(player.is_friend)).length;

      onlineFriendsCounter.textContent = String(friendsOnline);
    } catch (_) {
      // Silencia falha de rede para evitar ruído no feed.
    }
  }

  if (onlineFriendsCounter) {
    refreshOnlineFriendsCounter();
    setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      refreshOnlineFriendsCounter();
    }, 30000);
  }

  if (partidasHojeCounter || quadrasRegiaoCounter) {
    refreshDashboardMetrics();
    setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      refreshDashboardMetrics();
    }, 30000);
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible') return;
    if (onlineFriendsCounter) refreshOnlineFriendsCounter();
    if (partidasHojeCounter || quadrasRegiaoCounter) refreshDashboardMetrics();
  });

  function getStableNodeKey(element, index) {
    if (!(element instanceof HTMLElement)) return `node-${index}`;

    const partidaId = element.dataset?.partidaId;
    if (partidaId) {
      return `partida-${partidaId}`;
    }

    if (element.id) {
      return `id-${element.id}`;
    }

    if (element.classList.contains('matches-grid__empty')) {
      return 'matches-empty-state';
    }

    return `node-${index}-${element.tagName}-${element.className}`;
  }

  function patchOrderedChildrenByKey(container, nextChildren) {
    if (!container) return;

    const currentByKey = new Map();
    Array.from(container.children).forEach((child, index) => {
      currentByKey.set(getStableNodeKey(child, index), child);
    });

    const desiredKeys = new Set();

    nextChildren.forEach((nextChild, index) => {
      const key = getStableNodeKey(nextChild, index);
      desiredKeys.add(key);

      const existing = currentByKey.get(key);
      let nodeToPlace = existing;

      if (!existing) {
        nodeToPlace = nextChild.cloneNode(true);
        currentByKey.set(key, nodeToPlace);
      } else if (existing.outerHTML !== nextChild.outerHTML) {
        const replacement = nextChild.cloneNode(true);
        existing.replaceWith(replacement);
        nodeToPlace = replacement;
        currentByKey.set(key, replacement);
      }

      const referenceNode = container.children[index];
      if (referenceNode !== nodeToPlace) {
        container.insertBefore(nodeToPlace, referenceNode || null);
      }
    });

    Array.from(currentByKey.entries()).forEach(([key, node]) => {
      if (!desiredKeys.has(key) && node.parentNode === container) {
        node.remove();
      }
    });
  }

  function renderMatchPlayersPreview(match) {
    const players = Array.isArray(match.players_preview) ? match.players_preview : [];
    const items = players.slice(0, 3).map((player) => {
      if (player.avatar_url) {
        return `<img src="${escapeFeedValue(player.avatar_url)}" alt="${escapeFeedValue(player.username || '')}" class="match-players-mini__avatar">`;
      }
      return `<span class="match-players-mini__avatar match-players-mini__avatar--placeholder">${escapeFeedValue(player.initial || '?')}</span>`;
    }).join('');

    return items || '<span class="match-players-mini__avatar match-players-mini__avatar--placeholder">-</span>';
  }

  function renderMatchActions(match) {
    const csrfToken = escapeFeedValue(getCsrfToken());
    const urls = match.urls || {};
    const state = String(match.action_state || 'generic');
    const pendingCount = Number(match.pending_count || 0);

    if (state === 'organizador') {
      let html = '';
      if (urls.cancelar) {
        html += `
          <form method="post" action="${escapeFeedValue(urls.cancelar)}" class="d-inline" onsubmit="return window.confirm('Tem certeza que deseja cancelar esta partida?');">
            <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
            <button type="submit" class="match-btn match-btn--cancel">
              <i class="bi bi-x-circle me-1"></i>Cancelar
            </button>
          </form>`;
      }

      if (pendingCount > 0) {
        html += `
          <span class="match-btn match-btn--leave" title="Solicitações pendentes">
            <i class="bi bi-hourglass-split me-1"></i>${pendingCount} pendente${pendingCount === 1 ? '' : 's'}
          </span>`;
      }

      return html;
    }

    if (state === 'confirmado' && urls.sair) {
      return `
        <form method="post" action="${escapeFeedValue(urls.sair)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <button type="submit" class="match-btn match-btn--leave">
            <i class="bi bi-box-arrow-left me-1"></i>Sair
          </button>
        </form>`;
    }

    if (state === 'aguardando') {
      return `
        <button type="button" class="match-btn match-btn--leave" disabled>
          <i class="bi bi-hourglass-split me-1"></i>Solicitação enviada
        </button>`;
    }

    if (state === 'interesse' && urls.confirmar && urls.recusar) {
      return `
        <form method="post" action="${escapeFeedValue(urls.confirmar)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <button type="submit" class="match-btn match-btn--join">
            <i class="bi bi-check2-circle me-1"></i>Confirmar
          </button>
        </form>
        <form method="post" action="${escapeFeedValue(urls.recusar)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <input type="hidden" name="motivo_recusa" value="Sem disponibilidade">
          <button type="submit" class="match-btn match-btn--leave">
            <i class="bi bi-x-circle me-1"></i>Não vou
          </button>
        </form>`;
    }

    if ((state === 'aberta' || state === 'generic') && urls.interesse) {
      return `
        <form method="post" action="${escapeFeedValue(urls.interesse)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <button type="submit" class="match-btn match-btn--join">
            <i class="bi bi-hand-index-thumb me-1"></i>Tenho interesse
          </button>
        </form>`;
    }

    return `
      <button type="button" class="match-btn match-btn--full" disabled>
        <i class="bi bi-lock-fill me-1"></i>Lotado
      </button>`;
  }

  function formatDynamicModalDate(match) {
    if (match.data_hora_iso) {
      const parsed = new Date(match.data_hora_iso);
      if (!Number.isNaN(parsed.getTime())) {
        const d = parsed.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
        const t = parsed.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
        return `${d} às ${t}`;
      }
    }
    return String(match.data_hora_label || '-');
  }

  function extractMatchPayloadFromCard(card) {
    if (!(card instanceof HTMLElement)) return null;
    const id = getMatchCardId(card);
    if (!id) return null;

    const stored = liveMatchPayloads.get(id);
    if (stored) return stored;

    const title = card.querySelector('.match-card__title')?.textContent?.trim() || 'Partida';
    const sport = card.querySelector('.match-card__sport-chip')?.textContent?.trim() || '-';
    const metaItems = card.querySelectorAll('.match-card__meta-item');
    const locRaw = metaItems[0]?.textContent?.trim() || '';
    const [quadraNome, quadraBairro] = locRaw.includes('·')
      ? locRaw.split('·').map((s) => s.trim())
      : [locRaw, ''];
    const dateLabel = metaItems[1]?.textContent?.trim() || '';
    const progressText = card.querySelector('.match-card__progress-label')?.textContent?.trim() || '0/0';
    const countsMatch = progressText.match(/(\d+)\s*\/\s*(\d+)/);
    const vagasPreenchidas = countsMatch ? Number(countsMatch[1]) : 0;
    const jogadoresNecessarios = countsMatch ? Number(countsMatch[2]) : 0;
    const vagasRestantes = Math.max(jogadoresNecessarios - vagasPreenchidas, 0);
    const progressPercent = jogadoresNecessarios > 0 ? Math.min(100, Math.round((vagasPreenchidas / jogadoresNecessarios) * 100)) : 0;
    const coverImg = card.querySelector('.match-card__cover-img');
    const isMine = card.dataset.organizador === 'true';

    return {
      id,
      titulo: title,
      organizador_username: isMine ? 'Você' : 'Organizador',
      is_mine: isMine,
      action_state: isMine ? 'organizador' : (vagasRestantes > 0 ? 'aberta' : 'lotada'),
      pending_count: 0,
      esporte_nome: sport,
      quadra_nome: quadraNome,
      quadra_bairro: quadraBairro,
      data_hora_iso: card.dataset.partidaTs || '',
      data_hora_label: dateLabel,
      cover_url: coverImg ? coverImg.getAttribute('src') || '' : '',
      vagas_preenchidas: vagasPreenchidas,
      jogadores_necessarios: jogadoresNecessarios,
      vagas_restantes: vagasRestantes,
      progress_percent: progressPercent,
      players_preview: [],
      players_count: vagasPreenchidas,
      urls: {
        interesse: `/partidas/${encodeURIComponent(id)}/interesse/`,
        confirmar: `/partidas/${encodeURIComponent(id)}/confirmar/`,
        recusar: `/partidas/${encodeURIComponent(id)}/recusar/`,
        sair: `/partidas/${encodeURIComponent(id)}/sair/`,
        cancelar: `/partidas/${encodeURIComponent(id)}/cancelar/`,
      },
    };
  }

  function renderDynamicModalActions(match) {
    const csrfToken = escapeFeedValue(getCsrfToken());
    const id = encodeURIComponent(String(match.id || ''));
    const urls = {
      interesse: `/partidas/${id}/interesse/`,
      confirmar: `/partidas/${id}/confirmar/`,
      recusar: `/partidas/${id}/recusar/`,
      sair: `/partidas/${id}/sair/`,
      cancelar: `/partidas/${id}/cancelar/`,
      ...(match.urls || {}),
    };

    const isMine = Boolean(match.is_mine || match.action_state === 'organizador');
    const state = isMine ? 'organizador' : String(match.action_state || 'generic');
    const vagasRestantes = Number(match.vagas_restantes || 0);
    const pendingCount = Number(match.pending_count || 0);

    if (state === 'organizador') {
      const pendingInfo = pendingCount > 0
        ? `<div class="mt-2 small text-warning"><i class="bi bi-hourglass-split me-1"></i>${pendingCount} solicitação(ões) pendente(s)</div>`
        : '';
      const cancelForm = urls.cancelar
        ? `<form method="post" action="${escapeFeedValue(urls.cancelar)}" class="mt-2" onsubmit="return window.confirm('Tem certeza que deseja cancelar esta partida?');">
             <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
             <button type="submit" class="btn btn-sm btn-outline-danger"><i class="bi bi-exclamation-triangle-fill me-1"></i>Cancelar Partida</button>
           </form>`
        : '';
      return `
        <div class="detalhes-organizador-panel">
          <span class="detalhes-organizador-pill">Você está organizando esta partida</span>
          ${pendingInfo}
          ${cancelForm}
        </div>`;
    }

    if (state === 'confirmado' && urls.sair) {
      return `
        <form method="post" action="${escapeFeedValue(urls.sair)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <button type="submit" class="btn btn-danger detalhes-btn-main">Sair da Partida</button>
        </form>`;
    }

    if (state === 'aguardando') {
      return `<button type="button" class="btn btn-secondary detalhes-btn-main" disabled>Solicitação enviada</button>`;
    }

    if (state === 'interesse' && urls.confirmar && urls.recusar) {
      return `
        <div class="d-flex flex-wrap gap-2 justify-content-end">
          <form method="post" action="${escapeFeedValue(urls.confirmar)}" class="d-inline">
            <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
            <button type="submit" class="btn btn-success detalhes-btn-main">Confirmar presença</button>
          </form>
          <form method="post" action="${escapeFeedValue(urls.recusar)}" class="d-inline">
            <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
            <input type="hidden" name="motivo_recusa" value="Sem disponibilidade">
            <button type="submit" class="btn btn-outline-light detalhes-btn-main">Não vou</button>
          </form>
        </div>`;
    }

    if ((state === 'aberta' || state === 'generic') && vagasRestantes > 0 && urls.interesse) {
      return `
        <form method="post" action="${escapeFeedValue(urls.interesse)}" class="d-inline">
          <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
          <button type="submit" class="btn btn-success detalhes-btn-main">Tenho interesse</button>
        </form>`;
    }

    return `<button type="button" class="btn btn-secondary detalhes-btn-main" disabled>Partida Lotada</button>`;
  }

  function populateDynamicMatchModal(partidaId, cardEl = null) {
    const modalEl = document.getElementById('detalhesPartidaDynamicModal');
    const titleEl = document.getElementById('detalhesPartidaDynamicLabel');
    const bodyEl = document.getElementById('detalhesPartidaDynamicBody');
    if (!modalEl || !titleEl || !bodyEl) return false;

    const idKey = String(partidaId || getMatchCardId(cardEl) || '').trim();
    const match = (idKey && liveMatchPayloads.get(idKey)) || extractMatchPayloadFromCard(cardEl);
    if (!match) return false;

    modalEl.dataset.currentPartidaId = String(match.id || '');
    titleEl.textContent = match.titulo || 'Detalhes da Partida';

    const quadraLabel = [match.quadra_nome, match.quadra_bairro].filter(Boolean).join(' - ') || 'Quadra';
    const bannerVisual = match.cover_url
      ? `<img src="${escapeFeedValue(match.cover_url)}" alt="Quadra ${escapeFeedValue(match.quadra_nome || '')}" class="detalhes-banner-img" loading="lazy">`
      : `<div class="detalhes-banner-fallback" role="img" aria-label="Banner da quadra ${escapeFeedValue(match.quadra_nome || '')}"></div>`;

    const vagasPreenchidas = Number(match.vagas_preenchidas || 0);
    const jogadoresNecessarios = Number(match.jogadores_necessarios || 0);
    const progressPercent = Math.max(0, Math.min(100, Number(match.progress_percent || 0)));

    const previewPlayers = Array.isArray(match.players_preview) ? match.players_preview : [];
    const playersHtml = previewPlayers.length
      ? previewPlayers.map((p) => {
          const username = escapeFeedValue(p.username || 'Jogador');
          const avatarInner = p.avatar_url
            ? `<img src="${escapeFeedValue(p.avatar_url)}" alt="${username}" class="detalhes-confirmado-avatar" loading="lazy">`
            : `<span class="detalhes-confirmado-avatar detalhes-confirmado-avatar--placeholder" aria-label="${username}">${escapeFeedValue(p.initial || '?')}</span>`;
          if (p.id) {
            return `<button type="button" class="detalhes-confirmado-btn" data-profile-modal="${escapeFeedValue(p.id)}" title="Ver perfil de ${username}" aria-label="Abrir perfil de ${username}">${avatarInner}</button>`;
          }
          return `<span class="detalhes-confirmado-btn" title="${username}">${avatarInner}</span>`;
        }).join('')
      : (vagasPreenchidas > 0
          ? `<span class="detalhes-confirmados-vazio">${escapeFeedValue(vagasPreenchidas)} jogador(es) confirmado(s).</span>`
          : '<span class="detalhes-confirmados-vazio">Nenhum jogador confirmado até agora.</span>');

    const extraPlayers = previewPlayers.length && vagasPreenchidas > previewPlayers.length
      ? `<span class="detalhes-confirmado-extra">+${vagasPreenchidas - previewPlayers.length}</span>`
      : '';

    bodyEl.innerHTML = `
      <div class="detalhes-banner-wrapper mb-4">
        ${bannerVisual}
        <div class="detalhes-banner-overlay" aria-hidden="true"></div>
        <div class="detalhes-banner-content">
          <p class="detalhes-banner-title mb-0"><i class="bi bi-geo-alt-fill" aria-hidden="true"></i>${escapeFeedValue(quadraLabel)}</p>
        </div>
      </div>

      <div class="detalhes-info-grid" aria-label="Informações da partida">
        <div class="detalhes-info-item">
          <span class="detalhes-info-label"><i class="bi bi-person-fill" aria-hidden="true"></i>Organizador</span>
          <strong class="detalhes-info-value">${escapeFeedValue(match.organizador_username || 'Organizador')}</strong>
        </div>
        <div class="detalhes-info-item">
          <span class="detalhes-info-label"><i class="bi bi-dribbble" aria-hidden="true"></i>Esporte</span>
          <strong class="detalhes-info-value">${escapeFeedValue(match.esporte_nome || '-')}</strong>
        </div>
        <div class="detalhes-info-item">
          <span class="detalhes-info-label"><i class="bi bi-calendar-event" aria-hidden="true"></i>Data</span>
          <strong class="detalhes-info-value">${escapeFeedValue(formatDynamicModalDate(match))}</strong>
        </div>
        <div class="detalhes-info-item">
          <span class="detalhes-info-label"><i class="bi bi-people-fill" aria-hidden="true"></i>Participantes</span>
          <strong class="detalhes-info-value">${escapeFeedValue(vagasPreenchidas)}/${escapeFeedValue(jogadoresNecessarios)}</strong>
          <span class="detalhes-vagas" aria-hidden="true"><span style="width: ${escapeFeedValue(progressPercent)}%"></span></span>
        </div>
      </div>

      <div class="detalhes-confirmados mt-3" aria-label="Jogadores confirmados">
        <div class="detalhes-confirmados-header">
          <i class="bi bi-people-fill" aria-hidden="true"></i>
          <strong>Jogadores confirmados</strong>
          <span class="detalhes-confirmados-total">${escapeFeedValue(vagasPreenchidas)}</span>
        </div>
        <div class="detalhes-confirmados-lista">
          ${playersHtml}
          ${extraPlayers}
        </div>
      </div>

      <div class="detalhes-actions mt-3">
        <div class="detalhes-actions-left"></div>
        <div class="detalhes-actions-right">
          ${renderDynamicModalActions(match)}
        </div>
      </div>
    `;

    return true;
  }

  function openMatchModalForCard(card) {
    if (!(card instanceof HTMLElement) || !window.bootstrap) return;
    const partidaId = getMatchCardId(card);
    const ssrModal = partidaId ? document.getElementById(`detalhesPartidaModal${partidaId}`) : null;
    if (ssrModal) {
      window.bootstrap.Modal.getOrCreateInstance(ssrModal).show(card);
      return;
    }

    const dynamicModalEl = document.getElementById('detalhesPartidaDynamicModal');
    if (dynamicModalEl && populateDynamicMatchModal(partidaId, card)) {
      window.bootstrap.Modal.getOrCreateInstance(dynamicModalEl).show(card);
    }
  }

  function renderMatchCard(match) {
    if (match && match.id != null) {
      liveMatchPayloads.set(String(match.id), match);
    }

    const vagasRestantes = Number(match.vagas_restantes || 0);
    const vagasPreenchidas = Number(match.vagas_preenchidas || 0);
    const jogadoresNecessarios = Number(match.jogadores_necessarios || 0);
    const progressPercent = Number(match.progress_percent || 0);
    const targetModalId = (match.detail_modal_id && document.getElementById(match.detail_modal_id))
      ? match.detail_modal_id
      : 'detalhesPartidaDynamicModal';
    const modalAttrs = `data-bs-toggle="modal" data-bs-target="#${escapeFeedValue(targetModalId)}"`;

    let vagasChipHtml = '';
    if (vagasRestantes === 0) {
      vagasChipHtml = '<span class="match-card__vagas-chip match-card__vagas-chip--lotado"><i class="bi bi-lock-fill"></i> LOTADO</span>';
    } else if (vagasRestantes <= 2) {
      vagasChipHtml = `<span class="match-card__vagas-chip match-card__vagas-chip--quase">${escapeFeedValue(vagasRestantes)} VAGA${vagasRestantes > 1 ? 'S' : ''}</span>`;
    } else {
      vagasChipHtml = `<span class="match-card__vagas-chip match-card__vagas-chip--aberta">${escapeFeedValue(vagasPreenchidas)}/${escapeFeedValue(jogadoresNecessarios)}</span>`;
    }

    const progressClass = vagasRestantes === 0
      ? 'match-card__progress-fill--lotado'
      : (vagasRestantes <= 2 ? 'match-card__progress-fill--quase' : '');

    const coverHtml = match.cover_url
      ? `<img src="${escapeFeedValue(match.cover_url)}" alt="${escapeFeedValue(match.quadra_nome || '')}" class="match-card__cover-img" loading="lazy">`
      : `<div class="match-card__cover-placeholder"><i class="bi bi-building"></i></div>`;

    return `
      <div class="match-card fade-card"
        tabindex="0"
        ${modalAttrs}
        data-partida-id="${escapeFeedValue(match.id)}"
        data-partida-ts="${escapeFeedValue(match.data_hora_iso || '')}"
        data-organizador="${match.is_mine ? 'true' : 'false'}">

        <div class="match-card__cover">
          ${coverHtml}
          <div class="match-card__cover-overlay">
            <span class="match-card__sport-chip">
              <i class="bi bi-dribbble"></i> ${escapeFeedValue(match.esporte_nome || '')}
            </span>
            ${vagasChipHtml}
          </div>
        </div>

        <div class="match-card__body">
          <h5 class="match-card__title">${escapeFeedValue(match.titulo || '')}</h5>
          <div class="match-card__meta-row">
            <span class="match-card__meta-item">
              <i class="bi bi-geo-alt-fill"></i>
              ${escapeFeedValue(match.quadra_nome || '')} · ${escapeFeedValue(match.quadra_bairro || '')}
            </span>
            <span class="match-card__meta-item">
              <i class="bi bi-calendar-event"></i>
              ${escapeFeedValue(match.data_hora_label || '')}
            </span>
          </div>

          <div class="match-card__progress-wrap">
            <div class="match-card__progress-track">
              <div class="match-card__progress-fill ${progressClass}" style="width: ${escapeFeedValue(progressPercent)}%"></div>
            </div>
            <span class="match-card__progress-label">${escapeFeedValue(vagasPreenchidas)}/${escapeFeedValue(jogadoresNecessarios)} jogadores</span>
          </div>

          <div class="match-card__actions" onclick="event.stopPropagation()">
            ${renderMatchActions(match)}
            <div class="match-players-mini" aria-label="${escapeFeedValue(match.players_count || 0)} jogadores confirmados">
              <div class="match-players-mini__icons">
                ${renderMatchPlayersPreview(match)}
              </div>
              <span class="match-players-mini__count">${escapeFeedValue(match.players_count || 0)}</span>
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderMatchesEmptyState() {
    return `
      <div class="card no-match-card matches-grid__empty">
        <div class="card-body">
          <span class="no-match-card__icon" aria-hidden="true"><i class="bi bi-calendar2-x"></i></span>
          <h3 class="no-match-card__title">Nenhuma partida encontrada</h3>
          <p class="no-match-card__text">Ajuste os filtros ou <a href="#" data-bs-toggle="modal" data-bs-target="#modalCriarPartida">crie uma partida</a>.</p>
        </div>
      </div>`;
  }

  function patchMatchesGridFromPayload(matches) {
    const currentGrid = document.querySelector('.matches-grid');
    if (!currentGrid) return;

    const beforeMap = new Map();
    Array.from(currentGrid.querySelectorAll('.match-card')).forEach((card) => {
      const id = getMatchCardId(card);
      if (!id) return;
      beforeMap.set(id, card.outerHTML);
    });

    const temp = document.createElement('div');
    if (Array.isArray(matches) && matches.length) {
      temp.innerHTML = matches.map((match) => renderMatchCard(match)).join('');
    } else {
      temp.innerHTML = renderMatchesEmptyState();
    }

    patchOrderedChildrenByKey(currentGrid, Array.from(temp.children));

    Array.from(currentGrid.querySelectorAll('.match-card')).forEach((card) => {
      const id = getMatchCardId(card);
      if (!id) return;

      if (!beforeMap.has(id)) {
        playCardMicroTransition(card, 'added');
      } else if (beforeMap.get(id) !== card.outerHTML) {
        playCardMicroTransition(card, 'updated');
      }
    });

    applyMineMatchesVisibility();
  }

  function buildFilterQueryString(filters, overrides = {}) {
    const merged = {
      bairro: filters?.bairro_atual || 'todos',
      esporte: filters?.esporte_atual || 'todos',
      date_filter: filters?.data_filtro || 'all',
      custom_date: filters?.custom_date || '',
      custom_time: filters?.custom_time || '',
      ...overrides,
    };

    const params = new URLSearchParams();
    const currentAba = new URLSearchParams(window.location.search).get('aba');
    if (currentAba && window.matchMedia('(max-width: 991.98px)').matches) {
      params.set('aba', currentAba);
    }
    params.set('bairro', merged.bairro || 'todos');
    params.set('esporte', merged.esporte || 'todos');
    params.set('date_filter', merged.date_filter || 'all');

    if (merged.custom_date) {
      params.set('custom_date', merged.custom_date);
    }
    if (merged.custom_time) {
      params.set('custom_time', merged.custom_time);
    }

    return `?${params.toString()}`;
  }

  function renderFilterPanel(filters) {
    const bairros = Array.isArray(filters?.bairros_opcoes) ? filters.bairros_opcoes : [];
    const esportes = Array.isArray(filters?.esportes_opcoes) ? filters.esportes_opcoes : [];

    const bairrosItens = bairros.map((bairro) => {
      const href = buildFilterQueryString(filters, { bairro: bairro.value || 'todos' });
      return `<li><a class="dropdown-item" href="${escapeFeedValue(href)}">${escapeFeedValue(bairro.nome || '')}</a></li>`;
    }).join('');

    const esportesItens = esportes.map((esporte) => {
      const href = buildFilterQueryString(filters, { esporte: esporte.id || 'todos' });
      return `<li><a class="dropdown-item" href="${escapeFeedValue(href)}">${escapeFeedValue(esporte.nome || '')}</a></li>`;
    }).join('');

    const activeClass = (value, neutral) => (value && value !== neutral ? ' is-active' : '');

    return `
      <div class="filtro-panel">
        <div class="filtro-bar">
          <button id="toggle-minhas-partidas" type="button" class="btn-filtro-ocultar">
            <i class="bi ${ocultando ? 'bi-eye' : 'bi-eye-slash'} me-1"></i> ${ocultando ? 'Mostrar minhas partidas' : 'Ocultar minhas partidas'}
          </button>

          <div class="dropdown">
            <button class="btn-filtro-bairro dropdown-toggle${activeClass(filters?.bairro_atual, 'todos')}" type="button" data-bs-toggle="dropdown" aria-expanded="false">
              <i class="bi bi-geo-alt me-1"></i> Bairro: <strong>${escapeFeedValue(filters?.bairro_atual_nome || 'Todos')}</strong>
            </button>
            <ul class="dropdown-menu dropdown-menu-end dropdown-bairros">
              <li><a class="dropdown-item" href="${escapeFeedValue(buildFilterQueryString(filters, { bairro: 'todos' }))}">Todos os Bairros</a></li>
              ${bairrosItens}
            </ul>
          </div>

          <div class="dropdown">
            <button class="btn-filtro-bairro dropdown-toggle${activeClass(String(filters?.esporte_atual ?? ''), 'todos')}" type="button" data-bs-toggle="dropdown" aria-expanded="false">
              <i class="bi bi-dribbble me-1"></i> Esporte: <strong>${escapeFeedValue(filters?.esporte_atual_nome || 'Todos')}</strong>
            </button>
            <ul class="dropdown-menu dropdown-menu-end">
              <li><a class="dropdown-item" href="${escapeFeedValue(buildFilterQueryString(filters, { esporte: 'todos' }))}">Todos os Esportes</a></li>
              ${esportesItens}
            </ul>
          </div>

          <div class="dropdown">
            <button class="btn-filtro-bairro dropdown-toggle${activeClass(filters?.data_filtro, 'all')}" type="button" data-bs-toggle="dropdown" aria-expanded="false">
              <i class="bi bi-calendar-event me-1"></i> Quando: <strong>${escapeFeedValue(filters?.data_filtro_nome || 'Qualquer data')}</strong>
            </button>
            <div class="dropdown-menu dropdown-menu-end filtro-data-menu p-3">
              <a class="dropdown-item" href="${escapeFeedValue(buildFilterQueryString(filters, { date_filter: 'all', custom_date: '', custom_time: '' }))}">Qualquer data</a>
              <a class="dropdown-item" href="${escapeFeedValue(buildFilterQueryString(filters, { date_filter: 'today', custom_date: '', custom_time: '' }))}">Hoje</a>
              <a class="dropdown-item" href="${escapeFeedValue(buildFilterQueryString(filters, { date_filter: 'tomorrow', custom_date: '', custom_time: '' }))}">Amanhã</a>
              <div class="dropdown-divider"></div>
              <form method="get" class="filtro-data-form">
                <input type="hidden" name="bairro" value="${escapeFeedValue(filters?.bairro_atual || 'todos')}">
                <input type="hidden" name="esporte" value="${escapeFeedValue(filters?.esporte_atual || 'todos')}">
                <input type="hidden" name="date_filter" value="custom">
                <label class="filtro-data-form__label" for="custom-date-input">Data específica</label>
                <input id="custom-date-input" type="date" name="custom_date" class="form-control form-control-sm filtro-data-form__input" value="${escapeFeedValue(filters?.custom_date || '')}">
                <label class="filtro-data-form__label mt-2" for="custom-time-input">Horário mínimo</label>
                <input id="custom-time-input" type="time" name="custom_time" class="form-control form-control-sm filtro-data-form__input" value="${escapeFeedValue(filters?.custom_time || '')}">
                <button type="submit" class="btn btn-primary btn-sm w-100 mt-3">Aplicar</button>
              </form>
            </div>
          </div>
        </div>
      </div>`;
  }

  function closeOpenFilterDropdowns() {
    document.querySelectorAll('.filtro-panel .dropdown-toggle.show').forEach((btn) => {
      btn.click();
    });
  }

  function attachFilterBarScrollListener() {
    const nextFiltroBar = document.querySelector('.filtro-bar');
    if (!nextFiltroBar || boundFiltroBar === nextFiltroBar) return;

    if (boundFiltroBar) {
      boundFiltroBar.removeEventListener('scroll', closeOpenFilterDropdowns);
    }

    nextFiltroBar.addEventListener('scroll', closeOpenFilterDropdowns);
    boundFiltroBar = nextFiltroBar;
  }

  function patchFilterPanelFromPayload(filters) {
    const currentPanel = document.querySelector('.filtro-panel');
    if (!currentPanel) return;

    const temp = document.createElement('div');
    temp.innerHTML = renderFilterPanel(filters || {});
    const nextPanel = temp.querySelector('.filtro-panel');
    if (!nextPanel) return;

    patchOrderedChildrenByKey(currentPanel, Array.from(nextPanel.children));
    attachFilterBarScrollListener();
  }

  function applyDashboardMetrics(metrics) {
    if (!metrics || typeof metrics !== 'object') return;

    if (partidasHojeCounter && typeof metrics.partidas_hoje_count !== 'undefined') {
      partidasHojeCounter.textContent = String(metrics.partidas_hoje_count);
    }

    if (quadrasRegiaoCounter && typeof metrics.quadras_regiao_count !== 'undefined') {
      quadrasRegiaoCounter.textContent = String(metrics.quadras_regiao_count);
    }
  }

  async function fetchMatchesRegionPayload(rawUrl) {
    const pageUrl = rawUrl instanceof URL ? rawUrl : new URL(rawUrl, window.location.origin);
    const endpointUrl = new URL('/feed/matches-region/', window.location.origin);
    endpointUrl.search = pageUrl.search;

    const response = await fetch(endpointUrl.toString(), {
      credentials: 'same-origin',
      headers: {
        'X-Requested-With': 'XMLHttpRequest',
      },
    });

    if (!response.ok) {
      throw new Error(`Falha ao atualizar feed: ${response.status}`);
    }

    const payload = await response.json();
    return { pageUrl, payload };
  }

  function upsertMatchCardFromRealtime(match) {
    if (!match || typeof match !== 'object') return;

    const currentGrid = document.querySelector('.matches-grid');
    if (!currentGrid) return;

    const idKey = String(match.id || '');
    const existingCard = currentGrid.querySelector(`.match-card[data-partida-id="${idKey}"]`);
    const wasMine = existingCard?.dataset.organizador === 'true';
    const isViewerOrganizer = Boolean(
      currentViewerId != null
      && match.organizador_id != null
      && String(match.organizador_id) === String(currentViewerId)
    );
    const preservedMine = Boolean(match.is_mine || wasMine || isViewerOrganizer);
    const previousPayload = liveMatchPayloads.get(idKey);

    const normalizedMatch = {
      ...(previousPayload || {}),
      ...match,
      is_mine: preservedMine,
      action_state: preservedMine
        ? 'organizador'
        : (match.action_state || previousPayload?.action_state || 'generic'),
    };

    const temp = document.createElement('div');
    temp.innerHTML = renderMatchCard(normalizedMatch);
    const nextCard = temp.firstElementChild;
    if (!nextCard) return;

    if (preservedMine) {
      nextCard.dataset.organizador = 'true';
    }

    if (existingCard) {
      existingCard.replaceWith(nextCard);
      playCardMicroTransition(nextCard, 'updated');
    } else {
      const emptyState = currentGrid.querySelector('.matches-grid__empty');
      if (emptyState) {
        emptyState.remove();
      }

      const newTs = Date.parse(normalizedMatch.data_hora_iso || '') || 0;
      const cards = Array.from(currentGrid.querySelectorAll('.match-card'));
      let inserted = false;
      for (const card of cards) {
        const cardTs = Date.parse(card.dataset.partidaTs || '') || 0;
        if (newTs <= cardTs) {
          currentGrid.insertBefore(nextCard, card);
          inserted = true;
          break;
        }
      }
      if (!inserted) {
        currentGrid.appendChild(nextCard);
      }
      playCardMicroTransition(nextCard, 'added');
    }

    const dynamicModalEl = document.getElementById('detalhesPartidaDynamicModal');
    if (dynamicModalEl?.classList.contains('show') && dynamicModalEl.dataset.currentPartidaId === idKey) {
      populateDynamicMatchModal(idKey, nextCard);
    }

    applyMineMatchesVisibility();
  }

  function removeMatchCardFromRealtime(matchId) {
    const currentGrid = document.querySelector('.matches-grid');
    if (!currentGrid) return;

    const target = currentGrid.querySelector(`.match-card[data-partida-id="${String(matchId)}"]`);
    if (!target) return;

    playCardMicroTransition(target, 'removing');
    window.setTimeout(() => {
      target.remove();

      const hasCards = currentGrid.querySelector('.match-card');
      if (!hasCards) {
        const temp = document.createElement('div');
        temp.innerHTML = renderMatchesEmptyState();
        if (temp.firstElementChild) {
          currentGrid.appendChild(temp.firstElementChild);
        }
      }
    }, 170);
  }

  async function processFeedFilterUrl(rawUrl, options = {}) {
    const { pushHistory = true } = options;
    const url = rawUrl instanceof URL ? rawUrl : new URL(rawUrl, window.location.origin);

    try {
      const result = await fetchMatchesRegionPayload(url);
      const payload = result.payload || {};

      patchMatchesGridFromPayload(payload.matches || []);
      patchFilterPanelFromPayload(payload.filters || {});
      applyDashboardMetrics(payload.metrics || {});
      applyMineMatchesVisibility();

      if (pushHistory) {
        window.history.pushState({ path: url.toString() }, '', url.toString());
      }
    } catch (_) {
      window.location.href = url.toString();
    }
  }

  function scheduleMatchesRegionRefresh(delayMs = 250) {
    if (regionRefreshTimer) {
      clearTimeout(regionRefreshTimer);
    }

    regionRefreshTimer = window.setTimeout(() => {
      processFeedFilterUrl(window.location.href, { pushHistory: false });
      regionRefreshTimer = null;
    }, delayMs);
  }

  window.feedRegionUpdates = {
    scheduleMatchesRegionRefresh,
    refreshDashboardMetrics,
    upsertMatchCardFromRealtime,
    removeMatchCardFromRealtime,
  };

  const dynamicModalEl = document.getElementById('detalhesPartidaDynamicModal');
  if (dynamicModalEl) {
    dynamicModalEl.addEventListener('show.bs.modal', (event) => {
      const trigger = event.relatedTarget;
      const card = trigger?.closest?.('.match-card') || null;
      const partidaId = card?.dataset?.partidaId || trigger?.dataset?.dynamicPartidaId || '';
      if (partidaId || card) {
        populateDynamicMatchModal(partidaId, card);
      }
    });
  }

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const card = event.target.closest('.match-card');
    if (!card || event.target !== card) return;
    event.preventDefault();
    openMatchModalForCard(card);
  });

  document.addEventListener('click', (event) => {
    const toggleButton = event.target.closest('#toggle-minhas-partidas');
    if (toggleButton) {
      event.preventDefault();
      ocultando = !ocultando;
      applyMineMatchesVisibility();
      return;
    }

    const filterLink = event.target.closest('.filtro-panel a[href]');
    if (filterLink) {
      const href = filterLink.getAttribute('href');
      if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
      event.preventDefault();
      processFeedFilterUrl(href);
      return;
    }

    const card = event.target.closest('.match-card');
    if (card && !event.target.closest('.match-card__actions, a, button, form, input, select, textarea, label')) {
      const targetSelector = card.getAttribute('data-bs-target') || '';
      const targetModal = targetSelector ? document.querySelector(targetSelector) : null;
      if (!targetModal) {
        event.preventDefault();
        openMatchModalForCard(card);
      }
    }
  });

  document.addEventListener('submit', (event) => {
    const filterForm = event.target.closest('.filtro-data-form');
    if (!filterForm) return;

    event.preventDefault();

    const formData = new FormData(filterForm);
    const params = new URLSearchParams();
    formData.forEach((value, key) => {
      if (value != null && String(value).trim() !== '') {
        params.set(key, String(value));
      }
    });

    const actionUrl = filterForm.getAttribute('action') || window.location.pathname;
    const targetUrl = new URL(actionUrl, window.location.origin);
    targetUrl.search = params.toString();
    processFeedFilterUrl(targetUrl);
  });

  attachFilterBarScrollListener();

  window.addEventListener('resize', closeOpenFilterDropdowns);

  window.addEventListener('popstate', (event) => {
    const path = event.state?.path || window.location.href;
    processFeedFilterUrl(path, { pushHistory: false });
  });

  function renderActivityAvatar(data) {
    const actorId = escapeFeedValue(data.actor_id || '');
    const actorName = escapeFeedValue(data.actor_name || 'Jogador');
    if (data.actor_avatar_url) {
      return `<img src="${escapeFeedValue(data.actor_avatar_url)}" alt="${actorName}" class="activity-card__avatar" loading="lazy" data-profile-modal="${actorId}" style="cursor: pointer;" title="Abrir mini perfil de ${actorName}" aria-label="Abrir mini perfil de ${actorName}">`;
    }
    return `<div class="activity-card__avatar activity-card__avatar--placeholder" data-profile-modal="${actorId}" style="cursor: pointer;" title="Abrir mini perfil de ${actorName}" aria-label="Abrir mini perfil de ${actorName}">${escapeFeedValue(data.actor_initial || '?')}</div>`;
  }

  function renderActivityMeta(data) {
    if (!Array.isArray(data.meta) || !data.meta.length) return '';
    return `<div class="activity-card__meta">${data.meta.map((item) => `<span>${escapeFeedValue(item)}</span>`).join('')}</div>`;
  }

  function renderActivityStats(data) {
    if (!Array.isArray(data.stats) || !data.stats.length) return '';
    return `
      <div class="activity-card__stats">
        ${data.stats.map((stat) => `
          <div class="activity-card__stat">
            <small>${escapeFeedValue(stat.label || '')}</small>
            <strong>${escapeFeedValue(stat.value || '')}</strong>
          </div>
        `).join('')}
      </div>`;
  }

  function renderActivityCta(data) {
    if (data.cta_type === 'like') {
      const likeClass = data.user_liked ? ' is-liked' : '';
      const likeCount = data.like_count || 0;
      return `<button type="button" class="activity-card__cta activity-card__like${likeClass}" data-activity-id="${escapeFeedValue(data.activity_id)}" data-liked="${data.user_liked}" data-like-count="${likeCount}">
        <i class="bi bi-heart-fill"></i>
        <span class="like-count">${likeCount}</span>
      </button>`;
    }
    if (data.cta_type === 'modal' && data.cta_target) {
      if (document.getElementById(data.cta_target)) {
        return `<button type="button" class="activity-card__cta" data-bs-toggle="modal" data-bs-target="#${escapeFeedValue(data.cta_target)}">${escapeFeedValue(data.cta_label || 'Ver partida')}</button>`;
      }
      const matchId = String(data.cta_target).replace(/^detalhesPartidaModal/, '');
      if (matchId && liveMatchPayloads.has(matchId) && document.getElementById('detalhesPartidaDynamicModal')) {
        return `<button type="button" class="activity-card__cta" data-bs-toggle="modal" data-bs-target="#detalhesPartidaDynamicModal" data-dynamic-partida-id="${escapeFeedValue(matchId)}">${escapeFeedValue(data.cta_label || 'Ver partida')}</button>`;
      }
    }
    if (data.cta_url) {
      return `<a href="${escapeFeedValue(data.cta_url)}" class="activity-card__cta">${escapeFeedValue(data.cta_label || 'Abrir')}</a>`;
    }
    return '';
  }

  function renderCreatedActivity(data) {
    const allMeta = Array.isArray(data.meta) ? data.meta : [];
    const meta = data.is_past ? allMeta.slice(1) : allMeta;
    const details = meta.slice(1,3).map((text,index) => `<p><i class="bi ${index ? 'bi-calendar3' : 'bi-geo-alt'}" aria-hidden="true"></i>${escapeFeedValue(text)}</p>`).join('');
    return `<article class="activity-card activity-card--created${data.is_past ? ' activity-card--past' : ''}" data-category="${escapeFeedValue(data.category || 'partidas')}" data-activity-id="${escapeFeedValue(data.id)}"><div class="activity-created">
      <header class="activity-created__header">${renderActivityAvatar(data)}<div class="activity-created__author"><strong>${escapeFeedValue(data.actor_name || '')}</strong><span>Criou uma partida</span></div><time class="activity-created__time">${escapeFeedValue(data.timestamp_label || '')}</time></header>
      <h3 class="activity-created__title">${escapeFeedValue(data.headline || '')}</h3><div class="activity-created__details">${details}</div>
      <div class="activity-created__summary">${[meta[0],meta[3]].filter(Boolean).map(text => `<span>${escapeFeedValue(text)}</span>`).join('')}</div>
      <div class="activity-created__action">${renderActivityCta(data)}</div></div></article>`;
  }

  function renderActivityCard(data) {
    if (data.kind === 'created') return renderCreatedActivity(data);
    const pastClass = data.is_past ? ' activity-card--past' : '';
    return `
      <article class="activity-card activity-card--${escapeFeedValue(data.kind || 'generic')}${pastClass}" data-category="${escapeFeedValue(data.category || 'geral')}" data-activity-id="${escapeFeedValue(data.id)}" style="--activity-delay: 0ms;">
        <div class="activity-card__top">
          ${renderActivityAvatar(data)}
          <div class="activity-card__content">
            <div class="activity-card__badge">
              <i class="bi ${escapeFeedValue(data.icon || 'bi-lightning-charge-fill')}"></i>
              ${escapeFeedValue(data.badge_label || 'Atividade')}
            </div>
            <h3 class="activity-card__headline">${escapeFeedValue(data.headline || '')}</h3>
            <p class="activity-card__description">${escapeFeedValue(data.description || '')}</p>
          </div>
          <div class="activity-card__time">${escapeFeedValue(data.timestamp_label || 'agora')}</div>
        </div>
        ${renderActivityMeta(data)}
        ${renderActivityStats(data)}
        <div class="activity-card__actions">${renderActivityCta(data)}</div>
      </article>`;
  }

  function updateFilterCounter(category) {
    const allCounter = document.querySelector('[data-count-for="all"]');
    if (allCounter) {
      allCounter.textContent = String((parseInt(allCounter.textContent, 10) || 0) + 1);
    }

    if (category && ['partidas', 'avaliacoes'].includes(category)) {
      const counter = document.querySelector(`[data-count-for="${category}"]`);
      if (counter) {
        counter.textContent = String((parseInt(counter.textContent, 10) || 0) + 1);
      }
    }
  }

  function updateFeedVisibility() {
    const cards = document.querySelectorAll('.activity-card');
    let visibleCount = 0;

    cards.forEach((card) => {
      const shouldShow = activeFeedFilter === 'all' || card.dataset.category === activeFeedFilter;
      card.classList.toggle('d-none', !shouldShow);
      if (shouldShow) visibleCount += 1;
    });

    document.querySelectorAll('.activity-period').forEach((section) => {
      const visibleCards = section.querySelectorAll('.activity-card:not(.d-none)');
      section.classList.toggle('d-none', visibleCards.length === 0);
    });

    if (feedFilterEmpty) {
      feedFilterEmpty.classList.toggle('d-none', visibleCount !== 0);
    }
  }

  feedFilterButtons.forEach((button) => {
    button.addEventListener('click', () => {
      activeFeedFilter = button.dataset.filter || 'all';
      feedFilterButtons.forEach((item) => item.classList.toggle('is-active', item === button));
      updateFeedVisibility();
    });
  });

  if (feedToggleFilters) {
    feedToggleFilters.addEventListener('click', () => {
      const expanded = !feedFilterRow.classList.contains('is-collapsed');
      feedFilterRow.classList.toggle('is-collapsed', expanded);
      feedToggleFilters.setAttribute('aria-pressed', String(!expanded));
      feedToggleFilters.classList.toggle('is-active', !expanded);
    });
  }

  const desktopWheelMedia = window.matchMedia('(min-width: 1280px)');
  if (activityFeedShell && feedSectionsRoot && desktopWheelMedia.matches) {
    activityFeedShell.addEventListener('wheel', (event) => {
      if (!desktopWheelMedia.matches) return;
      const canScrollInside = feedSectionsRoot.scrollHeight > feedSectionsRoot.clientHeight;
      if (!canScrollInside) return;

      const goingDown = event.deltaY > 0;
      const atTop = feedSectionsRoot.scrollTop <= 0;
      const atBottom = Math.ceil(feedSectionsRoot.scrollTop + feedSectionsRoot.clientHeight) >= feedSectionsRoot.scrollHeight;

      if ((goingDown && !atBottom) || (!goingDown && !atTop)) {
        event.preventDefault();
        feedSectionsRoot.scrollTop += event.deltaY;
      }
    }, { passive: false });
  }

  window.feedUi = {
    renderActivityCard,
    updateFilterCounter,
    updateFeedVisibility,
    getActiveFilter: () => activeFeedFilter,
  };

  updateFeedVisibility();

  // Setup like buttons
  function setupLikeButtons() {
    const likeButtons = document.querySelectorAll('.activity-card__like');
    likeButtons.forEach(btn => {
      if (btn.dataset.likeBound === 'true') return;
      btn.dataset.likeBound = 'true';

      btn.addEventListener('click', async (e) => {
        e.preventDefault();
        e.stopPropagation();
        
        const atividadeId = btn.dataset.activityId;
        const likeCountSpan = btn.querySelector('.like-count');
        
        // Otimistic UI - muda imediatamente
        const wasLiked = btn.classList.contains('is-liked');
        btn.classList.toggle('is-liked');
        
        if (likeCountSpan) {
          const currentCount = parseInt(likeCountSpan.textContent, 10) || 0;
          likeCountSpan.textContent = wasLiked ? currentCount - 1 : currentCount + 1;
        }
        
        try {
          const response = await fetch(`/social/atividade/${atividadeId}/like/`, {
            method: 'POST',
            headers: {
              'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]')?.value || '',
              'Content-Type': 'application/json',
            },
          });
          
          if (!response.ok) throw new Error('Erro na requisição');
          
          const data = await response.json();
          if (data.success) {
            btn.dataset.liked = data.liked;
            btn.dataset.likeCount = data.like_count;
            btn.classList.toggle('is-liked', data.liked);
            
            // Atualiza o contador com o valor real do backend
            if (likeCountSpan) {
              likeCountSpan.textContent = data.like_count;
            }
          }
        } catch (err) {
          console.error('Erro ao curtir:', err);
          // Rollback do otimistic UI
          btn.classList.toggle('is-liked');
          if (likeCountSpan) {
            const currentCount = parseInt(likeCountSpan.textContent, 10) || 0;
            likeCountSpan.textContent = wasLiked ? currentCount + 1 : currentCount - 1;
          }
        }
      });
    });
  }

  window.feedSetupLikeButtons = setupLikeButtons;
  setupLikeButtons();

  // Aviso central antes de redirecionar para o Google Maps
  const mapsRedirectConfirmLink = document.getElementById('mapsRedirectConfirmLink');
  if (mapsRedirectConfirmLink) {
    document.addEventListener('click', (event) => {
      const mapsBtn = event.target.closest('.js-open-maps-popup');
      if (!mapsBtn) return;

      event.preventDefault();
      const destinationUrl = mapsBtn.getAttribute('data-maps-url') || mapsBtn.getAttribute('href') || '#';
      mapsRedirectConfirmLink.setAttribute('href', destinationUrl);
    });

    mapsRedirectConfirmLink.addEventListener('click', () => {
      const modalEl = document.getElementById('mapsRedirectModal');
      const instance = modalEl && window.bootstrap ? window.bootstrap.Modal.getInstance(modalEl) : null;
      if (instance) instance.hide();
    });
  }

  // Submodal de jogadores (abre sem fechar modal de detalhes)
  document.addEventListener('click', (event) => {
    const openBtn = event.target.closest('.js-open-jogadores-inline');
    if (openBtn) {
      event.preventDefault();
      const modalId = openBtn.getAttribute('data-jogadores-modal');
      const modalEl = modalId ? document.getElementById(modalId) : null;
      if (modalEl) {
        modalEl.classList.add('is-open');
        modalEl.setAttribute('aria-hidden', 'false');
      }
      return;
    }

    const closeBtn = event.target.closest('.js-close-jogadores-inline');
    if (closeBtn) {
      const modalEl = closeBtn.closest('.jogadores-inline-modal');
      if (modalEl) {
        modalEl.classList.remove('is-open');
        modalEl.setAttribute('aria-hidden', 'true');
      }
      return;
    }

    const overlay = event.target.closest('.jogadores-inline-modal');
    if (overlay && event.target === overlay) {
      overlay.classList.remove('is-open');
      overlay.setAttribute('aria-hidden', 'true');
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    document.querySelectorAll('.jogadores-inline-modal.is-open').forEach((modalEl) => {
      modalEl.classList.remove('is-open');
      modalEl.setAttribute('aria-hidden', 'true');
    });
  });
});


const feedSectionLabels = {
  today: 'Hoje',
  yesterday: 'Ontem',
  week: 'Esta semana',
  older: 'Mais antigas',
};

function ensureFeedSection(sectionKey) {
  const sectionsRoot = document.getElementById('feed-sections');
  if (!sectionsRoot) return null;

  const existing = document.getElementById(`activity-section-items-${sectionKey}`);
  if (existing) return existing;

  const emptyState = document.getElementById('feed-empty-state');
  if (emptyState) emptyState.remove();

  const wrapper = document.createElement('section');
  wrapper.className = 'activity-period';
  wrapper.dataset.sectionKey = sectionKey;
  wrapper.id = `activity-section-${sectionKey}`;
  wrapper.innerHTML = `
    <div class="activity-period__header">
      <span>${feedSectionLabels[sectionKey] || 'Agora'}</span>
      <small>1 item</small>
    </div>
    <div class="activity-period__items" id="activity-section-items-${sectionKey}"></div>
  `;

  sectionsRoot.prepend(wrapper);
  return wrapper.querySelector('.activity-period__items');
}

function refreshSectionCounters() {
  document.querySelectorAll('.activity-period').forEach((section) => {
    const headerCounter = section.querySelector('.activity-period__header small');
    const total = section.querySelectorAll('.activity-card').length;
    if (headerCounter) {
      headerCounter.textContent = `${total} item${total === 1 ? '' : 's'}`;
    }
  });
}

const feedUserIdEl = document.getElementById('json-user-id');
const feedUsernameEl = document.getElementById('json-username');
const feedTokenEl = document.getElementById('json-ws-token');
const feedUserId = feedUserIdEl ? encodeURIComponent(JSON.parse(feedUserIdEl.textContent)) : '';
const feedUsername = feedUsernameEl ? encodeURIComponent(JSON.parse(feedUsernameEl.textContent)) : '';
const feedToken = feedTokenEl ? encodeURIComponent(JSON.parse(feedTokenEl.textContent)) : '';

let feedSocket = null;

function handleFeedSocketMessage(e) {
  let data;
  try {
    data = JSON.parse(e.data);
  } catch (_) {
    return;
  }
  if (!window.feedUi) return;

  if (data.type === 'feed_match_upsert') {
    if (window.feedRegionUpdates?.upsertMatchCardFromRealtime) {
      window.feedRegionUpdates.upsertMatchCardFromRealtime(data);
    }
    if (window.feedRegionUpdates?.scheduleMatchesRegionRefresh) {
      window.feedRegionUpdates.scheduleMatchesRegionRefresh(1200);
    }
    return;
  }

  if (data.type === 'feed_match_remove') {
    if (window.feedRegionUpdates?.removeMatchCardFromRealtime) {
      window.feedRegionUpdates.removeMatchCardFromRealtime(data.id);
    }
    if (window.feedRegionUpdates?.scheduleMatchesRegionRefresh) {
      window.feedRegionUpdates.scheduleMatchesRegionRefresh(1200);
    }
    return;
  }

  if (data.type === 'feed_region_refresh') {
    if (data.region === 'matches' && window.feedRegionUpdates?.scheduleMatchesRegionRefresh) {
      window.feedRegionUpdates.scheduleMatchesRegionRefresh();
    } else if (data.region === 'dashboard' && window.feedRegionUpdates?.refreshDashboardMetrics) {
      window.feedRegionUpdates.refreshDashboardMetrics();
    }
    return;
  }

  if (data.type === 'feed_remove') {
    const targetCard = document.querySelector(`.activity-card[data-activity-id="${String(data.id)}"]`);
    if (targetCard) {
      targetCard.remove();
      refreshSectionCounters();
      window.feedUi.updateFeedVisibility();
    }
    return;
  }

  if (data.type !== 'feed_update') return;

  if (data.category === 'amizades' || data.kind === 'friendship') return;
  const sectionKey = data.section_key || 'today';
  const container = ensureFeedSection(sectionKey);
  if (!container) return;

  const alreadyExists = document.querySelector(`.activity-card[data-activity-id="${String(data.id)}"]`);
  if (alreadyExists) {
    alreadyExists.remove();
  }

  container.insertAdjacentHTML('afterbegin', window.feedUi.renderActivityCard(data));
  refreshSectionCounters();
  window.feedUi.updateFilterCounter(data.category || 'geral');

  // Reattach like button handlers para novas atividades
  if (typeof window.feedSetupLikeButtons === 'function') {
    window.feedSetupLikeButtons();
  }

  const filterButtons = document.querySelectorAll('.activity-filter-pill');
  const activeFilter = window.feedUi.getActiveFilter();
  document.querySelectorAll('.activity-card').forEach((card) => {
    const shouldShow = activeFilter === 'all' || card.dataset.category === activeFilter;
    card.classList.toggle('d-none', !shouldShow);
  });
  document.querySelectorAll('.activity-period').forEach((section) => {
    section.classList.toggle('d-none', section.querySelectorAll('.activity-card:not(.d-none)').length === 0);
  });
  const filterEmpty = document.getElementById('feed-filter-empty');
  if (filterEmpty) {
    filterEmpty.classList.toggle('d-none', document.querySelectorAll('.activity-card:not(.d-none)').length !== 0);
  }
  filterButtons.forEach((button) => button.classList.toggle('is-active', button.dataset.filter === activeFilter));
}

if (feedUserId && feedUsername && feedToken) {
  (function initFeedRealtimeSocket() {
    const FEED_WS_BACKOFF = [1000, 2000, 5000, 15000];
    let backoffIdx = 0;
    let reconnectTimer = null;
    let pendingOnVisible = false;
    const query = `user=${feedUserId}&username=${feedUsername}&token=${feedToken}`;

    function resolveFeedWsUrl() {
      if (typeof window.buildEsportefyWsUrl === 'function') {
        return window.buildEsportefyWsUrl('/ws/feed/', query);
      }
      const protocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
      const hostPart = ['8000', '8080'].includes(window.location.port)
        ? `${window.location.hostname}:8080`
        : window.location.host;
      const base = String(window.ESPORTEFY_WS_BASE || '').trim().replace(/\/+$/, '') || `${protocol}${hostPart}`;
      return `${base}/ws/feed/?${query}`;
    }

    function scheduleFeedReconnect() {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      if (document.hidden) {
        pendingOnVisible = true;
        return;
      }
      const delay = FEED_WS_BACKOFF[Math.min(backoffIdx, FEED_WS_BACKOFF.length - 1)];
      backoffIdx += 1;
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null;
        connectFeedSocket();
      }, delay);
    }

    function connectFeedSocket() {
      if (document.hidden) {
        pendingOnVisible = true;
        return;
      }
      if (feedSocket && (feedSocket.readyState === WebSocket.OPEN || feedSocket.readyState === WebSocket.CONNECTING)) {
        return;
      }

      try {
        const socket = new WebSocket(resolveFeedWsUrl());
        feedSocket = socket;
        socket.onopen = () => {
          backoffIdx = 0;
          pendingOnVisible = false;
        };
        socket.onmessage = handleFeedSocketMessage;
        socket.onerror = () => {};
        socket.onclose = () => {
          scheduleFeedReconnect();
        };
      } catch (_) {
        scheduleFeedReconnect();
      }
    }

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        if (reconnectTimer) {
          clearTimeout(reconnectTimer);
          reconnectTimer = null;
          pendingOnVisible = true;
        }
        return;
      }
      const isDead = !feedSocket || feedSocket.readyState === WebSocket.CLOSED || feedSocket.readyState === WebSocket.CLOSING;
      if (pendingOnVisible || isDead) {
        pendingOnVisible = false;
        if (reconnectTimer) {
          clearTimeout(reconnectTimer);
          reconnectTimer = null;
        }
        connectFeedSocket();
      }
    });

    connectFeedSocket();
  })();
} else {
  console.warn('[feed] WebSocket não iniciado: credenciais ausentes no template.');
}

// Fundo de fotos das quadras: carrega a primeira de imediato e as demais depois que a pagina
// terminou de carregar. Em telas pequenas ou com "economia de dados" so a primeira e usada
// (antes as 5 fotos, cerca de 1,7 MB, eram baixadas junto com a pagina).
(function carregarFundoDeFotos() {
  const backdrop = document.querySelector('.arena-backdrop');
  if (!backdrop) return;
  const extras = backdrop.querySelectorAll('.arena-backdrop__slide[data-src]');
  if (!extras.length) return;

  const conexao = navigator.connection;
  const economizar = Boolean(conexao && conexao.saveData);
  const telaGrande = window.matchMedia('(min-width: 992px)').matches;
  if (economizar || !telaGrande) {
    backdrop.classList.add('arena-backdrop--static');
    return;
  }

  const carregar = () => extras.forEach((slide) => {
    slide.src = slide.dataset.src;
    slide.removeAttribute('data-src');
  });
  const agendar = () => (window.requestIdleCallback ? window.requestIdleCallback(carregar, { timeout: 4000 }) : setTimeout(carregar, 1500));
  if (document.readyState === 'complete') agendar();
  else window.addEventListener('load', agendar, { once: true });
})();

// Abas do celular (Partidas, Atividades, Notícias): as três já estão no HTML e a troca é local,
// sem pedir a página de novo ao servidor. O botão "voltar" do navegador continua funcionando.
(function configurarAbasDoFeed() {
  const grade = document.querySelector('.arena-grid');
  const barra = document.getElementById('mobileBottomNav');
  if (!grade || !barra) return;

  const abas = ['partidas', 'atividades', 'noticias'];
  const celular = window.matchMedia('(max-width: 991.98px)');

  function garantirPrimeiroSlideDoBackdrop() {
    const primeiroSlide = document.querySelector('.arena-backdrop__slides .arena-backdrop__slide:first-child');
    if (primeiroSlide && primeiroSlide.dataset.src) {
      primeiroSlide.src = primeiroSlide.dataset.src;
      primeiroSlide.removeAttribute('data-src');
    }
  }

  function mostrar(aba, { empilhar = false } = {}) {
    if (!abas.includes(aba)) aba = 'partidas';
    if (aba === 'partidas') {
      garantirPrimeiroSlideDoBackdrop();
    }

    abas.forEach((nome) => {
      const coluna = document.getElementById(`tab-${nome}`);
      if (coluna) coluna.classList.toggle('mobile-active-tab', nome === aba);
    });
    grade.dataset.activeTab = aba;

    barra.querySelectorAll('[data-feed-tab]').forEach((link) => {
      const ativa = link.dataset.feedTab === aba;
      link.classList.toggle('is-active', ativa);
      link.classList.toggle('active', ativa); // classe usada por outros estilos da barra
      if (ativa) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });

    if (empilhar) {
      const nextUrl = new URL(window.location.href);
      nextUrl.searchParams.set('aba', aba);
      history.pushState({ ...(history.state || {}), feedTab: aba }, '', nextUrl.toString());
    }
  }

  document.addEventListener('click', (evento) => {
    const link = evento.target.closest('a[data-feed-tab]');
    if (!link || !celular.matches) return;
    if (evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.button !== 0) return;

    evento.preventDefault();
    const aba = link.dataset.feedTab;
    if (grade.dataset.activeTab !== aba) mostrar(aba, { empilhar: true });
    window.scrollTo({ top: 0, behavior: 'auto' });
  });

  window.addEventListener('popstate', () => {
    const daUrl = new URLSearchParams(window.location.search).get('aba');
    mostrar((history.state && history.state.feedTab) || daUrl || 'partidas');
  });

  history.replaceState({ ...(history.state || {}), feedTab: grade.dataset.activeTab || 'partidas' }, '');
})();
