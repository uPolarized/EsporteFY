(function () {
    'use strict';

    const prefersReducedMotion =
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (!prefersReducedMotion) {
        document.documentElement.classList.add('js-home-anim');
    }

    function parseQuadrasData() {
        const el = document.getElementById('home-quadras-data');
        if (!el) return [];
        try {
            const parsed = JSON.parse(el.textContent || '[]');
            return Array.isArray(parsed) ? parsed : [];
        } catch (_) {
            return [];
        }
    }

    function initReveal() {
        const revealEls = Array.from(document.querySelectorAll('.home-reveal'));
        if (!revealEls.length) return;

        if (prefersReducedMotion || typeof IntersectionObserver !== 'function') {
            revealEls.forEach(el => el.classList.add('is-visible'));
            return;
        }

        const observer = new IntersectionObserver(
            entries => {
                entries.forEach(entry => {
                    if (!entry.isIntersecting) return;
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                });
            },
            { threshold: 0.08, rootMargin: '0px 0px -16px 0px' }
        );

        revealEls.forEach(el => observer.observe(el));

        setTimeout(() => {
            revealEls.forEach(el => el.classList.add('is-visible'));
        }, 900);
    }

    function bindHorizontalSwipe(el, onPrev, onNext) {
        if (!el) return;
        let startX = 0;
        let startY = 0;

        el.addEventListener('touchstart', e => {
            if (!e.touches || e.touches.length !== 1) return;
            startX = e.touches[0].clientX;
            startY = e.touches[0].clientY;
        }, { passive: true });

        el.addEventListener('touchend', e => {
            if (!e.changedTouches || e.changedTouches.length !== 1) return;
            const dx = e.changedTouches[0].clientX - startX;
            const dy = e.changedTouches[0].clientY - startY;
            if (Math.abs(dx) < 38 || Math.abs(dx) <= Math.abs(dy)) return;
            if (dx < 0) onNext();
            else onPrev();
        }, { passive: true });
    }

    function initHomeExperience() {
        const quadras = parseQuadrasData();

        // ===== 1. Modal navegável =====
        const modalEl = document.getElementById('homeQuadraModal');
        const modalTitle = document.getElementById('homeQuadraModalTitle');
        const modalBairro = document.getElementById('homeQuadraModalBairro');
        const modalCounter = document.getElementById('homeQuadraModalCounter');
        const modalImg = document.getElementById('homeQuadraModalImg');
        const modalDesc = document.getElementById('homeQuadraModalDesc');
        const modalStage = document.getElementById('homeQuadraModalStage');
        const modalPrev = document.getElementById('homeModalPrev');
        const modalNext = document.getElementById('homeModalNext');
        const fallbackSrc = (modalImg && modalImg.dataset.fallbackSrc) || '';

        if (modalImg && fallbackSrc) {
            modalImg.addEventListener('error', () => {
                if (modalImg.src !== fallbackSrc) modalImg.src = fallbackSrc;
            });
        }

        let modalIndex = 0;
        let isModalOpen = false;

        function renderModalSlide(idx, animate) {
            if (!quadras.length) return;
            modalIndex = (idx + quadras.length) % quadras.length;
            const q = quadras[modalIndex];

            if (modalTitle) modalTitle.textContent = q.nome || 'Quadra EsporteFY';
            if (modalBairro) modalBairro.textContent = q.bairro || '';
            if (modalCounter) modalCounter.textContent = (modalIndex + 1) + ' / ' + quadras.length;
            if (modalDesc) {
                modalDesc.textContent =
                    (q.descricao || '').trim() ||
                    (q.bairro
                        ? 'Espaço esportivo em ' + q.bairro + '. Faça login para conferir partidas abertas ou criar a sua.'
                        : 'Faça login para conferir partidas abertas nesta quadra ou criar a sua.');
            }
            if (modalImg) {
                if (animate && !prefersReducedMotion) modalImg.classList.add('is-fading');
                modalImg.src = q.url || fallbackSrc;
                modalImg.alt = q.bairro ? q.nome + ' - ' + q.bairro : q.nome;
                if (animate && !prefersReducedMotion) {
                    requestAnimationFrame(() => modalImg.classList.remove('is-fading'));
                }
            }
        }

        function openModalAt(idx) {
            if (!modalEl || typeof bootstrap === 'undefined' || !quadras.length) return;
            renderModalSlide(idx, false);
            bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }

        if (modalPrev) modalPrev.addEventListener('click', () => renderModalSlide(modalIndex - 1, true));
        if (modalNext) modalNext.addEventListener('click', () => renderModalSlide(modalIndex + 1, true));
        bindHorizontalSwipe(modalStage, () => renderModalSlide(modalIndex - 1, true), () => renderModalSlide(modalIndex + 1, true));

        if (modalEl) {
            modalEl.addEventListener('shown.bs.modal', () => { isModalOpen = true; });
            modalEl.addEventListener('hidden.bs.modal', () => { isModalOpen = false; });
        }

        document.addEventListener('keydown', event => {
            if (!isModalOpen) return;
            if (event.key === 'ArrowLeft') renderModalSlide(modalIndex - 1, true);
            else if (event.key === 'ArrowRight') renderModalSlide(modalIndex + 1, true);
        });

        // ===== 2. Hero Slider (desktop + mobile) =====
        const heroSlider = document.getElementById('homeHeroSlider');
        const heroImg = document.getElementById('homeHeroSliderImg');
        const heroOpenBtn = document.getElementById('homeHeroSliderOpen');
        const heroBairro = document.getElementById('homeHeroSliderBairro');
        const heroName = document.getElementById('homeHeroSliderName');
        const heroCount = document.getElementById('homeHeroSliderCount');
        const heroPrev = document.getElementById('homeHeroPrev');
        const heroNext = document.getElementById('homeHeroNext');
        const heroProgress = document.getElementById('homeHeroProgressBar');
        let heroIndex = 0;
        let autoTimer = null;

        if (heroImg && heroImg.dataset.fallbackSrc) {
            heroImg.addEventListener('error', () => {
                if (heroImg.src !== heroImg.dataset.fallbackSrc) heroImg.src = heroImg.dataset.fallbackSrc;
            });
        }

        function renderHeroSlide(idx, animate) {
            if (!quadras.length) return;
            heroIndex = (idx + quadras.length) % quadras.length;
            const q = quadras[heroIndex];

            if (heroBairro) heroBairro.textContent = q.bairro || '';
            if (heroName) heroName.textContent = q.nome || '';
            if (heroCount) heroCount.textContent = (heroIndex + 1) + ' / ' + quadras.length;
            if (heroProgress) heroProgress.style.width = (((heroIndex + 1) / quadras.length) * 100).toFixed(2) + '%';
            if (heroImg) {
                if (animate && !prefersReducedMotion) heroImg.classList.add('is-fading');
                heroImg.src = q.url || heroImg.dataset.fallbackSrc || '';
                heroImg.alt = q.bairro ? q.nome + ' - ' + q.bairro : q.nome;
                if (animate && !prefersReducedMotion) {
                    setTimeout(() => heroImg.classList.remove('is-fading'), 140);
                }
            }
        }

        function stopAutoSlide() {
            if (autoTimer) {
                clearInterval(autoTimer);
                autoTimer = null;
            }
        }

        function startAutoSlide() {
            stopAutoSlide();
            if (prefersReducedMotion || quadras.length <= 1 || document.hidden || isModalOpen) return;
            autoTimer = setInterval(() => {
                if (!document.hidden && !isModalOpen) {
                    renderHeroSlide(heroIndex + 1, true);
                }
            }, 5500);
        }

        if (heroSlider && quadras.length) {
            renderHeroSlide(0, false);
            startAutoSlide();

            if (heroPrev) {
                heroPrev.addEventListener('click', () => {
                    renderHeroSlide(heroIndex - 1, true);
                    startAutoSlide();
                });
            }
            if (heroNext) {
                heroNext.addEventListener('click', () => {
                    renderHeroSlide(heroIndex + 1, true);
                    startAutoSlide();
                });
            }
            if (heroOpenBtn) {
                heroOpenBtn.addEventListener('click', () => openModalAt(heroIndex));
            }

            bindHorizontalSwipe(
                heroOpenBtn,
                () => { renderHeroSlide(heroIndex - 1, true); startAutoSlide(); },
                () => { renderHeroSlide(heroIndex + 1, true); startAutoSlide(); }
            );

            heroSlider.addEventListener('mouseenter', stopAutoSlide);
            heroSlider.addEventListener('mouseleave', startAutoSlide);
            document.addEventListener('visibilitychange', () => {
                if (document.hidden) stopAutoSlide();
                else startAutoSlide();
            });
        }

        // ===== 3. Galeria completa + filtro de bairros + controles mobile =====
        const venuesGrid = document.getElementById('homeVenuesGrid');
        const venueCards = Array.from(document.querySelectorAll('.home-venue[data-quadra-index]'));
        const filterBtns = Array.from(document.querySelectorAll('[data-bairro-filter]'));
        const mobileCounter = document.getElementById('homeVenuesCounter');
        const mobilePrev = document.getElementById('homeVenuesPrev');
        const mobileNext = document.getElementById('homeVenuesNext');

        function getVisibleCards() {
            return venueCards.filter(card => !card.hidden);
        }

        function updateMobileCounter() {
            if (!venuesGrid || !mobileCounter) return;
            const visible = getVisibleCards();
            if (!visible.length) {
                mobileCounter.textContent = '0 / 0';
                return;
            }
            const firstCard = visible[0];
            const cardWidth = firstCard.getBoundingClientRect().width || 280;
            const gap = 14;
            const currentPos = Math.round(venuesGrid.scrollLeft / (cardWidth + gap)) + 1;
            const clamped = Math.max(1, Math.min(visible.length, currentPos));
            mobileCounter.textContent = clamped + ' / ' + visible.length;
        }

        function scrollMobileBy(direction) {
            if (!venuesGrid) return;
            const visible = getVisibleCards();
            if (!visible.length) return;
            const step = (visible[0].getBoundingClientRect().width || 280) + 14;
            venuesGrid.scrollBy({
                left: direction * step,
                behavior: prefersReducedMotion ? 'auto' : 'smooth',
            });
        }

        filterBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                const selected = btn.getAttribute('data-bairro-filter') || 'todas';
                filterBtns.forEach(other => {
                    const active = other === btn;
                    other.classList.toggle('is-active', active);
                    other.setAttribute('aria-pressed', active ? 'true' : 'false');
                });
                venueCards.forEach(card => {
                    const bairro = card.getAttribute('data-bairro') || '';
                    card.hidden = selected !== 'todas' && bairro !== selected;
                    if (!card.hidden) card.classList.add('is-visible');
                });
                if (venuesGrid) venuesGrid.scrollLeft = 0;
                updateMobileCounter();
            });
        });

        if (mobilePrev) mobilePrev.addEventListener('click', () => scrollMobileBy(-1));
        if (mobileNext) mobileNext.addEventListener('click', () => scrollMobileBy(1));

        if (venuesGrid) {
            let scrollRaf = 0;
            venuesGrid.addEventListener('scroll', () => {
                if (scrollRaf) return;
                scrollRaf = requestAnimationFrame(() => {
                    scrollRaf = 0;
                    updateMobileCounter();
                });
            }, { passive: true });
            updateMobileCounter();
        }

        document.addEventListener('click', event => {
            const trigger = event.target.closest('[data-quadra-modal-trigger]');
            if (!trigger) return;
            const rawIdx = parseInt(trigger.getAttribute('data-quadra-index') || '0', 10);
            openModalAt(Number.isFinite(rawIdx) ? rawIdx : 0);
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        initReveal();
        initHomeExperience();
    });
})();
