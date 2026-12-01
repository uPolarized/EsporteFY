document.addEventListener('DOMContentLoaded', function() {
    const modalEl = document.getElementById('modalCriarPartida');
    if (!modalEl) return;

    let currentStep = 1;
    const totalSteps = 3;

    // Elementos do DOM
    const stepContainer = document.getElementById('wizardStepContainer');
    const btnAvancar = document.getElementById('btnWizardAvancar');
    const btnVoltar = document.getElementById('btnWizardVoltar');
    const btnConfirmar = document.getElementById('btnWizardConfirmar');
    const progressBar = document.getElementById('wizardProgressBar');
    const alertError = document.getElementById('wizardAlertError');
    const errorText = document.getElementById('wizardFormErrorText');
    const step1Error = document.getElementById('step1Error');
    
    // Inputs Principais
    const inputQuadraId = document.getElementById('wizardQuadraId');
    const listaQuadras = document.getElementById('wizardListaQuadras');
    const btnQuadrasAnterior = document.getElementById('wizardQuadrasAnterior');
    const btnProximasQuadras = document.getElementById('wizardProximasQuadras');
    const statusQuadras = document.getElementById('wizardQuadrasStatus');
    const selectEsporte = document.getElementById('wizardEsporteSelect');
    const inputTitulo = document.querySelector('input[name="titulo"]');
    const inputDataHora = document.getElementById('wizardDataHora');
    const inputVagas = document.getElementById('wizardVagas');
    const selectNivel = document.getElementById('wizardNivelMinimo');

    // Resumo
    const ctxEsporte = document.getElementById('resumoEsporteText');
    const ctxVagas = document.getElementById('resumoVagasText');
    const ctxNivel = document.getElementById('resumoNivelText');
    const ctxData = document.getElementById('resumoDataText');

    let loadedData = false;

    const QUADRA_PLACEHOLDER_SVG = 'data:image/svg+xml;charset=UTF-8,' + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">' +
        '<defs>' +
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">' +
        '<stop offset="0%" stop-color="#141923"/>' +
        '<stop offset="55%" stop-color="#0f131b"/>' +
        '<stop offset="100%" stop-color="#1c1116"/>' +
        '</linearGradient>' +
        '</defs>' +
        '<rect width="800" height="600" fill="url(#bg)"/>' +
        '<rect x="90" y="90" width="620" height="420" rx="18" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="4"/>' +
        '<line x1="400" y1="90" x2="400" y2="510" stroke="rgba(255,255,255,0.12)" stroke-width="4"/>' +
        '<circle cx="400" cy="300" r="68" fill="none" stroke="rgba(220,53,69,0.35)" stroke-width="4"/>' +
        '<circle cx="400" cy="300" r="6" fill="rgba(220,53,69,0.55)"/>' +
        '<rect x="90" y="210" width="96" height="180" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="3"/>' +
        '<rect x="614" y="210" width="96" height="180" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="3"/>' +
        '</svg>'
    );

    function escapeWizardHtml(value) {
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

    function resolveQuadraImageUrl(rawUrl) {
        const val = String(rawUrl || '').trim();
        if (!val) return QUADRA_PLACEHOLDER_SVG;
        if (val.startsWith('/') && !val.startsWith('//')) return val;
        if (val.startsWith('http://') || val.startsWith('https://')) return val;
        return QUADRA_PLACEHOLDER_SVG;
    }

    function atualizarNavegacaoQuadras() {
        if (!listaQuadras) return;
        const maxScroll = listaQuadras.scrollWidth - listaQuadras.clientWidth;
        if (btnQuadrasAnterior) btnQuadrasAnterior.disabled = listaQuadras.scrollLeft <= 1;
        if (btnProximasQuadras) btnProximasQuadras.disabled = maxScroll <= 1 || listaQuadras.scrollLeft >= maxScroll - 1;
    }

    function moverQuadras(direcao) {
        if (!listaQuadras) return;
        const card = listaQuadras.querySelector('.quadra-card-wrapper');
        const gap = parseFloat(getComputedStyle(listaQuadras).columnGap) || 0;
        const passo = card ? card.getBoundingClientRect().width + gap : listaQuadras.clientWidth * 0.8;
        listaQuadras.scrollBy({ left: direcao * passo, behavior: 'smooth' });
    }

    if (btnQuadrasAnterior) btnQuadrasAnterior.addEventListener('click', () => moverQuadras(-1));
    if (btnProximasQuadras) btnProximasQuadras.addEventListener('click', () => moverQuadras(1));
    if (listaQuadras) {
        listaQuadras.addEventListener('scroll', atualizarNavegacaoQuadras, { passive: true });
        window.addEventListener('resize', atualizarNavegacaoQuadras);

        let ponteiroAtivo = null;
        let inicioX = 0;
        let inicioY = 0;
        let scrollInicial = 0;
        let arrasteIniciado = false;
        let ignorarProximoClique = false;
        let elementoCapturaPonteiro = null;

        listaQuadras.addEventListener('pointerdown', event => {
            if (event.pointerType === 'mouse' && event.button !== 0) return;
            if (ponteiroAtivo !== null) return;
            ponteiroAtivo = event.pointerId;
            inicioX = event.clientX;
            inicioY = event.clientY;
            scrollInicial = listaQuadras.scrollLeft;
            arrasteIniciado = false;
            elementoCapturaPonteiro = event.target.closest?.('.quadra-card') || listaQuadras;
            elementoCapturaPonteiro.setPointerCapture(event.pointerId);
        });

        listaQuadras.addEventListener('pointermove', event => {
            if (event.pointerId !== ponteiroAtivo) return;
            const deslocamentoX = event.clientX - inicioX;
            const deslocamentoY = event.clientY - inicioY;

            if (!arrasteIniciado) {
                if (Math.max(Math.abs(deslocamentoX), Math.abs(deslocamentoY)) < 6) return;
                if (Math.abs(deslocamentoY) >= Math.abs(deslocamentoX)) {
                    if (elementoCapturaPonteiro?.hasPointerCapture(event.pointerId)) {
                        elementoCapturaPonteiro.releasePointerCapture(event.pointerId);
                    }
                    ponteiroAtivo = null;
                    elementoCapturaPonteiro = null;
                    return;
                }
                arrasteIniciado = true;
                listaQuadras.classList.add('is-dragging');
            }

            event.preventDefault();
            listaQuadras.scrollLeft = scrollInicial - deslocamentoX;
        });

        const finalizarArraste = event => {
            if (event.pointerId !== ponteiroAtivo) return;
            if (arrasteIniciado) {
                ignorarProximoClique = true;
                listaQuadras.classList.remove('is-dragging');
                requestAnimationFrame(atualizarNavegacaoQuadras);
                setTimeout(() => { ignorarProximoClique = false; }, 0);
            }
            if (elementoCapturaPonteiro?.hasPointerCapture(event.pointerId)) {
                elementoCapturaPonteiro.releasePointerCapture(event.pointerId);
            }
            ponteiroAtivo = null;
            arrasteIniciado = false;
            elementoCapturaPonteiro = null;
        };

        listaQuadras.addEventListener('pointerup', finalizarArraste);
        listaQuadras.addEventListener('pointercancel', finalizarArraste);
        listaQuadras.addEventListener('click', event => {
            if (!ignorarProximoClique) return;
            event.preventDefault();
            event.stopPropagation();
        }, true);
    }

    // MAPA REAL DE VAGAS POR ESPORTE (Pesquisado)
    // Valores totais padrão considerando os 2 times em jogo.
    const ESPORTE_VAGAS_MAP = {
        'futebol': 22,       // Campo: 11 x 11
        'futsal': 10,        // Quadra: 5 x 5
        'society': 14,       // Sintético: 7 x 7
        'basquete': 10,      // 5 x 5
        'vôlei': 12,         // Quadra: 6 x 6
        'volei': 12,
        'vôlei de areia': 4, // 2 x 2
        'volei de areia': 4,
        'futevôlei': 4,      // 2 x 2
        'futevolei': 4,
        'tênis': 2,          // Simples padrão (mas pode ser 4 pra duplas, 2 é o principal default)
        'tennis': 2,
        'beach tennis': 4,   // Jogado majoritariamente em duplas 2 x 2
        'padel': 4,          // Sempre em duplas 2 x 2
        'handebol': 14       // 7 x 7
    };

    // Ao abrir o modal
    modalEl.addEventListener('show.bs.modal', function() {
        if (currentStep !== 1) resetWizard();
        if (!loadedData) {
            carregarEsportes();
            carregarQuadras();
            loadedData = true;
        }
    });

    // Auto-preencher Vagas baseado no Esporte
    selectEsporte.addEventListener('change', function() {
        if(this.value && this.options[this.selectedIndex]) {
            const esporteNome = this.options[this.selectedIndex].text.toLowerCase().trim();
            
            let foundMatch = false;
            for(const chave in ESPORTE_VAGAS_MAP) {
                if(esporteNome.includes(chave)) {
                    inputVagas.value = ESPORTE_VAGAS_MAP[chave];
                    // Efeito visual de destaque (pisca uma cor)
                    inputVagas.style.backgroundColor = 'rgba(220, 53, 69, 0.2)';
                    setTimeout(() => inputVagas.style.backgroundColor = '', 500);
                    foundMatch = true;
                    break;
                }
            }
            if (!foundMatch && !inputVagas.value) {
                // Se não achar, não faz nada, deixa o usuário digitar.
                inputVagas.value = ''; 
            }
        }
    });

    // Navegação (Avançar/Voltar com Animação)
    btnAvancar.addEventListener('click', function() {
        if (!validarPasso(currentStep)) return;
        
        // Se estiver indo para a etapa 2, carregar o banner correspondente
        if (currentStep === 1) {
            const selectedCard = document.querySelector('.quadra-card.selected');
            if (selectedCard) {
                const titleObj = selectedCard.querySelector('.card-title') ? selectedCard.querySelector('.card-title').textContent.trim() : 'Quadra Selecionada';
                const imgEl = selectedCard.querySelector('img');
                const imgSrc = imgEl ? imgEl.src : '';
                const bairroEl = selectedCard.querySelector('.card-text');
                const bairroTxt = bairroEl ? bairroEl.textContent.replace('Localização não informada', '').trim() : '';

                // Insere os dados nos banners (pode atualizar o passo 3 tbm)
                document.querySelectorAll('.wizard-quadra-banner').forEach(banner => {
                    const img = banner.querySelector('.wizard-quadra-banner-img');
                    const title = banner.querySelector('.wizard-quadra-banner-title');
                    const bairro = banner.querySelector('.wizard-quadra-banner-bairro');
                    
                    if (img && imgSrc) img.src = imgSrc;
                    if (title) title.textContent = titleObj;
                    if (bairro) bairro.textContent = bairroTxt;
                    
                    banner.style.display = 'block';
                });
            }
        }
        
        currentStep++;
        atualizarUI();
    });

    btnVoltar.addEventListener('click', function() {
        currentStep--;
        atualizarUI();
    });

    // Atualiza a vista fazendo translado horizontal do container
    function atualizarUI() {
        // Zera eventuais vazamentos de scroll interno do HTML/Navegador p/ não bugar a transição
        const mBody = modalEl.querySelector('.modal-body');
        if(mBody) mBody.scrollLeft = mBody.scrollTop = 0;
        stepContainer.scrollLeft = 0;

        // Mover o contêiner no Eixo X
        // Passo 1 = 0%, Passo 2 = -100%, Passo 3 = -200%
        const translateValue = -(currentStep - 1) * 100;
        stepContainer.style.transform = `translateX(${translateValue}%)`;

        // Atualizar barra de progresso (3 steps = (1=33%, 2=66%, 3=100%))
        progressBar.style.width = ((currentStep) / (totalSteps)) * 100 + '%';

        // Botões de fluxo
        if (currentStep === 1) {
            btnVoltar.style.visibility = 'hidden';
            btnAvancar.classList.remove('d-none');
            btnConfirmar.classList.add('d-none');
        } else if (currentStep === totalSteps) {
            btnVoltar.style.visibility = 'visible';
            btnAvancar.classList.add('d-none');
            btnConfirmar.classList.remove('d-none');
            preencherResumo();
        } else {
            btnVoltar.style.visibility = 'visible';
            btnAvancar.classList.remove('d-none');
            btnConfirmar.classList.add('d-none');
        }
        
        alertError.classList.add('d-none');
    }

    function validarPasso(step) {
        if (step === 1) {
            let isValid = true;
            if (!inputQuadraId.value) {
                step1Error.classList.remove('d-none');
                
                // Animação de tremor horizontal na lista de quadras para chamar atenção
                const quadraList = document.getElementById('wizardListaQuadras');
                quadraList.style.transform = 'translateX(10px)';
                setTimeout(() => quadraList.style.transform = 'translateX(-10px)', 100);
                setTimeout(() => quadraList.style.transform = 'translateX(0)', 200);
                
                isValid = false;
            } else {
                step1Error.classList.add('d-none');
            }
            return isValid;
        }

        if (step === 2) {
            let isValid = true;
            
            if (!inputTitulo.value.trim()) {
                inputTitulo.classList.add('is-invalid');
                isValid = false;
            }

            if (!selectEsporte.value) {
                selectEsporte.classList.add('is-invalid');
                isValid = false;
            }

            if (!inputDataHora.value) {
                inputDataHora.classList.add('is-invalid');
                isValid = false;
            } else {
                const selectedDate = new Date(inputDataHora.value);
                if (selectedDate < new Date()) {
                    inputDataHora.classList.add('is-invalid');
                    isValid = false;
                }
            }

            if (!inputVagas.value || inputVagas.value < 2) {
                inputVagas.classList.add('is-invalid');
                isValid = false;
            }
            return isValid;
        }

        return true;
    }

    function preencherResumo() {
        ctxEsporte.textContent = selectEsporte.options[selectEsporte.selectedIndex]?.text || '-';
        
        ctxVagas.textContent = inputVagas.value + ' vagas totais';
        
        ctxNivel.textContent = selectNivel.options[selectNivel.selectedIndex]?.text || 'Qualquer Nível';
        
        if (inputDataHora.value) {
            const dateObj = new Date(inputDataHora.value);
            ctxData.textContent = dateObj.toLocaleDateString('pt-BR', {day: '2-digit', month: '2-digit'}) + ' às ' + dateObj.toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'});
        }
    }

    function resetWizard() {
        currentStep = 1;
        document.getElementById('formCriarPartida').reset();
        document.querySelectorAll('.is-invalid').forEach(el => el.classList.remove('is-invalid'));
        document.querySelectorAll('.quadra-card').forEach(c => c.classList.remove('selected'));
        inputQuadraId.value = '';
        step1Error.classList.add('d-none');
        alertError.classList.add('d-none');
        atualizarUI();
    }

    // Carregar Esportes API
    async function carregarEsportes() {
        try {
            const res = await fetch('/partidas/api/esportes/');
            if(!res.ok) throw new Error('Falha esportes');
            const data = await res.json();
            
            const optionsHtml = (data.esportes || []).map(e => (
                `<option value="${escapeWizardHtml(e.id)}">${escapeWizardHtml(e.nome)}</option>`
            )).join('');
            selectEsporte.innerHTML = '<option value="">Selecione um esporte...</option>' + optionsHtml;
        } catch(e) {
            console.error(e);
            selectEsporte.innerHTML = '<option value="">Erro ao carregar esportes.</option>';
        }
    }

    // Carregar Quadras API na ROLAGEM HORIZONTAL
    async function carregarQuadras() {
        const container = listaQuadras;
        try {
            const res = await fetch('/api/quadras/');
            if(!res.ok) throw new Error('Falha quadras');
            const data = await res.json();
            
            const quadras = Array.isArray(data) ? data : (data.results || []);
            
            container.innerHTML = '';
            
            if(quadras.length === 0) {
                container.innerHTML = '<div class="text-muted w-100 text-center py-5">Nenhuma quadra disponível para seleção.</div>';
                if (statusQuadras) statusQuadras.textContent = 'Nenhuma quadra disponível.';
                atualizarNavegacaoQuadras();
                return;
            }

            if (statusQuadras) statusQuadras.textContent = `${quadras.length} quadras disponíveis · use as setas ou deslize`;

            quadras.forEach(q => {
                const rawImg = (q.fotos && q.fotos.length > 0) ? q.fotos[0].imagem : '';
                const imgUrl = escapeWizardHtml(resolveQuadraImageUrl(rawImg));
                const safeId = escapeWizardHtml(q.id);
                const safeNome = escapeWizardHtml(q.nome || 'Quadra');
                const safeBairro = escapeWizardHtml(q.bairro || 'Localização não informada');
                
                const html = `
                <div class="quadra-card-wrapper">
                    <div class="card h-100 quadra-card bg-dark border-0 position-relative shadow-lg" data-id="${safeId}" style="border-radius: 1.5rem;">
                        <div class="position-relative w-100" style="height: 55vh; min-height: 360px; max-height: 480px; border-radius: 1.5rem; overflow: hidden;">
                            <img src="${imgUrl}" class="w-100 h-100 object-fit-cover" alt="${safeNome}">
                            
                            <div class="position-absolute bottom-0 start-0 w-100 p-4 pt-5 d-flex flex-column justify-content-end" 
                                 style="background: linear-gradient(to top, rgba(15,15,15,0.95) 0%, rgba(15,15,15,0.7) 40%, transparent 100%); min-height: 60%;">
                                <h3 class="card-title fw-bolder text-white mb-2" style="text-shadow: 2px 2px 8px rgba(0,0,0,1);">${safeNome}</h3>
                                <p class="card-text text-light mb-0 fs-6 fw-medium d-flex align-items-center">
                                    <i class="bi bi-geo-alt-fill me-2 text-danger" aria-hidden="true"></i>
                                    ${safeBairro}
                                </p>
                            </div>
                            
                            <div class="select-indicator position-absolute top-0 end-0 m-3 bg-danger rounded-circle align-items-center justify-content-center shadow-lg" 
                                 style="width: 44px; height: 44px; border: 3px solid white; z-index: 10;">
                                <i class="bi bi-check-lg text-white fs-4" aria-hidden="true"></i>
                            </div>
                        </div>
                    </div>
                </div>`;
                
                container.insertAdjacentHTML('beforeend', html);
            });

            // Adiciona interação nos cards
            document.querySelectorAll('.quadra-card').forEach(card => {
                card.addEventListener('click', function() {
                    document.querySelectorAll('.quadra-card').forEach(c => c.classList.remove('selected'));
                    this.classList.add('selected');
                    inputQuadraId.value = this.dataset.id;
                    step1Error.classList.add('d-none');
                    
                    // Centraliza o card clicado suavemente calculando o scroll e impedindo que o container vaze
                    const container = document.getElementById('wizardListaQuadras');
                    const wrapper = this.parentElement; // a <div class="quadra-card-wrapper">
                    const targetLeft = wrapper.offsetLeft - (container.offsetWidth / 2) + (wrapper.offsetWidth / 2);
                    container.scrollTo({ left: targetLeft, behavior: 'smooth' });
                });
            });

            requestAnimationFrame(atualizarNavegacaoQuadras);
            
        } catch(e) {
            console.error(e);
            container.innerHTML = '<div class="text-danger w-100 text-center py-5">Não foi possível carregar as quadras disponíveis.</div>';
            if (statusQuadras) statusQuadras.textContent = 'Falha ao carregar quadras.';
            atualizarNavegacaoQuadras();
        }
    }

    // Submit do Form
    btnConfirmar.addEventListener('click', async function() {
        const form = document.getElementById('formCriarPartida');
        const formData = new FormData(form);
        
        btnConfirmar.disabled = true;
        btnConfirmar.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> Criando...';
        alertError.classList.add('d-none');

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                body: formData,
                headers: {
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });

            const contentType = response.headers.get('content-type') || '';
            const result = contentType.includes('application/json')
                ? await response.json()
                : { status: 'error', message: await response.text() };
            
            if((response.ok && result.status === 'success') || result.status === 'success') {
                window.location.href = result.redirect_url || '/';
            } else {
                let errorMsg = result.message || 'Verifique os dados informados.';
                if(result.errors) {
                    errorMsg = typeof result.errors === 'string' ? result.errors : Object.values(result.errors).map(e => e.join(' ')).join(' | ');
                }
                throw new Error(errorMsg);
            }
        } catch(err) {
            console.error(err);
            errorText.textContent = err.message;
            alertError.classList.remove('d-none');
            btnConfirmar.disabled = false;
            btnConfirmar.innerHTML = 'Criar <i class="bi bi-check-lg ms-1" aria-hidden="true"></i>';
        }
    });

    
    // Navegação Fluida pelo TECLADO (Setinhas Left/Right)
    document.addEventListener('keydown', function(e) {
        // Assegura que atua apenas no modal aberto e no Passo 1
        if (!modalEl.classList.contains('show') || currentStep !== 1) return;

        if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            e.preventDefault(); // Impede do ecrã principal rolar
            
            const cards = Array.from(document.querySelectorAll('.quadra-card'));
            if (cards.length === 0) return;

            let currentIndex = cards.findIndex(c => c.classList.contains('selected'));
            
            if (e.key === 'ArrowRight') {
                if (currentIndex === -1) currentIndex = 0;
                else if (currentIndex < cards.length - 1) currentIndex++;
            } else if (e.key === 'ArrowLeft') {
                if (currentIndex === -1) currentIndex = 0;
                else if (currentIndex > 0) currentIndex--;
            }

            // Realiza o foco de forma viva acionando click() que joga pro centro e marca
            cards[currentIndex].click();
        }
    });

// Limpa erros ao digitar
    [inputTitulo, selectEsporte, inputDataHora, inputVagas].forEach(inp => {
        if(inp) {
            inp.addEventListener('input', () => {
                inp.classList.remove('is-invalid');
            });
        }
    });
});
