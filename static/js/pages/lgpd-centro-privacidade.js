document.addEventListener('DOMContentLoaded', function () {
    function escapeHtml(value) {
        if (typeof window.escapeHtml === 'function') {
            return window.escapeHtml(value);
        }
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function sanitizeStatusSlug(status) {
        const clean = String(status == null ? '' : status).toLowerCase().replace(/[^a-z0-9_-]/g, '');
        return clean || 'pending';
    }

    function sanitizeDownloadUrl(rawUrl) {
        const raw = String(rawUrl == null ? '' : rawUrl).trim();
        if (!raw) return '';
        if (raw.startsWith('/') && !raw.startsWith('//')) return raw;
        try {
            const parsed = new URL(raw, window.location.origin);
            if ((parsed.protocol === 'http:' || parsed.protocol === 'https:') && parsed.origin === window.location.origin) {
                return `${parsed.pathname}${parsed.search}${parsed.hash}`;
            }
        } catch (_) {
            return '';
        }
        return '';
    }

    function createRow({ id = '', typeLabel, createdAt, status, statusLabel, thirdValue, downloadUrl = '' }) {
        const row = document.createElement('tr');
        if (id) {
            row.id = id;
        }

        const safeTypeLabel = escapeHtml(typeLabel || '');
        const safeCreatedAt = escapeHtml(createdAt || '-');
        const safeStatusSlug = sanitizeStatusSlug(status);
        const safeStatusLabel = escapeHtml(statusLabel || '-');
        const safeThirdValue = escapeHtml(thirdValue || '-');
        const safeDownloadUrl = sanitizeDownloadUrl(downloadUrl);

        const fourthCellHtml = safeDownloadUrl
            ? `<a href="${escapeHtml(safeDownloadUrl)}" class="btn btn-sm btn-outline-light" target="_blank" rel="noopener noreferrer">Baixar</a>`
            : '-';

        row.innerHTML = `
            <td>
                <div class="request-table-type">${safeTypeLabel}</div>
                ${safeCreatedAt}
            </td>
            <td><span class="status-pill status-pill--${safeStatusSlug}">${safeStatusLabel}</span></td>
            <td>${safeThirdValue}</td>
            <td>${fourthCellHtml}</td>
        `;

        return row;
    }

    const notify = (kind, message) => {
        if (window.showToast) {
            window.showToast(kind, message, kind === 'error' ? 4600 : 3200);
            return;
        }
        const logger = kind === 'error' ? console.error : console.info;
        logger(message);
    };

    const tabButtons = document.querySelectorAll('[data-lgpd-tab]');
    tabButtons.forEach((btn) => {
        btn.addEventListener('shown.bs.tab', function () {
            const tab = btn.getAttribute('data-lgpd-tab');
            const url = new URL(window.location.href);
            url.searchParams.set('tab', tab);
            window.history.replaceState({}, '', url.toString());
        });
    });

    const dataRequestForm = document.querySelector('.js-data-access-form');
    if (dataRequestForm) {
        dataRequestForm.addEventListener('submit', async function (event) {
            event.preventDefault();
            const submitBtn = dataRequestForm.querySelector('button[type="submit"]');
            const requestOpenNote = document.getElementById('request-open-note');
            const requestHistoryWrap = document.getElementById('request-history-table-wrap');
            const requestHistoryBody = document.getElementById('request-history-body');
            const requestEmptyState = document.getElementById('request-empty-state');
            const feedbackNode = document.getElementById('request-live-feedback');
            const originalLabel = submitBtn ? submitBtn.textContent.trim() : '';

            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.textContent = 'Enviando...';
            }

            try {
                const response = await fetch(dataRequestForm.action, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: new FormData(dataRequestForm),
                });

                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || 'Não foi possível registrar a solicitação.');
                }

                if (payload.request && requestHistoryBody) {
                    const row = createRow({
                        typeLabel: 'Acesso aos dados',
                        createdAt: payload.request.created_at,
                        status: payload.request.status,
                        statusLabel: payload.request.status_label,
                        thirdValue: payload.request.processed_at || '-',
                        downloadUrl: payload.request.file_url || '',
                    });
                    requestHistoryBody.prepend(row);

                    if (requestHistoryWrap) {
                        requestHistoryWrap.classList.remove('d-none');
                    }
                    if (requestEmptyState) {
                        requestEmptyState.classList.add('d-none');
                    }
                }

                if (feedbackNode) {
                    feedbackNode.textContent = payload.message;
                    feedbackNode.classList.remove('d-none', 'request-live-feedback--error');
                    feedbackNode.classList.add('request-live-feedback--ok');
                }
                notify('success', payload.message || 'Solicitação enviada com sucesso.');
                dataRequestForm.reset();
                if (submitBtn) {
                    submitBtn.disabled = true;
                }
                if (requestOpenNote) {
                    requestOpenNote.classList.remove('d-none');
                }
            } catch (error) {
                if (feedbackNode) {
                    feedbackNode.textContent = error.message;
                    feedbackNode.classList.remove('d-none', 'request-live-feedback--ok');
                    feedbackNode.classList.add('request-live-feedback--error');
                }
                notify('error', error.message);
                if (submitBtn && originalLabel) {
                    submitBtn.disabled = false;
                }
            } finally {
                if (submitBtn && originalLabel) {
                    submitBtn.textContent = originalLabel;
                }
            }
        });
    }

    const deletionForm = document.querySelector('.js-account-deletion-form');
    if (deletionForm) {
        deletionForm.addEventListener('submit', async function (event) {
            event.preventDefault();
            const submitBtn = deletionForm.querySelector('button[type="submit"]');
            const openNote = document.getElementById('deletion-open-note');
            const historyWrap = document.getElementById('deletion-history-table-wrap');
            const historyBody = document.getElementById('deletion-history-body');
            const emptyState = document.getElementById('deletion-empty-state');
            const feedbackNode = document.getElementById('deletion-live-feedback');
            const originalLabel = submitBtn ? submitBtn.textContent.trim() : '';

            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.textContent = 'Enviando...';
            }

            try {
                const response = await fetch(deletionForm.action, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: new FormData(deletionForm),
                });

                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || 'Não foi possível registrar a solicitação de exclusão.');
                }

                if (payload.request && historyBody) {
                    const safeId = Number.parseInt(payload.request.id, 10);
                    const row = createRow({
                        id: Number.isFinite(safeId) ? `deletion-row-${safeId}` : '',
                        typeLabel: 'Exclusão da conta',
                        createdAt: payload.request.created_at,
                        status: payload.request.status,
                        statusLabel: payload.request.status_label,
                        thirdValue: payload.request.expires_at || '-',
                    });
                    historyBody.prepend(row);

                    if (historyWrap) {
                        historyWrap.classList.remove('d-none');
                    }
                    if (emptyState) {
                        emptyState.classList.add('d-none');
                    }
                }

                if (feedbackNode) {
                    feedbackNode.textContent = payload.message;
                    feedbackNode.classList.remove('d-none', 'request-live-feedback--error');
                    feedbackNode.classList.add('request-live-feedback--ok');
                }
                if (openNote) {
                    openNote.classList.remove('d-none');
                }
                if (submitBtn) {
                    submitBtn.disabled = true;
                }
                deletionForm.reset();
                notify('success', payload.message || 'Solicitação de exclusão registrada.');
            } catch (error) {
                if (feedbackNode) {
                    feedbackNode.textContent = error.message;
                    feedbackNode.classList.remove('d-none', 'request-live-feedback--ok');
                    feedbackNode.classList.add('request-live-feedback--error');
                }
                notify('error', error.message || 'Falha ao solicitar exclusão.');
                if (submitBtn) {
                    submitBtn.disabled = false;
                }
            } finally {
                if (submitBtn) {
                    submitBtn.textContent = originalLabel || 'Solicitar Exclusão';
                }
            }
        });
    }

    const cancelForms = document.querySelectorAll('.js-deletion-cancel-form');
    cancelForms.forEach((form) => {
        form.addEventListener('submit', async function (event) {
            event.preventDefault();
            const submitBtn = form.querySelector('button[type="submit"]');
            const requestId = form.dataset.requestId;
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.textContent = 'Cancelando...';
            }

            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: new FormData(form),
                });
                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || 'Falha ao cancelar solicitação.');
                }

                const row = document.getElementById(`deletion-row-${requestId}`);
                if (row) {
                    const statusCell = row.children[1];
                    const actionCell = row.children[3];
                    if (statusCell) {
                        statusCell.innerHTML = '<span class="status-pill status-pill--canceled">Cancelada</span>';
                    }
                    if (actionCell) {
                        actionCell.textContent = '-';
                    }
                }

                const deletionSubmitBtn = deletionForm ? deletionForm.querySelector('button[type="submit"]') : null;
                const openNote = document.getElementById('deletion-open-note');
                const remainingPending = document.querySelectorAll('#deletion-history-body .status-pill--pending').length;
                if (remainingPending === 0) {
                    if (deletionSubmitBtn) deletionSubmitBtn.disabled = false;
                    if (openNote) openNote.classList.add('d-none');
                }

                notify('success', payload.message || 'Solicitação cancelada.');
            } catch (error) {
                notify('error', error.message || 'Não foi possível cancelar a solicitação.');
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.textContent = 'Cancelar';
                }
            }
        });
    });

    const statusClassMap = {
        accepted: {
            mandatory: 'status-pill status-pill--completed',
            cookies: 'status-pill status-pill--processing',
            label: 'Aceito',
        },
        rejected: {
            mandatory: 'status-pill status-pill--denied',
            cookies: 'status-pill status-pill--pending',
            label: 'Não aceito',
        },
    };

    const consentForms = document.querySelectorAll('.js-consent-form');
    consentForms.forEach((form) => {
        form.addEventListener('submit', async function (event) {
            event.preventDefault();

            const submitBtn = form.querySelector('button[type="submit"]');
            const originalLabel = submitBtn ? submitBtn.textContent.trim() : '';
            const formData = new FormData(form);
            const consentType = formData.get('consent_type');
            const accepted = ['1', 'true', 'True', 'on'].includes(String(formData.get('accepted')));
            const itemNode = form.closest('[data-consent-item]');
            const statusNode = itemNode ? itemNode.querySelector('[data-consent-status]') : null;
            const metaNode = itemNode ? itemNode.querySelector('[data-consent-meta]') : null;
            const isCookies = consentType === 'cookies';

            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.textContent = 'Salvando...';
            }

            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: formData,
                });

                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || 'Falha ao atualizar consentimento.');
                }

                if (statusNode) {
                    const targetMap = accepted ? statusClassMap.accepted : statusClassMap.rejected;
                    statusNode.className = isCookies ? targetMap.cookies : targetMap.mandatory;
                    statusNode.textContent = targetMap.label;
                }

                if (metaNode) {
                    if (consentType === 'cookies') {
                        metaNode.textContent = `Última escolha em ${payload.timestamp_label}`;
                    } else {
                        metaNode.textContent = `Versão ${payload.document_version || '1.0'} · ${payload.timestamp_label}`;
                    }
                }

                if (!isCookies && accepted && itemNode) {
                    const actionsNode = itemNode.querySelector('.consent-buttons--single');
                    if (actionsNode) {
                        actionsNode.innerHTML = '<span class="lgpd-btn lgpd-btn--sm lgpd-btn--done" data-consent-accepted-badge>Aceito</span>';
                    }
                }

                if (isCookies && itemNode) {
                    const acceptBtn = itemNode.querySelector('[data-consent-accept-btn]');
                    if (acceptBtn) {
                        acceptBtn.disabled = accepted;
                        acceptBtn.textContent = accepted ? 'Aceito' : 'Aceitar';
                    }
                }

                notify('success', payload.message || 'Consentimento atualizado.');
            } catch (error) {
                notify('error', error.message || 'Falha ao atualizar consentimento.');
            } finally {
                if (submitBtn) {
                    const mustKeepDisabled = isCookies && accepted;
                    submitBtn.disabled = mustKeepDisabled;
                    submitBtn.textContent = mustKeepDisabled ? 'Aceito' : (originalLabel || 'Aceitar');
                }
            }
        });
    });
});
