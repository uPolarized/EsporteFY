(() => {
    let map = null;
    let markersLayer = null;
    let userMarker = null;

    const sidebarEl = document.getElementById('lista-quadras');
    const bairroSelect = document.getElementById('bairroFilter');
    const locBtn = document.getElementById('btnMinhaLocalizacao');
    const modalEl = document.getElementById('selecionarQuadraModal');
    const toastEl = document.getElementById('toastLocalizacao');
    const toastBody = toastEl ? toastEl.querySelector('.toast-body') : null;

    const DEFAULT_QUADRA_SVG =
        "data:image/svg+xml;utf8," +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">' +
            '<rect width="400" height="200" fill="#18202b"/>' +
            '<rect x="24" y="20" width="352" height="160" rx="8" fill="#1f2b3a" stroke="#3b4d63" stroke-width="3"/>' +
            '<line x1="200" y1="20" x2="200" y2="180" stroke="#3b4d63" stroke-width="3"/>' +
            '<circle cx="200" cy="100" r="28" fill="none" stroke="#3b4d63" stroke-width="3"/>' +
            '<rect x="24" y="62" width="44" height="76" fill="none" stroke="#3b4d63" stroke-width="3"/>' +
            '<rect x="332" y="62" width="44" height="76" fill="none" stroke="#3b4d63" stroke-width="3"/>' +
            '</svg>'
        );

    const USER_PIN_SVG =
        "data:image/svg+xml;utf8," +
        encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">' +
            '<circle cx="16" cy="16" r="12" fill="#2d63ff" stroke="#ffffff" stroke-width="3"/>' +
            '<circle cx="16" cy="16" r="5" fill="#ffffff"/>' +
            '</svg>'
        );

    function escapeHtml(value) {
        const div = document.createElement('div');
        div.textContent = value == null ? '' : String(value);
        return div.innerHTML;
    }

    function resolveQuadraImageUrl(rawUrl) {
        const raw = String(rawUrl == null ? '' : rawUrl).trim();
        if (!raw) return DEFAULT_QUADRA_SVG;
        if (raw.startsWith('/') && !raw.startsWith('//')) return raw;
        try {
            const parsed = new URL(raw, window.location.origin);
            if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
                return parsed.href;
            }
        } catch (_) {
            return DEFAULT_QUADRA_SVG;
        }
        return DEFAULT_QUADRA_SVG;
    }

    function showLocationToast(mensagem, cor = 'linear-gradient(90deg, #ff4b4b, #ff6b6b)', iconClass = 'bi-info-circle-fill') {
        if (!toastEl || !toastBody || !window.bootstrap) return;

        toastEl.style.background = cor;
        toastBody.textContent = '';

        if (iconClass) {
            const icon = document.createElement('i');
            icon.className = `bi ${iconClass} me-2`;
            icon.setAttribute('aria-hidden', 'true');
            toastBody.appendChild(icon);
        }

        toastBody.appendChild(document.createTextNode(String(mensagem == null ? '' : mensagem)));
        const toast = bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 4000 });
        toast.show();
    }

    function initMap() {
        if (window.innerWidth < 768) return null;
        if (map) return map;
        const mapContainer = document.getElementById('mapa-modal');
        if (!mapContainer || typeof window.L === 'undefined') return null;

        map = L.map(mapContainer, {
            center: [-22.9189, -42.8239],
            zoom: 13,
        });

        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png').addTo(map);
        markersLayer = L.layerGroup().addTo(map);
        return map;
    }

    function selecionarQuadra(id, nome) {
        const displayEl = document.getElementById('id_quadra_display');
        const hiddenEl = document.getElementById('id_quadra');
        if (displayEl) displayEl.value = nome || '';
        if (hiddenEl) hiddenEl.value = id || '';
        if (modalEl && window.bootstrap) {
            const modalInstance = bootstrap.Modal.getInstance(modalEl);
            if (modalInstance) modalInstance.hide();
        }
    }

    if (sidebarEl) {
        sidebarEl.addEventListener('click', (event) => {
            const btn = event.target.closest('.js-select-quadra');
            if (!btn) return;
            const quadraId = btn.dataset.quadraId || '';
            const quadraNome = btn.dataset.quadraNome || '';
            selecionarQuadra(quadraId, quadraNome);
        });
    }

    async function fetchQuadras(bairro = '') {
        if (!sidebarEl) return [];

        if (sidebarEl.parentElement) {
            sidebarEl.parentElement.classList.remove('ready');
        }

        sidebarEl.innerHTML = `
            <div class="text-center text-secondary py-4" style="opacity: 0.8;">
                <div class="spinner-border text-danger mb-2" role="status" style="width: 2rem; height: 2rem;">
                    <span class="visually-hidden">Carregando...</span>
                </div>
                <p class="mt-2">Carregando quadras...</p>
            </div>
        `;

        if (markersLayer) markersLayer.clearLayers();

        let quadras = [];
        try {
            const endpoint = bairro
                ? `/api/quadras/?bairro=${encodeURIComponent(bairro)}`
                : '/api/quadras/';
            const res = await fetch(endpoint);
            if (!res.ok) throw new Error('Falha ao buscar quadras');
            const data = await res.json();
            quadras = data.results || data.quadras || [];
        } catch (err) {
            console.error('Erro ao carregar quadras:', err);
            sidebarEl.innerHTML = '<p class="text-secondary text-center py-4">Não foi possível carregar as quadras.</p>';
            if (sidebarEl.parentElement) {
                sidebarEl.parentElement.classList.add('ready');
            }
            return [];
        }

        sidebarEl.innerHTML = '';

        quadras.forEach((q) => {
            if (!q || !q.latitude || !q.longitude) return;

            const rawNome = q.nome || 'Quadra';
            const rawBairro = q.bairro_nome || q.bairro || 'Sem bairro';
            const safeNome = escapeHtml(rawNome);
            const safeBairro = escapeHtml(rawBairro);
            const safeImgUrl = resolveQuadraImageUrl(q.foto_principal_url || q.foto_url);

            if (map && markersLayer) {
                const marker = L.marker([q.latitude, q.longitude]).addTo(markersLayer);
                marker.bindPopup(`<strong>${safeNome}</strong><br><small>${safeBairro}</small>`);
            }

            const item = document.createElement('div');
            item.className = 'quadra-card mb-3 p-2 border rounded bg-secondary bg-opacity-25';

            const img = document.createElement('img');
            img.src = safeImgUrl;
            img.alt = rawNome;
            img.className = 'w-100 mb-2 rounded';
            img.style.height = '120px';
            img.style.objectFit = 'cover';
            img.addEventListener('error', () => {
                if (img.src !== DEFAULT_QUADRA_SVG) {
                    img.src = DEFAULT_QUADRA_SVG;
                }
            }, { once: true });

            const title = document.createElement('h6');
            title.className = 'fw-bold mb-1';
            title.textContent = rawNome;

            const subtitle = document.createElement('p');
            subtitle.className = 'text-muted small mb-2';
            subtitle.textContent = rawBairro;

            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'btn btn-sm btn-primary w-100 js-select-quadra';
            btn.dataset.quadraId = String(q.id || '');
            btn.dataset.quadraNome = String(rawNome);
            btn.textContent = 'Selecionar esta Quadra';

            item.appendChild(img);
            item.appendChild(title);
            item.appendChild(subtitle);
            item.appendChild(btn);
            sidebarEl.appendChild(item);
        });

        if (!sidebarEl.children.length) {
            sidebarEl.innerHTML = '<p class="text-secondary text-center py-4">Nenhuma quadra encontrada.</p>';
        }

        setTimeout(() => {
            if (sidebarEl.parentElement) {
                sidebarEl.parentElement.classList.add('ready');
            }
        }, 100);

        return quadras;
    }

    function calcularDistancia(lat1, lon1, lat2, lon2) {
        const R = 6371;
        const dLat = ((lat2 - lat1) * Math.PI) / 180;
        const dLon = ((lon2 - lon1) * Math.PI) / 180;
        const a =
            Math.sin(dLat / 2) ** 2 +
            Math.cos((lat1 * Math.PI) / 180) *
                Math.cos((lat2 * Math.PI) / 180) *
                Math.sin(dLon / 2) ** 2;
        const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
        return R * c;
    }

    if (locBtn) {
        locBtn.addEventListener('click', () => {
            if (!navigator.geolocation) {
                showLocationToast(
                    'Seu navegador não suporta geolocalização.',
                    'linear-gradient(90deg, #555, #333)',
                    'bi-exclamation-triangle-fill'
                );
                return;
            }

            showLocationToast(
                'Buscando sua localização...',
                'linear-gradient(90deg, #ff4b4b, #ff6b6b)',
                'bi-geo-alt-fill'
            );

            navigator.geolocation.getCurrentPosition(
                async (pos) => {
                    const { latitude, longitude } = pos.coords;
                    const bairroAtual = bairroSelect ? bairroSelect.value : '';
                    const quadras = await fetchQuadras(bairroAtual);
                    if (!quadras || !quadras.length) return;

                    let maisProxima = null;
                    let menorDistancia = Infinity;

                    quadras.forEach((q) => {
                        if (q.latitude && q.longitude) {
                            const dist = calcularDistancia(latitude, longitude, Number(q.latitude), Number(q.longitude));
                            if (dist < menorDistancia) {
                                menorDistancia = dist;
                                maisProxima = q;
                            }
                        }
                    });

                    if (maisProxima) {
                        selecionarQuadra(maisProxima.id, maisProxima.nome);
                        showLocationToast(
                            `Quadra mais próxima: ${maisProxima.nome} (${menorDistancia.toFixed(2)} km)`,
                            'linear-gradient(90deg, #28a745, #34d058)',
                            'bi-check-circle-fill'
                        );
                    } else {
                        showLocationToast(
                            'Nenhuma quadra próxima encontrada.',
                            'linear-gradient(90deg, #ff9800, #ffb74d)',
                            'bi-exclamation-triangle-fill'
                        );
                    }

                    if (map && typeof window.L !== 'undefined') {
                        if (userMarker) map.removeLayer(userMarker);
                        userMarker = L.marker([latitude, longitude], {
                            icon: L.icon({
                                iconUrl: USER_PIN_SVG,
                                iconSize: [28, 28],
                                iconAnchor: [14, 14],
                            }),
                        }).addTo(map);
                        map.setView([latitude, longitude], 14);
                    }
                },
                () => {
                    showLocationToast(
                        'Não foi possível obter sua localização. Selecione o bairro manualmente.',
                        'linear-gradient(90deg, #dc3545, #ff6b6b)',
                        'bi-x-circle-fill'
                    );
                },
                { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 }
            );
        });
    }

    if (modalEl) {
        modalEl.addEventListener('shown.bs.modal', () => {
            const bairroAtual = bairroSelect ? bairroSelect.value : '';
            if (window.innerWidth >= 768) {
                const m = initMap();
                setTimeout(() => {
                    if (m) m.invalidateSize();
                    fetchQuadras(bairroAtual);
                }, 300);
            } else {
                fetchQuadras(bairroAtual);
            }
        });
    }

    if (bairroSelect) {
        bairroSelect.addEventListener('change', () => {
            fetchQuadras(bairroSelect.value);
        });
    }
})();
