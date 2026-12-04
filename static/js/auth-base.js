/* ======= Helper: pega csrftoken do cookie ======= */
function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
}

function escapeHtml(value) {
    return String(value == null ? '' : value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

window.escapeHtml = escapeHtml;

window.buildEsportefyWsUrl = function buildEsportefyWsUrl(path, queryString = '') {
    const explicitBase = String(window.ESPORTEFY_WS_BASE || '').trim().replace(/\/+$/, '');
    let base = explicitBase;

    if (!base) {
        const protocol = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
        const hostPart = ['8000', '8080'].includes(window.location.port)
            ? `${window.location.hostname}:8080`
            : window.location.host;
        base = `${protocol}${hostPart}`;
    }

    const normalizedPath = String(path || '/').startsWith('/') ? String(path) : `/${path}`;
    const rawQuery = queryString instanceof URLSearchParams
        ? queryString.toString()
        : String(queryString || '').replace(/^\?+/, '');

    return rawQuery ? `${base}${normalizedPath}?${rawQuery}` : `${base}${normalizedPath}`;
};

function sanitizeHttpUrl(value, options = {}) {
    const allowRelative = options.allowRelative === true;
    const fallback = Object.prototype.hasOwnProperty.call(options, 'fallback') ? options.fallback : '';
    const raw = String(value == null ? '' : value).trim();

    if (!raw) return fallback;

    if (allowRelative && raw.startsWith('/') && !raw.startsWith('//')) {
        return raw;
    }

    try {
        const parsed = new URL(raw, window.location.origin);
        if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
            return fallback;
        }
        return parsed.href;
    } catch (_) {
        return fallback;
    }
}

function sanitizeInternalUrl(value, fallback = '#') {
    const raw = String(value == null ? '' : value).trim();
    if (!raw) return fallback;

    if (raw.startsWith('/') && !raw.startsWith('//')) {
        return raw;
    }

    try {
        const parsed = new URL(raw, window.location.origin);
        if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
            return fallback;
        }
        if (parsed.origin !== window.location.origin) {
            return fallback;
        }
        return `${parsed.pathname}${parsed.search}${parsed.hash}`;
    } catch (_) {
        return fallback;
    }
}

function toastMeta(kind) {
    if (kind === 'greeting') return { title: 'Saudação', icon: 'bi-stars', css: 'is-warning' };
    if (kind === 'success') return { title: 'Sucesso!', icon: 'bi-check-circle-fill', css: 'is-success' };
    if (kind === 'error') return { title: 'Erro!', icon: 'bi-x-octagon-fill', css: 'is-error' };
    if (kind === 'warning') return { title: 'Atenção!', icon: 'bi-exclamation-triangle-fill', css: 'is-warning' };
    return { title: 'Aviso', icon: 'bi-info-circle-fill', css: 'is-info' };
}

function resolveRealtimeToastKind(data) {
    const text = `${data?.titulo || ''} ${data?.mensagem || ''}`.toLowerCase();
    if (text.includes('aceitou') || text.includes('confirmad') || text.includes('entrou')) return 'success';
    if (text.includes('recus') || text.includes('cancel') || text.includes('saiu')) return 'warning';
    if (text.includes('erro') || text.includes('falha')) return 'error';
    return 'info';
}

function showToast(kind, text, delayMs = 5000) {
    const stack = document.getElementById('toast-stack');
    if (!stack || !window.bootstrap) return;

    const meta = toastMeta(kind);
    const wrapper = document.createElement('div');
    wrapper.className = `toast esportefy-toast ${meta.css}`;
    wrapper.setAttribute('role', 'alert');
    wrapper.setAttribute('aria-live', 'assertive');
    wrapper.setAttribute('aria-atomic', 'true');
    wrapper.setAttribute('data-bs-delay', String(delayMs));
    wrapper.innerHTML = `
        <div class="toast-header">
            <i class="bi ${meta.icon} me-2"></i>
            <strong class="me-auto">${meta.title}</strong>
            <small class="text-white-50">agora</small>
            <button type="button" class="btn-close" data-bs-dismiss="toast" aria-label="Close"></button>
        </div>
        <div class="toast-body">${escapeHtml(text)}</div>
    `;

    stack.prepend(wrapper);
    const instance = new bootstrap.Toast(wrapper);
    instance.show();
}

function dismissAllToasts() {
    if (!window.bootstrap) return;
    const toastNodes = document.querySelectorAll('.toast.esportefy-toast');
    toastNodes.forEach((toastNode) => {
        const instance = bootstrap.Toast.getInstance(toastNode) || new bootstrap.Toast(toastNode);
        instance.hide();
    });
}

function playNotificationSound() {
    const audio = document.getElementById('notification-audio');
    if (!audio) return;
    try {
        audio.volume = 0.22;
        audio.currentTime = 0;
        const promise = audio.play();
        if (promise && typeof promise.then === 'function') {
            promise.then(() => {
                window.esportefyPendingSuccessSound = false;
            }).catch(() => {
                // Navegador bloqueou autoplay; guarda para tocar após desbloqueio por interação
                window.esportefyPendingSuccessSound = true;
            });
        }
    } catch (_) {}
}

function initFeedBrandAndLayoutSync() {
    const brand = document.getElementById('navBrandEsporteFY');
    if (!brand) return;

    const desktopUrl = brand.dataset.feedDesktopUrl || '/feed/';
    const mobileUrl = brand.dataset.feedMobileUrl || '/feed/?aba=partidas';
    const mobileQuery = window.matchMedia('(max-width: 991.98px)');

    function syncBrandHref() {
        brand.setAttribute('href', mobileQuery.matches ? mobileUrl : desktopUrl);
    }

    function checkFeedLayoutSwitch(e) {
        if (!window.location.pathname.includes('/feed/')) return;

        const url = new URL(window.location.href);
        if (!e.matches) {
            if (url.searchParams.has('aba')) {
                url.searchParams.delete('aba');
                window.history.replaceState(window.history.state, '', url.toString());
            }
        } else if (!url.searchParams.has('aba')) {
            const activeTab = document.querySelector('[data-active-tab]')?.dataset.activeTab || 'partidas';
            url.searchParams.set('aba', activeTab);
            window.history.replaceState({ ...(window.history.state || {}), feedTab: activeTab }, '', url.toString());
        }
    }

    syncBrandHref();

    if (typeof mobileQuery.addEventListener === 'function') {
        mobileQuery.addEventListener('change', (e) => {
            syncBrandHref();
            checkFeedLayoutSwitch(e);
        });
    } else if (typeof mobileQuery.addListener === 'function') {
        mobileQuery.addListener((e) => {
            syncBrandHref();
            checkFeedLayoutSwitch(e);
        });
    }
}

function unlockNotificationAudio() {
    const audio = document.getElementById('notification-audio');
    if (!audio || window.esportefyAudioUnlocked) return;

    try {
        audio.muted = true;
        const promise = audio.play();
        if (promise && typeof promise.then === 'function') {
            promise.then(() => {
                audio.pause();
                audio.currentTime = 0;
                audio.muted = false;
                window.esportefyAudioUnlocked = true;

                if (window.esportefyPendingSuccessSound) {
                    setTimeout(() => playNotificationSound(), 120);
                }
            }).catch(() => {
                audio.muted = false;
            });
        }
    } catch (_) {
        audio.muted = false;
    }
}

function readLoginGreetingPayload() {
    const node = document.getElementById('json-login-greeting-popup');
    if (!node) return null;

    try {
        const payload = JSON.parse(node.textContent || '{}');
        return payload && typeof payload === 'object' ? payload : null;
    } catch (_) {
        return null;
    }
}

const GREETING_TRACK_PREFIX = 'esportefy_greeting_track_';

function readJsonScriptValue(id) {
    const node = document.getElementById(id);
    if (!node) return null;

    try {
        return JSON.parse(node.textContent || 'null');
    } catch (_) {
        return null;
    }
}

function getCurrentGreetingPeriod(now = new Date()) {
    const hour = now.getHours();
    if (hour < 12) return 'morning';
    if (hour < 18) return 'afternoon';
    return 'night';
}

function getTodayKey(now = new Date()) {
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

function greetingTrackKey(userId) {
    return `${GREETING_TRACK_PREFIX}${String(userId || '')}`;
}

function loadGreetingTrack(userId) {
    if (!userId) return { day: '', shown: {} };

    try {
        const raw = localStorage.getItem(greetingTrackKey(userId));
        if (!raw) return { day: '', shown: {} };
        const parsed = JSON.parse(raw);
        const day = typeof parsed?.day === 'string' ? parsed.day : '';
        const shown = parsed?.shown && typeof parsed.shown === 'object' ? parsed.shown : {};
        return { day, shown };
    } catch (_) {
        return { day: '', shown: {} };
    }
}

function saveGreetingTrack(userId, track) {
    if (!userId) return;

    try {
        localStorage.setItem(greetingTrackKey(userId), JSON.stringify(track));
    } catch (_) {}
}

function wasGreetingShown(userId, dayKey, period) {
    const track = loadGreetingTrack(userId);
    if (track.day !== dayKey) return false;
    return Boolean(track.shown?.[period]);
}

function markGreetingShown(userId, dayKey, period) {
    const track = loadGreetingTrack(userId);
    const shown = track.day === dayKey ? { ...(track.shown || {}) } : {};
    shown[period] = true;
    saveGreetingTrack(userId, { day: dayKey, shown });
}

function resolvePeriodFromVariant(variant) {
    if (variant === 'morning' || variant === 'afternoon' || variant === 'night') {
        return variant;
    }
    return getCurrentGreetingPeriod();
}

function buildPeriodicGreetingPayload(period, username) {
    if (period === 'morning') {
        return {
            title: `Bom dia, ${username}`,
            message: 'Partiu marcar uma partida hoje?',
        };
    }

    if (period === 'afternoon') {
        return {
            title: `Boa tarde, ${username}`,
            message: 'Bora achar uma partida agora?',
        };
    }

    return {
        title: `Boa noite, ${username}`,
        message: 'Noite perfeita pra jogar mais uma.',
    };
}

function showGreetingToast(payload) {
    const title = String(payload?.title || 'Bem-vindo').trim();
    const message = String(payload?.message || 'Que bom te ver por aqui!').trim();
    const text = title ? `${title}. ${message}` : message;
    showToast('greeting', text, 5500);
    playNotificationSound();
}

function maybeShowPeriodicGreeting() {
    const userId = readJsonScriptValue('json-user-id');
    const username = readJsonScriptValue('json-username');
    if (!userId || !username) return;

    const now = new Date();
    const dayKey = getTodayKey(now);
    const currentPeriod = getCurrentGreetingPeriod(now);

    if (wasGreetingShown(userId, dayKey, currentPeriod)) {
        return;
    }

    const loginPayload = readLoginGreetingPayload();
    if (loginPayload) {
        const loginPeriod = resolvePeriodFromVariant(loginPayload.variant);
        showGreetingToast(loginPayload);
        markGreetingShown(userId, dayKey, loginPeriod);
        return;
    }

    const periodicPayload = buildPeriodicGreetingPayload(currentPeriod, username);
    showGreetingToast(periodicPayload);
    markGreetingShown(userId, dayKey, currentPeriod);
}

function msUntilNextGreetingBoundary(now = new Date()) {
    const next = new Date(now);
    const hour = now.getHours();

    if (hour < 12) {
        next.setHours(12, 0, 0, 0);
    } else if (hour < 18) {
        next.setHours(18, 0, 0, 0);
    } else {
        next.setDate(next.getDate() + 1);
        next.setHours(0, 0, 0, 0);
    }

    return Math.max(1000, next.getTime() - now.getTime() + 1000);
}

function scheduleNextGreetingCheck() {
    if (window.esportefyGreetingTimeoutId) {
        clearTimeout(window.esportefyGreetingTimeoutId);
    }

    const delay = msUntilNextGreetingBoundary();
    window.esportefyGreetingTimeoutId = setTimeout(() => {
        maybeShowPeriodicGreeting();
        scheduleNextGreetingCheck();
    }, delay);
}

function initPeriodicGreetingNotifications() {
    maybeShowPeriodicGreeting();
    scheduleNextGreetingCheck();

    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            maybeShowPeriodicGreeting();
            scheduleNextGreetingCheck();
        }
    });
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initPeriodicGreetingNotifications, { once: true });
} else {
    initPeriodicGreetingNotifications();
}

function triggerPopupTeste() {
    const tests = [
        { type: 'success', msg: 'Teste de amizade: João aceitou sua solicitação.', time: 100 },
        { type: 'success', msg: 'Teste de partida: sua partida "Futebol de Sexta" foi criada.', time: 1250 },
        { type: 'success', msg: 'Teste de presença: você confirmou entrada na partida "Pelada no Flamengo".', time: 2400 },
        { type: 'warning', msg: 'Teste de saída: você saiu da partida "Pelada no Flamengo".', time: 3550 },
        { type: 'warning', msg: 'Teste de cancelamento: a partida "Tênis de Amanhã" foi cancelada.', time: 4700 },
        { type: 'info', msg: 'Teste de confirmação: Lucas confirmou presença na sua partida "Pelada no Flamengo".', time: 5850 },
        { type: 'info', msg: 'Teste LGPD: seu arquivo de dados pessoais já está disponível para download.', time: 7000 },
        { type: 'info', msg: 'Teste de mensagem: você recebeu uma nova conversa de contato123.', time: 8150 },
        { type: 'warning', msg: 'Teste de sessão: sua conta foi acessada em outro dispositivo.', time: 9300 },
        { type: 'error', msg: 'Teste LGPD: não foi possível exportar seus dados pessoais agora.', time: 10450 },
        { type: 'info', msg: 'Teste de amizade: solicitação enviada para Marina.', time: 11700 },
        { type: 'info', msg: 'Teste de amizade: você e Pedro agora são amigos.', time: 12900 },
        { type: 'warning', msg: 'Teste de amizade: pedido de Ana recusado.', time: 14100 },
        { type: 'info', msg: 'Teste de amizade: você não é mais amigo(a) de Carlos.', time: 15300 },
        { type: 'info', msg: 'Teste de feed: a partida "Vôlei no Centro" recebeu uma nova avaliação.', time: 16500 },
        { type: 'success', msg: 'Teste de RSVP: sua inscrição na partida "Treino de Basquete" foi confirmada.', time: 17700 },
        { type: 'warning', msg: 'Teste de RSVP: você cancelou sua presença na partida "Treino de Basquete".', time: 18900 },
        { type: 'info', msg: 'Teste de perfil: alguém interagiu com o seu perfil.', time: 20100 },
        { type: 'info', msg: 'Teste de sistema: uma notificação genérica foi recebida.', time: 21300 }
    ];
    
    tests.forEach(test => {
        setTimeout(() => {
            showToast(test.type, test.msg, 6000);
            playNotificationSound();
        }, test.time);
    });
}

const HIDDEN_FRIEND_REQUESTS_KEY = 'esportefy_hidden_friend_request_notifications';
const NOTIFICATION_HISTORY_PREFIX = 'esportefy_notification_history_';

function notificationHistoryKey(userId) {
    return `${NOTIFICATION_HISTORY_PREFIX}${String(userId || '')}`;
}

function loadNotificationHistory(userId) {
    if (!userId) return [];
    try {
        const raw = localStorage.getItem(notificationHistoryKey(userId));
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) return [];

        const filtered = parsed.filter((item) => {
            const message = String(item?.mensagem || '').toLowerCase();
            return !(
                message.includes('sua solicitação para')
                && message.includes('foi enviada com sucesso')
            );
        });

        if (filtered.length !== parsed.length) {
            try {
                localStorage.setItem(notificationHistoryKey(userId), JSON.stringify(filtered));
            } catch (_) {}
        }

        return filtered.map(normalizeNotificationHistoryItem);
    } catch (_) {
        return [];
    }
}

function resolveNotificationDate(...rawValues) {
    for (const raw of rawValues) {
        if (!raw) continue;
        const parsed = new Date(raw);
        if (!Number.isNaN(parsed.getTime())) {
            return parsed;
        }
    }
    return new Date();
}

function formatRelativeNotificationTime(dateValue) {
    const now = Date.now();
    const target = dateValue instanceof Date ? dateValue.getTime() : new Date(dateValue).getTime();
    if (Number.isNaN(target)) return 'agora';

    const diffSeconds = Math.max(0, Math.floor((now - target) / 1000));
    if (diffSeconds < 60) return 'agora';

    const diffMinutes = Math.floor(diffSeconds / 60);
    if (diffMinutes < 60) return `há ${diffMinutes} min`;

    const diffHours = Math.floor(diffMinutes / 60);
    if (diffHours < 24) return `há ${diffHours} h`;

    const diffDays = Math.floor(diffHours / 24);
    return `há ${diffDays} d`;
}

function normalizeNotificationHistoryItem(item) {
    if (!item || typeof item !== 'object') return item;
    const timestampIso = item.timestamp_iso || item.timestampIso || null;
    const resolvedDate = resolveNotificationDate(timestampIso, item.timestamp);

    return {
        ...item,
        timestamp_iso: resolvedDate.toISOString(),
    };
}

function saveNotificationHistory(userId, items) {
    if (!userId) return;
    try {
        localStorage.setItem(notificationHistoryKey(userId), JSON.stringify(items));
    } catch (_) {}
}

function appendNotificationHistoryItem(userId, item) {
    if (!userId || !item) return;
    const items = loadNotificationHistory(userId);
    items.unshift(normalizeNotificationHistoryItem(item));
    saveNotificationHistory(userId, items.slice(0, 60));
}

function removeNotificationHistoryItem(userId, notificationId) {
    if (!userId || !notificationId) return;
    const filtered = loadNotificationHistory(userId).filter((item) => item.notificationId !== notificationId);
    saveNotificationHistory(userId, filtered);
}

function clearNotificationHistory(userId) {
    if (!userId) return;
    saveNotificationHistory(userId, []);
}

function buildRealtimeNotificationContent(entry) {
    const remetente = escapeHtml(entry.remetente || 'Contato');
    const mensagem = escapeHtml(entry.mensagem || 'Nova notificação recebida.');
    const notificationScope = entry.notification_scope || (entry.foto_url ? 'user' : 'system');
    const senderLabel = notificationScope === 'system' ? 'Sistema' : remetente;
    const avatarUrl = sanitizeHttpUrl(entry.foto_url, { allowRelative: true, fallback: '' });
    const avatar = notificationScope === 'system'
        ? `<div class="bg-primary rounded-circle d-flex align-items-center justify-content-center text-white" style="width: 40px; height: 40px;"><i class="bi bi-bell-fill"></i></div>`
        : (avatarUrl
            ? `<img src="${escapeHtml(avatarUrl)}" alt="" class="rounded-circle" width="40" height="40" style="object-fit: cover;" loading="lazy">`
            : `<div class="bg-secondary rounded-circle d-flex align-items-center justify-content-center text-white" style="width: 40px; height: 40px;">${senderLabel.charAt(0).toUpperCase()}</div>`);

    const link = sanitizeInternalUrl(entry.conversa_url, '#');
    const receivedAt = resolveNotificationDate(entry.timestamp_iso, entry.timestampIso, entry.timestamp);
    const timestamp = escapeHtml(formatRelativeNotificationTime(receivedAt));

    return `
        <div class="rt-notification">
            <a href="${link}" class="rt-notification__link d-flex align-items-center text-decoration-none text-light gap-2 p-2 border-bottom border-secondary-subtle">
                <div class="flex-shrink-0">
                    ${avatar}
                </div>
                <div class="flex-grow-1 overflow-hidden">
                    <div class="d-flex justify-content-between align-items-center gap-2">
                        <h6 class="mb-0 fw-bold text-truncate rt-notification__sender" style="font-size: 0.9rem;">${senderLabel}</h6>
                        <small class="text-secondary rt-notification__time" style="font-size: 0.7rem;">${timestamp}</small>
                    </div>
                    <p class="mb-0 text-secondary small rt-notification__message">${mensagem}</p>
                </div>
            </a>
            <button type="button" class="rt-notification__toggle" aria-expanded="false" aria-label="Expandir notificação">
                <i class="bi bi-chevron-down"></i>
            </button>
        </div>
    `;
}

document.addEventListener('click', (event) => {
    const toggleBtn = event.target.closest('.rt-notification__toggle');
    if (!toggleBtn) return;

    event.preventDefault();
    event.stopPropagation();

    const wrapper = toggleBtn.closest('.notificacao-item');
    if (!wrapper) return;

    const expanded = wrapper.classList.toggle('is-expanded');
    toggleBtn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    toggleBtn.setAttribute('aria-label', expanded ? 'Recolher notificação' : 'Expandir notificação');

    const icon = toggleBtn.querySelector('i');
    if (icon) {
        icon.classList.toggle('bi-chevron-up', expanded);
        icon.classList.toggle('bi-chevron-down', !expanded);
    }
});

function prependRealtimeNotificationToLists(notificationId, contentHtml) {
    const listas = getNotificationLists();
    if (!listas.length) return;

    listas.forEach((lista) => {
        const item = document.createElement('div');
        item.classList.add('notificacao-item');
        item.dataset.notificationId = notificationId;
        item.innerHTML = `
            <button type="button" class="btn-close-notificacao" aria-label="Excluir notificação" onclick="event.preventDefault(); event.stopPropagation(); dismissNotificationById('${notificationId}')">
                <i class="bi bi-x-lg"></i>
            </button>
            ${contentHtml}
        `;
        lista.prepend(item);
    });

    syncNotificationPlaceholder();
}

function renderStoredNotificationHistory(userId) {
    const history = loadNotificationHistory(userId);
    if (!history.length) return;

    history.slice().reverse().forEach((entry) => {
        const html = buildRealtimeNotificationContent(entry);
        prependRealtimeNotificationToLists(entry.notificationId, html);
    });
}

function loadHiddenFriendRequestIds() {
    try {
        const raw = localStorage.getItem(HIDDEN_FRIEND_REQUESTS_KEY);
        if (!raw) return new Set();
        const parsed = JSON.parse(raw);
        if (!Array.isArray(parsed)) return new Set();
        return new Set(parsed.map((id) => String(id)));
    } catch (_) {
        return new Set();
    }
}

let hiddenFriendRequestIds = loadHiddenFriendRequestIds();

function persistHiddenFriendRequestIds() {
    try {
        localStorage.setItem(HIDDEN_FRIEND_REQUESTS_KEY, JSON.stringify(Array.from(hiddenFriendRequestIds)));
    } catch (_) {}
}

function removeNotificationItemById(notificationId) {
    if (!notificationId) return;
    const nodes = document.querySelectorAll(`.notificacao-item[data-notification-id="${notificationId}"]`);
    nodes.forEach((node) => node.remove());
    syncNotificationPlaceholder();
}

function dismissNotificationById(notificationId) {
    removeNotificationHistoryItem(window.esportefyCurrentUserId, notificationId);
    removeNotificationItemById(notificationId);
}

function collapseExpandedNotifications() {
    document.querySelectorAll('.notificacao-item.is-expanded').forEach((item) => {
        item.classList.remove('is-expanded');
    });

    document.querySelectorAll('.rt-notification__toggle').forEach((btn) => {
        btn.setAttribute('aria-expanded', 'false');
        btn.setAttribute('aria-label', 'Expandir notificação');
        const icon = btn.querySelector('i');
        if (icon) {
            icon.classList.add('bi-chevron-down');
            icon.classList.remove('bi-chevron-up');
        }
    });
}

function dismissFriendNotification(solicitacaoId) {
    const key = String(solicitacaoId);
    hiddenFriendRequestIds.add(key);
    persistHiddenFriendRequestIds();

    const nodes = document.querySelectorAll(`.notificacao-item-amizade[data-solicitacao-id="${key}"]`);
    nodes.forEach((node) => node.remove());
    syncNotificationPlaceholder();
}

function clearAllNotifications() {
    document.querySelectorAll('.notificacao-item-amizade[data-solicitacao-id]').forEach((node) => {
        const id = node.dataset.solicitacaoId;
        if (id) hiddenFriendRequestIds.add(String(id));
    });
    persistHiddenFriendRequestIds();

    getNotificationLists().forEach((lista) => {
        lista.querySelectorAll('.notificacao-item-amizade, .notificacao-item').forEach((node) => node.remove());
    });

    clearNotificationHistory(window.esportefyCurrentUserId);

    syncNotificationPlaceholder();
}

function getNotificationLists() {
    const desktop = document.getElementById('lista-notificacoes');
    const mobile = document.getElementById('lista-notificacoes-mobile');
    return [desktop, mobile].filter(Boolean);
}

function getPrimaryNotificationList() {
    return document.getElementById('lista-notificacoes')
        || document.getElementById('lista-notificacoes-mobile');
}

function getNotificationBadges() {
    return [
        document.getElementById('badge-notificacoes'),
        document.getElementById('badge-notificacoes-mobile'),
    ].filter(Boolean);
}

function pulseNotificationBadges() {
    getNotificationBadges().forEach((badge) => {
        badge.classList.add('badge-animada');
        setTimeout(() => badge.classList.remove('badge-animada'), 500);
    });
}

function updateNotificationBadge() {
    const lista = getPrimaryNotificationList();
    const badges = getNotificationBadges();
    if (!badges.length) return;

    const total = lista
        ? lista.querySelectorAll('.notificacao-item-amizade, .notificacao-item').length
        : 0;

    badges.forEach((badge) => {
        if (total > 0) {
            badge.textContent = String(total);
            badge.classList.remove('d-none');
        } else {
            badge.textContent = '0';
            badge.classList.add('d-none');
        }
    });
}

function syncNotificationPlaceholder() {
    const listas = getNotificationLists();
    if (!listas.length) return;

    listas.forEach((lista) => {
        const hasItems = lista.querySelectorAll('.notificacao-item-amizade, .notificacao-item').length > 0;
        let placeholder = lista.querySelector('.placeholder-msg');

        if (!hasItems && !placeholder) {
            placeholder = document.createElement('div');
            placeholder.className = 'placeholder-msg px-3 py-3 text-muted small text-center';
            placeholder.textContent = 'Sem notificações no momento.';
            lista.appendChild(placeholder);
        }

        if (hasItems && placeholder) {
            placeholder.remove();
        }
    });

    updateNotificationBadge();
}

/* ─── GERENCIADOR DE NOTIFICAÇÕES DE AMIZADE ─── */
async function carregarSolicitacoesAmizade() {
    try {
        const response = await fetch('/perfis/api/solicitacoes/', {
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        });
        
        if (!response.ok) return;
        
        const data = await response.json();
        renderizarSolicitacoes(data.recebidas || []);
    } catch (err) {
        console.error('Erro ao carregar solicitações:', err);
    }
}

function renderizarSolicitacoes(recebidas) {
    const listas = getNotificationLists();
    if (!listas.length) return;

    const recebidasVisiveis = recebidas.filter((sol) => !hiddenFriendRequestIds.has(String(sol.id)));

    listas.forEach((lista) => {
        lista.querySelectorAll('.notificacao-item-amizade').forEach((node) => node.remove());
    });

    // Renderizar recebidas
    recebidasVisiveis.forEach(sol => {
        const safeId = Number.parseInt(sol.id, 10);
        if (!Number.isFinite(safeId) || safeId <= 0) {
            return;
        }

        const safeUsername = escapeHtml(sol.username || 'Usuário');
        const safeFotoUrl = sanitizeHttpUrl(sol.foto_url, {
            allowRelative: true,
            fallback: '/media/fotos_perfil/default.jpg',
        });

        const itemHtml = `
            <img src="${escapeHtml(safeFotoUrl)}" alt="${safeUsername}" loading="lazy">
            <div class="info">
                <div class="username">${safeUsername}</div>
                <div class="tipo">Quer ser seu amigo</div>
            </div>
            <div class="notificacao-acoes">
                <button type="button" class="btn-sm btn-accept" aria-label="Aceitar amizade de ${safeUsername}" onclick="event.preventDefault(); event.stopPropagation(); aceitarAmizade(${safeId}, this)">
                    <i class="bi bi-check"></i>
                </button>
                <button type="button" class="btn-sm btn-reject" aria-label="Recusar amizade de ${safeUsername}" onclick="event.preventDefault(); event.stopPropagation(); recusarAmizade(${safeId}, this)">
                    <i class="bi bi-x"></i>
                </button>
                <button type="button" class="btn-sm btn-dismiss" onclick="event.preventDefault(); event.stopPropagation(); dismissFriendNotification(${safeId})" aria-label="Excluir notificação">
                    <i class="bi bi-trash3"></i>
                </button>
            </div>
        `;

        listas.forEach((lista) => {
            const item = document.createElement('div');
            item.className = 'notificacao-item-amizade';
            item.dataset.solicitacaoId = String(sol.id);
            item.innerHTML = itemHtml;
            lista.prepend(item);
        });
    });

    syncNotificationPlaceholder();
}

async function aceitarAmizade(solicitacaoId, botao) {
    const token = getCookie('csrftoken');
    hiddenFriendRequestIds.delete(String(solicitacaoId));
    persistHiddenFriendRequestIds();
    
    try {
        const response = await fetch(`/perfis/solicitacao/aceitar/${solicitacaoId}/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': token,
                'X-Requested-With': 'XMLHttpRequest'
            }
        });

        if (response.ok) {
            const itensRelacionados = document.querySelectorAll(`.notificacao-item-amizade[data-solicitacao-id="${solicitacaoId}"]`);
            itensRelacionados.forEach((node) => {
                node.innerHTML = `<div class="py-2 px-3 text-success small"><i class="bi bi-check-circle"></i> Amizade aceita!</div>`;
            });
            setTimeout(() => {
                itensRelacionados.forEach((node) => node.remove());
                syncNotificationPlaceholder();
                actualizarBadge();
            }, 1500);
            showToast('success', 'Novo amigo adicionado!', 5000);
            playNotificationSound();
        }
    } catch (err) {
        console.error('Erro ao aceitar:', err);
        showToast('error', 'Erro ao aceitar solicitação', 5000);
    }
}

async function recusarAmizade(solicitacaoId, botao) {
    const token = getCookie('csrftoken');
    hiddenFriendRequestIds.delete(String(solicitacaoId));
    persistHiddenFriendRequestIds();
    
    try {
        const response = await fetch(`/perfis/solicitacao/recusar/${solicitacaoId}/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': token,
                'X-Requested-With': 'XMLHttpRequest'
            }
        });

        if (response.ok) {
            const itensRelacionados = document.querySelectorAll(`.notificacao-item-amizade[data-solicitacao-id="${solicitacaoId}"]`);
            itensRelacionados.forEach((node) => {
                node.innerHTML = `<div class="py-2 px-3 text-muted small"><i class="bi bi-x-circle"></i> Recusado</div>`;
            });
            setTimeout(() => {
                itensRelacionados.forEach((node) => node.remove());
                syncNotificationPlaceholder();
                actualizarBadge();
            }, 1500);
            showToast('info', 'Solicitação recusada', 5000);
            playNotificationSound();
        }
    } catch (err) {
        console.error('Erro ao recusar:', err);
        showToast('error', 'Erro ao recusar solicitação', 5000);
    }
}

function actualizarBadge() {
    carregarSolicitacoesAmizade();
}

let notificationPollIntervalId = null;

function shouldPollNotifications() {
    return document.visibilityState === 'visible';
}

function startNotificationPolling() {
    if (notificationPollIntervalId) return;
    notificationPollIntervalId = setInterval(() => {
        if (!shouldPollNotifications()) return;
        carregarSolicitacoesAmizade();
    }, 30000);
}

function stopNotificationPolling() {
    if (!notificationPollIntervalId) return;
    clearInterval(notificationPollIntervalId);
    notificationPollIntervalId = null;
}

// Carregar solicitações ao abrir o dropdown
document.addEventListener('DOMContentLoaded', () => {
    initFeedBrandAndLayoutSync();

    const notificDropdown = document.getElementById('notificacoesDropdown');
    const notificacoesDesktopMenu = document.querySelector('.notificacoes-dropdown');

    if (notificacoesDesktopMenu) {
        notificacoesDesktopMenu.addEventListener('click', (event) => {
            if (event.target.closest('.rt-notification__toggle')) {
                return;
            }
            const link = event.target.closest('a.rt-notification__link[href]');
            if (link) {
                const href = (link.getAttribute('href') || '').trim();
                if (!href || href === '#') {
                    event.preventDefault();
                    event.stopPropagation();
                }
                return;
            }
            event.stopPropagation();
        });
    }

    if (notificDropdown) {
        notificDropdown.addEventListener('click', carregarSolicitacoesAmizade);
        const dropdownRoot = notificDropdown.closest('.dropdown');
        if (dropdownRoot) {
            dropdownRoot.addEventListener('hidden.bs.dropdown', collapseExpandedNotifications);
        } else {
            notificDropdown.addEventListener('hidden.bs.dropdown', collapseExpandedNotifications);
        }
        // Carregar também no início
        carregarSolicitacoesAmizade();
        // Polling leve: evita chamadas contínuas quando a aba está em segundo plano.
        startNotificationPolling();
    }

    const clearDesktop = document.getElementById('btn-limpar-notificacoes');
    if (clearDesktop) {
        clearDesktop.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            clearAllNotifications();
        });
    }

    const clearMobile = document.getElementById('btn-limpar-notificacoes-mobile');
    if (clearMobile) {
        clearMobile.addEventListener('click', (event) => {
            event.preventDefault();
            clearAllNotifications();
        });
    }

    syncNotificationPlaceholder();

    document.addEventListener('visibilitychange', () => {
        if (shouldPollNotifications()) {
            carregarSolicitacoesAmizade();
            startNotificationPolling();
        } else {
            stopNotificationPolling();
        }
    });
});

document.addEventListener("DOMContentLoaded", () => {
    window.esportefyAudioUnlocked = false;
    window.esportefyPendingSuccessSound = false;

    // Desbloqueia áudio na primeira interação do usuário (política dos navegadores)
    const unlockOnce = () => unlockNotificationAudio();
    document.addEventListener('click', unlockOnce, { once: true });
    document.addEventListener('keydown', unlockOnce, { once: true });
    document.addEventListener('touchstart', unlockOnce, { once: true });
    document.addEventListener('pointerdown', unlockOnce, { once: true });
    document.addEventListener('mousemove', unlockOnce, { once: true });
    document.addEventListener('wheel', unlockOnce, { once: true });

    // Inicializa toasts renderizados pelo servidor
    var toastElList = [].slice.call(document.querySelectorAll('.toast'));
    toastElList.map(function (toastEl) {
      return new bootstrap.Toast(toastEl).show();
    });

    // Toca som para qualquer mensagem do backend, não apenas sucesso
    const hasAnyToast = toastElList.length > 0;
    if (hasAnyToast) {
        window.esportefyPendingSuccessSound = true;
        setTimeout(() => playNotificationSound(), 160);
        setTimeout(() => {
            if (window.esportefyPendingSuccessSound) {
                playNotificationSound();
            }
        }, 900);
    }

    // --- Lógica de Notificações ---
    const userIdElement = document.getElementById('json-user-id');
    const usernameElement = document.getElementById('json-username');
    const wsTokenElement = document.getElementById('json-ws-token');
    const sessionKeyElement = document.getElementById('json-session-key');

    const userId = userIdElement ? JSON.parse(userIdElement.textContent) : null;
    const username = usernameElement ? JSON.parse(usernameElement.textContent) : null;
    const wsToken = wsTokenElement ? JSON.parse(wsTokenElement.textContent) : null;
    const sessionKey = sessionKeyElement ? JSON.parse(sessionKeyElement.textContent) : null;

    window.esportefyCurrentUserId = userId;
    renderStoredNotificationHistory(userId);

    if (userId && username && wsToken) {
        initNotificationSocket(userId, username, wsToken, sessionKey);
    }

    function initNotificationSocket(uid, uname, token, session) {
        const WS_BACKOFF_DELAYS = [1000, 2000, 5000, 15000];
        let backoffIndex = 0;
        let reconnectTimer = null;
        let pendingReconnectOnVisible = false;
        let forcedLogout = false;

        const sessionParam = session ? `&session=${encodeURIComponent(session)}` : '';
        const query = `user=${encodeURIComponent(uid)}&username=${encodeURIComponent(uname)}&token=${encodeURIComponent(token)}${sessionParam}`;

        function scheduleReconnect() {
            if (forcedLogout) return;
            if (reconnectTimer) {
                clearTimeout(reconnectTimer);
                reconnectTimer = null;
            }
            if (document.hidden) {
                pendingReconnectOnVisible = true;
                return;
            }
            const delay = WS_BACKOFF_DELAYS[Math.min(backoffIndex, WS_BACKOFF_DELAYS.length - 1)];
            backoffIndex += 1;
            reconnectTimer = setTimeout(() => {
                reconnectTimer = null;
                connect();
            }, delay);
        }

        function connect() {
            if (forcedLogout) return;
            if (document.hidden) {
                pendingReconnectOnVisible = true;
                return;
            }

            const existing = window.notificationSocket;
            if (existing && (existing.readyState === WebSocket.OPEN || existing.readyState === WebSocket.CONNECTING)) {
                return;
            }

            const url = window.buildEsportefyWsUrl('/ws/notifications/', query);

            try {
                const socket = new WebSocket(url);
                window.notificationSocket = socket;

                socket.onopen = () => {
                    backoffIndex = 0;
                    pendingReconnectOnVisible = false;
                };

                socket.onclose = () => {
                    scheduleReconnect();
                };

                socket.onerror = () => {};

                socket.onmessage = (e) => {
                    let data;
                    try {
                        data = JSON.parse(e.data);
                    } catch (_) {
                        return;
                    }

                    document.dispatchEvent(new CustomEvent('esportefy:notification', { detail: data }));

                    if (data.type === 'force_logout') {
                        forcedLogout = true;
                        showToast('warning', data.mensagem || 'Sua sessão foi encerrada por novo login.', 4000);
                        setTimeout(() => {
                            window.location.href = '/accounts/logout/?forced=1';
                        }, 700);
                        return;
                    }

                    // Verificar se é um evento de amizade
                    if (data.type === 'send_generic_notification' || data.type === 'amizade_notification') {
                        carregarSolicitacoesAmizade();
                        const popupOnly = Boolean(data.transient_popup_only);

                        const scope = data.notification_scope || (data.type === 'amizade_notification' ? 'user' : 'system');
                        const conteudoHTML = buildRealtimeNotificationContent({
                            remetente: data.remetente || 'Sistema',
                            mensagem: data.mensagem || 'Nova notificação recebida.',
                            foto_url: data.foto_url || '',
                            notification_scope: scope,
                            conversa_url: data.conversa_url || '/feed/',
                            timestamp: data.timestamp || 'agora',
                            timestamp_iso: data.timestamp_iso || new Date().toISOString(),
                        });

                        if (!popupOnly) {
                            const notificationId = `rt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
                            appendNotificationHistoryItem(uid, {
                                notificationId,
                                remetente: data.remetente || 'Sistema',
                                mensagem: data.mensagem || 'Nova notificação recebida.',
                                foto_url: data.foto_url || '',
                                notification_scope: scope,
                                conversa_url: data.conversa_url || '/feed/',
                                timestamp: data.timestamp || 'agora',
                                timestamp_iso: data.timestamp_iso || new Date().toISOString(),
                            });
                            prependRealtimeNotificationToLists(notificationId, conteudoHTML);
                            pulseNotificationBadges();
                        }

                        showToast(resolveRealtimeToastKind(data), data.mensagem || 'Nova notificação recebida.', 6000);
                        playNotificationSound();
                        return;
                    }

                    let conteudoHTML = '';
                    let popupTexto = data.mensagem || 'Você tem uma nova notificação.';

                    if (data.type === 'new_message_notification') {
                        conteudoHTML = buildRealtimeNotificationContent(data);
                        popupTexto = `${data.remetente || 'Contato'}: ${data.mensagem || 'Nova mensagem recebida.'}`;
                    } else if (data.type === 'notification') {
                        conteudoHTML = buildRealtimeNotificationContent(data);
                        // Notificações de sistema não precisam dos dois pontos (":") para não parecer chat
                        popupTexto = `${data.remetente || 'Aviso'} ${data.mensagem || ''}`;
                    } else {
                        conteudoHTML = `
                            <div class="d-flex align-items-center gap-2 p-2 border-bottom">
                                <i class="bi bi-bell-fill text-warning fs-4"></i>
                                <div>
                                    <h6 class="mb-0 small fw-bold">Nova notificação</h6>
                                    <small class="text-muted">Você tem uma nova interação.</small>
                                </div>
                            </div>
                        `;
                    }

                    showToast(resolveRealtimeToastKind(data), popupTexto, 6000);
                    playNotificationSound();

                    const notificationId = `rt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
                    appendNotificationHistoryItem(uid, {
                        notificationId,
                        remetente: data.remetente || 'Contato',
                        mensagem: data.mensagem || 'Nova notificação recebida.',
                        foto_url: data.foto_url || '',
                        conversa_url: data.conversa_url || '/feed/',
                        timestamp: data.timestamp || 'agora',
                        timestamp_iso: data.timestamp_iso || new Date().toISOString(),
                    });
                    prependRealtimeNotificationToLists(notificationId, conteudoHTML);
                    pulseNotificationBadges();
                };
            } catch (_) {
                scheduleReconnect();
            }
        }

        document.addEventListener('visibilitychange', () => {
            if (forcedLogout) return;
            if (document.hidden) {
                if (reconnectTimer) {
                    clearTimeout(reconnectTimer);
                    reconnectTimer = null;
                    pendingReconnectOnVisible = true;
                }
                return;
            }
            const sock = window.notificationSocket;
            const isDead = !sock || sock.readyState === WebSocket.CLOSED || sock.readyState === WebSocket.CLOSING;
            if (pendingReconnectOnVisible || isDead) {
                pendingReconnectOnVisible = false;
                if (reconnectTimer) {
                    clearTimeout(reconnectTimer);
                    reconnectTimer = null;
                }
                connect();
            }
        });

        connect();
    }

    const mobileNav = document.getElementById('mobileBottomNav');
    const topNotificationsBtn = document.getElementById('navTopNotificacoesBtn');

    const openNotifications = () => {
        carregarSolicitacoesAmizade();

        if (window.matchMedia('(max-width: 991.98px)').matches) {
            const mobileModalEl = document.getElementById('mobileNotificationsModal');
            if (mobileModalEl) {
                const modal = bootstrap.Modal.getOrCreateInstance(mobileModalEl);
                modal.show();
            }
        } else {
            const dropdownEl = document.getElementById('notificacoesDropdown');
            if (dropdownEl) {
                const drop = bootstrap.Dropdown.getOrCreateInstance(dropdownEl);
                drop.show();
            }
        }
    };

    const closeMobileNotifications = () => {
        const mobileModalEl = document.getElementById('mobileNotificationsModal');
        if (!mobileModalEl) return;
        const modal = bootstrap.Modal.getInstance(mobileModalEl);
        if (modal) {
            modal.hide();
        }
    };

    if (topNotificationsBtn) {
        topNotificationsBtn.addEventListener('click', (event) => {
            event.preventDefault();
            openNotifications();
        });
    }

    if (mobileNav) {
        mobileNav.addEventListener('click', () => {
            closeMobileNotifications();
        });
    }

    document.addEventListener('hidden.bs.modal', () => {
        if (!document.querySelector('.modal.show')) {
            document.body.classList.remove('modal-open');
            document.body.style.removeProperty('overflow');
            document.body.style.removeProperty('padding-right');
            document.querySelectorAll('.modal-backdrop').forEach((el) => el.remove());
        }
    });

    // Fallback silencioso para avatares/banners ausentes em disco efêmero (/media/)
    const applyMediaFallback = (img) => {
        if (!(img instanceof HTMLImageElement)) return;
        const src = img.getAttribute('src') || '';
        if (!src.includes('/media/fotos_perfil/') && !src.includes('/media/banners_perfil/')) return;
        if (img.dataset.mediaFallbackApplied) return;
        img.dataset.mediaFallbackApplied = '1';

        if (img.id === 'banner-preview-img') {
            img.classList.remove('visible');
            img.removeAttribute('src');
            document.getElementById('banner-drop-zone')?.classList.remove('has-image');
            const placeholder = document.getElementById('banner-placeholder');
            if (placeholder) placeholder.style.display = '';
            return;
        }

        if (img.id === 'avatar-preview-live') {
            img.hidden = true;
            img.removeAttribute('src');
            const initial = document.querySelector('.profile-preview__initial');
            if (initial) initial.hidden = false;
            return;
        }

        img.style.display = 'none';
    };

    document.addEventListener('error', (event) => {
        applyMediaFallback(event.target);
    }, true);

    document.querySelectorAll('img[src*="/media/fotos_perfil/"], img[src*="/media/banners_perfil/"]').forEach((img) => {
        if (img.complete && img.naturalWidth === 0) {
            applyMediaFallback(img);
        }
    });
});
