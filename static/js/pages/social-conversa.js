document.addEventListener('DOMContentLoaded', () => {
    const chatLog = document.getElementById('chat-log');
    const chatForm = document.getElementById('chat-form');
    const messageInput = document.getElementById('chat-message-input');
    const imageInput = document.getElementById('id_imagem');
    const previewContainer = document.getElementById('image-preview-container');
    const previewImage = document.getElementById('image-preview');
    const removeImageBtn = document.getElementById('remove-image-btn');

    if (!chatLog || !chatForm || !messageInput) return;

    const csrfInput = document.querySelector('[name=csrfmiddlewaretoken]');
    const csrfToken = csrfInput ? csrfInput.value : '';

    const outroEl = document.getElementById('json-outro-usuario-username');
    const meuEl = document.getElementById('json-meu-usuario-username');
    if (!outroEl || !meuEl) return;

    const otherUsername = JSON.parse(outroEl.textContent);
    const meuUsuarioUsername = JSON.parse(meuEl.textContent);

    const userIdEl = document.getElementById('json-user-id');
    const wsTokenEl = document.getElementById('json-ws-token');
    const wsUserId = userIdEl ? JSON.parse(userIdEl.textContent) : '';
    const wsAuthToken = wsTokenEl ? JSON.parse(wsTokenEl.textContent) : '';

    function buildFallbackWsBase() {
        if (window.ESPORTEFY_WS_BASE) {
            return String(window.ESPORTEFY_WS_BASE).replace(/\/+$/, '');
        }
        const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const chatHost = window.location.hostname;
        const isLocalDev = (
            chatHost === 'localhost' ||
            chatHost === '127.0.0.1' ||
            window.location.port === '8000' ||
            window.location.port === '8080'
        );
        const portSegment = isLocalDev
            ? ':8080'
            : (window.location.port ? `:${window.location.port}` : '');
        return `${wsProtocol}//${chatHost}${portSegment}`;
    }

    function resolveChatWsUrl() {
        const wsPath = '/ws/chat/' + encodeURIComponent(otherUsername) + '/';
        const query = new URLSearchParams({
            me: String(meuUsuarioUsername || ''),
            user: String(wsUserId || ''),
            token: String(wsAuthToken || ''),
        });

        if (window.buildEsportefyWsUrl) {
            return window.buildEsportefyWsUrl(wsPath, query);
        }

        return `${buildFallbackWsBase()}${wsPath}?${query.toString()}`;
    }

    let chatSocket = null;
    let reconnectAttempts = 0;
    let reconnectTimer = null;
    let reconnectPendingOnVisible = false;
    const BASE_RECONNECT_MS = 1000;
    const MAX_RECONNECT_MS = 30000;

    function scheduleReconnect() {
        if (reconnectTimer) {
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
        }

        if (document.hidden) {
            reconnectPendingOnVisible = true;
            return;
        }

        const delay = Math.min(MAX_RECONNECT_MS, BASE_RECONNECT_MS * Math.pow(2, reconnectAttempts));
        reconnectAttempts += 1;
        reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            if (document.hidden) {
                reconnectPendingOnVisible = true;
                return;
            }
            connectWebSocket();
        }, delay);
    }

    function connectWebSocket() {
        if (chatSocket && (chatSocket.readyState === WebSocket.OPEN || chatSocket.readyState === WebSocket.CONNECTING)) {
            return;
        }

        const wsUrl = resolveChatWsUrl();
        try {
            chatSocket = new WebSocket(wsUrl);
        } catch (err) {
            console.error('Erro ao iniciar WebSocket:', err);
            scheduleReconnect();
            return;
        }

        chatSocket.onopen = () => {
            reconnectAttempts = 0;
            reconnectPendingOnVisible = false;
        };

        chatSocket.onmessage = (e) => {
            try {
                const data = JSON.parse(e.data);
                appendMessageToDOM(data);
            } catch (err) {
                console.error('Erro ao processar mensagem WS:', err);
            }
        };

        chatSocket.onclose = () => {
            scheduleReconnect();
        };

        chatSocket.onerror = (err) => {
            console.error('Erro no WebSocket:', err);
        };
    }

    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && (reconnectPendingOnVisible || !chatSocket || chatSocket.readyState === WebSocket.CLOSED)) {
            reconnectPendingOnVisible = false;
            if (reconnectTimer) {
                clearTimeout(reconnectTimer);
                reconnectTimer = null;
            }
            connectWebSocket();
        }
    });

    connectWebSocket();

    function scrollToBottom() {
        chatLog.scrollTop = chatLog.scrollHeight;
    }

    function sanitizeChatImageUrl(rawValue) {
        const raw = String(rawValue == null ? '' : rawValue).trim();
        if (!raw) return '';

        if (raw.startsWith('/media/') && !raw.startsWith('//') && !raw.includes('..')) {
            return window.location.origin + raw;
        }

        try {
            const parsed = new URL(raw);
            if (parsed.protocol === 'https:') {
                return parsed.href;
            }
            if (
                parsed.origin === window.location.origin &&
                parsed.pathname.startsWith('/media/') &&
                !parsed.pathname.includes('..')
            ) {
                return parsed.href;
            }
        } catch (_) {
            return '';
        }

        return '';
    }

    function abrirImagemModal(safeUrl) {
        const validUrl = sanitizeChatImageUrl(safeUrl);
        if (!validUrl) return;

        const modal = document.createElement('div');
        modal.className = 'image-modal show';
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
        modal.setAttribute('aria-label', 'Visualização da imagem');

        const content = document.createElement('div');
        content.className = 'image-modal-content';

        const closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.className = 'image-modal-close';
        closeBtn.setAttribute('aria-label', 'Fechar imagem');
        closeBtn.textContent = '\u00D7';

        const modalImg = document.createElement('img');
        modalImg.className = 'image-modal-img';
        modalImg.src = validUrl;
        modalImg.alt = 'Imagem ampliada';

        content.appendChild(closeBtn);
        content.appendChild(modalImg);
        modal.appendChild(content);
        document.body.appendChild(modal);

        const handleKeydown = (e) => {
            if (e.key === 'Escape') {
                close();
            }
        };

        const close = () => {
            document.removeEventListener('keydown', handleKeydown);
            modal.remove();
        };

        closeBtn.addEventListener('click', close);
        modal.addEventListener('click', (e) => {
            if (e.target === modal) close();
        });
        document.addEventListener('keydown', handleKeydown);
        closeBtn.focus();
    }

    function appendMessageToDOM(data) {
        if (!data || typeof data !== 'object') return;

        const isMe = data.username === meuUsuarioUsername;
        const row = document.createElement('div');
        row.className = `message-row ${isMe ? 'me' : 'other'}`;

        const bubble = document.createElement('div');
        bubble.className = 'message-bubble';

        if (data.image_url) {
            const safeUrl = sanitizeChatImageUrl(data.image_url);
            if (safeUrl) {
                const img = document.createElement('img');
                img.src = safeUrl;
                img.className = 'chat-image';
                img.alt = 'Imagem enviada na conversa';
                img.dataset.zoomBound = 'true';
                img.addEventListener('click', () => abrirImagemModal(safeUrl));
                bubble.appendChild(img);
            }
        }

        if (data.message) {
            const p = document.createElement('p');
            p.className = 'chat-text m-0';
            p.textContent = String(data.message);
            bubble.appendChild(p);
        }

        const timeSpan = document.createElement('span');
        timeSpan.className = 'message-time';
        timeSpan.textContent = data.timestamp ? String(data.timestamp) : '';
        bubble.appendChild(timeSpan);

        row.appendChild(bubble);
        chatLog.appendChild(row);
        scrollToBottom();
    }

    chatForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const messageText = messageInput.value.trim();
        const file = imageInput && imageInput.files ? imageInput.files[0] : null;

        if (!messageText && !file) return;

        const formData = new FormData(chatForm);
        const url = `/social/chat/enviar/${encodeURIComponent(otherUsername)}/`;

        try {
            messageInput.value = '';
            limparPreview();

            const resp = await fetch(url, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': csrfToken,
                },
            });

            if (resp.ok) {
                messageInput.focus();
            } else {
                const errText = await resp.text();
                console.error('Erro no envio HTTP:', errText);
                if (window.showToast) {
                    window.showToast('error', 'Não foi possível enviar a mensagem.');
                }
            }
        } catch (err) {
            console.error('Erro de rede:', err);
            if (window.showToast) {
                window.showToast('error', 'Erro de conexão com o servidor.');
            }
        }
    });

    if (imageInput && previewImage && previewContainer) {
        imageInput.addEventListener('change', function () {
            const file = this.files[0];
            if (file) {
                const reader = new FileReader();
                reader.onload = function (ev) {
                    previewImage.src = ev.target.result;
                    previewContainer.style.display = 'flex';
                };
                reader.readAsDataURL(file);
            }
        });
    }

    function limparPreview() {
        if (imageInput) imageInput.value = '';
        if (previewContainer) previewContainer.style.display = 'none';
        if (previewImage) previewImage.src = '';
    }

    if (removeImageBtn) {
        removeImageBtn.addEventListener('click', limparPreview);
    }

    function bindImageClickEvents() {
        document.querySelectorAll('.chat-image').forEach((img) => {
            if (img.dataset.zoomBound) return;
            img.dataset.zoomBound = 'true';
            const safeUrl = sanitizeChatImageUrl(img.getAttribute('src') || img.src);
            if (!safeUrl) return;
            img.addEventListener('click', () => abrirImagemModal(safeUrl));
        });
    }

    messageInput.addEventListener('keydown', (e) => {
        if (e.isComposing) return;
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            if (typeof chatForm.requestSubmit === 'function') {
                chatForm.requestSubmit();
            } else {
                chatForm.dispatchEvent(new Event('submit', { cancelable: true }));
            }
        }
    });

    bindImageClickEvents();
    scrollToBottom();
});
