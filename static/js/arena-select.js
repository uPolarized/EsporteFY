(() => {
    const SELECTOR = 'body.arena select:not([multiple]):not([size]):not([data-native-select])';
    const instances = new WeakMap();
    const allInstances = new Set();
    let activeInstance = null;
    let globalListenersBound = false;

    function getSelectedOption(select) {
        if (select.selectedIndex >= 0 && select.options[select.selectedIndex]) {
            return select.options[select.selectedIndex];
        }
        return select.options[0] || null;
    }

    function positionMenu(instance) {
        const { trigger, menu } = instance;
        const rect = trigger.getBoundingClientRect();
        if (!rect.width && !rect.height) return;

        const viewportW = window.innerWidth;
        const viewportH = window.innerHeight;
        const margin = 8;
        const gap = 6;
        const desiredWidth = Math.min(Math.max(rect.width, 180), viewportW - margin * 2);

        menu.style.width = `${desiredWidth}px`;
        menu.style.maxHeight = `${Math.min(280, Math.max(150, Math.floor(viewportH * 0.44)))}px`;

        const menuRect = menu.getBoundingClientRect();
        const menuHeight = Math.min(menuRect.height || 240, 280);
        const spaceBelow = viewportH - rect.bottom - margin;
        const spaceAbove = rect.top - margin;
        const openUp = spaceBelow < Math.min(menuHeight, 210) && spaceAbove > spaceBelow;

        const left = Math.max(margin, Math.min(rect.left, viewportW - desiredWidth - margin));
        const top = openUp
            ? Math.max(margin, rect.top - menuHeight - gap)
            : Math.min(viewportH - menuHeight - margin, rect.bottom + gap);

        menu.style.left = `${Math.round(left)}px`;
        menu.style.top = `${Math.round(top)}px`;
        menu.classList.toggle('is-open-up', openUp);
    }

    function closeInstance(instance, { restoreFocus = false } = {}) {
        if (!instance || !instance.isOpen) return;
        instance.isOpen = false;
        instance.wrapper.classList.remove('is-open');
        instance.trigger.setAttribute('aria-expanded', 'false');
        instance.menu.classList.remove('is-open');
        instance.menu.hidden = true;
        if (activeInstance === instance) activeInstance = null;
        if (restoreFocus) {
            instance.trigger.focus({ preventScroll: true });
        }
    }

    function closeAll(except = null) {
        allInstances.forEach((inst) => {
            if (inst !== except && inst.isOpen) {
                closeInstance(inst);
            }
        });
    }

    function openInstance(instance) {
        if (!instance || instance.select.disabled) return;
        closeAll(instance);
        rebuildOptions(instance);
        instance.isOpen = true;
        instance.wrapper.classList.add('is-open');
        instance.trigger.setAttribute('aria-expanded', 'true');
        instance.menu.hidden = false;
        positionMenu(instance);
        requestAnimationFrame(() => {
            if (!instance.isOpen) return;
            positionMenu(instance);
            instance.menu.classList.add('is-open');
            const selectedBtn = instance.menu.querySelector('.arena-select__option.is-selected')
                || instance.menu.querySelector('.arena-select__option:not(:disabled)');
            if (selectedBtn) {
                selectedBtn.scrollIntoView({ block: 'nearest' });
            }
        });
        activeInstance = instance;
    }

    function syncTrigger(instance) {
        const { select, trigger, labelEl } = instance;
        const selected = getSelectedOption(select);
        const text = selected ? selected.textContent.trim() : '';
        labelEl.textContent = text || 'Selecionar';
        trigger.classList.toggle('is-placeholder', !selected || selected.value === '');
        trigger.disabled = Boolean(select.disabled);
        instance.wrapper.classList.toggle('is-disabled', Boolean(select.disabled));

        const options = instance.menu.querySelectorAll('.arena-select__option');
        options.forEach((btn) => {
            const isSel = Number(btn.dataset.index) === select.selectedIndex;
            btn.classList.toggle('is-selected', isSel);
            btn.setAttribute('aria-selected', isSel ? 'true' : 'false');
        });
    }

    function rebuildOptions(instance) {
        const { select, menu } = instance;
        menu.textContent = '';

        Array.from(select.options).forEach((opt, idx) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'arena-select__option';
            btn.setAttribute('role', 'option');
            btn.dataset.index = String(idx);
            btn.dataset.value = opt.value;
            btn.disabled = Boolean(opt.disabled);

            const isSel = idx === select.selectedIndex;
            if (isSel) btn.classList.add('is-selected');
            if (opt.value === '') btn.classList.add('is-empty-option');
            btn.setAttribute('aria-selected', isSel ? 'true' : 'false');

            const textSpan = document.createElement('span');
            textSpan.className = 'arena-select__option-text';
            textSpan.textContent = opt.textContent.trim();

            const checkIcon = document.createElement('i');
            checkIcon.className = 'bi bi-check2 arena-select__check';
            checkIcon.setAttribute('aria-hidden', 'true');

            btn.append(textSpan, checkIcon);
            btn.addEventListener('click', (event) => {
                event.stopPropagation();
                if (opt.disabled) return;
                const changed = select.selectedIndex !== idx;
                select.selectedIndex = idx;
                select.value = opt.value;
                syncTrigger(instance);
                closeInstance(instance, { restoreFocus: true });
                if (changed) {
                    select.dispatchEvent(new Event('input', { bubbles: true }));
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });

            menu.appendChild(btn);
        });

        syncTrigger(instance);
    }

    function bindGlobalListeners() {
        if (globalListenersBound) return;
        globalListenersBound = true;

        document.addEventListener('pointerdown', (event) => {
            if (!activeInstance) return;
            const target = event.target;
            if (activeInstance.wrapper.contains(target) || activeInstance.menu.contains(target)) {
                return;
            }
            closeInstance(activeInstance);
        });

        document.addEventListener('keydown', (event) => {
            if (!activeInstance) return;
            if (event.key === 'Escape') {
                event.preventDefault();
                closeInstance(activeInstance, { restoreFocus: true });
                return;
            }

            const options = Array.from(activeInstance.menu.querySelectorAll('.arena-select__option:not(:disabled)'));
            if (!options.length) return;
            const currentIdx = options.indexOf(document.activeElement);

            if (event.key === 'ArrowDown') {
                event.preventDefault();
                const next = currentIdx < options.length - 1 ? options[currentIdx + 1] : options[0];
                next.focus();
            } else if (event.key === 'ArrowUp') {
                event.preventDefault();
                const prev = currentIdx > 0 ? options[currentIdx - 1] : options[options.length - 1];
                prev.focus();
            } else if (event.key === 'Home') {
                event.preventDefault();
                options[0].focus();
            } else if (event.key === 'End') {
                event.preventDefault();
                options[options.length - 1].focus();
            }
        });

        window.addEventListener('resize', () => {
            if (activeInstance) positionMenu(activeInstance);
        });

        window.addEventListener('scroll', (event) => {
            if (!activeInstance) return;
            if (activeInstance.menu.contains(event.target)) return;
            closeInstance(activeInstance);
        }, true);
    }

    function enhanceSelect(select) {
        if (!(select instanceof HTMLSelectElement) || instances.has(select)) return;
        if (select.closest('.arena-select')) return;

        bindGlobalListeners();

        const wrapper = document.createElement('div');
        wrapper.className = 'arena-select';
        if (select.classList.contains('form-select-sm')) wrapper.classList.add('arena-select--sm');

        select.parentNode.insertBefore(wrapper, select);
        wrapper.appendChild(select);
        select.classList.add('arena-select__native');
        select.setAttribute('tabindex', '-1');
        select.setAttribute('aria-hidden', 'true');

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'arena-select__trigger';
        trigger.setAttribute('aria-haspopup', 'listbox');
        trigger.setAttribute('aria-expanded', 'false');

        const selectId = select.id;
        if (selectId) {
            const label = document.querySelector(`label[for="${CSS.escape(selectId)}"]`);
            if (label) {
                if (!label.id) label.id = `${selectId}_label`;
                trigger.setAttribute('aria-labelledby', `${label.id} ${selectId}_value`);
            }
        }

        const labelEl = document.createElement('span');
        labelEl.className = 'arena-select__label';
        if (selectId) labelEl.id = `${selectId}_value`;

        const chevron = document.createElement('i');
        chevron.className = 'bi bi-chevron-down arena-select__chevron';
        chevron.setAttribute('aria-hidden', 'true');

        trigger.append(labelEl, chevron);
        wrapper.appendChild(trigger);

        const menu = document.createElement('div');
        menu.className = 'arena-select__menu';
        menu.setAttribute('role', 'listbox');
        menu.hidden = true;

        const portalParent = select.closest('.modal') || document.body;
        portalParent.appendChild(menu);

        const instance = {
            select,
            wrapper,
            trigger,
            labelEl,
            menu,
            isOpen: false,
            syncScheduled: false,
        };

        instances.set(select, instance);
        allInstances.add(instance);
        rebuildOptions(instance);

        trigger.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            if (instance.isOpen) {
                closeInstance(instance);
            } else {
                openInstance(instance);
            }
        });

        trigger.addEventListener('keydown', (event) => {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === ' ' || event.key === 'Enter') {
                if (!instance.isOpen) {
                    event.preventDefault();
                    openInstance(instance);
                    const targetOpt = instance.menu.querySelector('.arena-select__option.is-selected')
                        || instance.menu.querySelector('.arena-select__option:not(:disabled)');
                    requestAnimationFrame(() => targetOpt?.focus());
                }
            }
        });

        select.addEventListener('change', () => syncTrigger(instance));
        select.addEventListener('focus', () => {
            trigger.focus({ preventScroll: true });
        });

        const form = select.form;
        if (form) {
            form.addEventListener('reset', () => {
                requestAnimationFrame(() => syncTrigger(instance));
            });
        }

        const observer = new MutationObserver(() => {
            if (instance.syncScheduled) return;
            instance.syncScheduled = true;
            requestAnimationFrame(() => {
                instance.syncScheduled = false;
                rebuildOptions(instance);
            });
        });
        observer.observe(select, {
            childList: true,
            subtree: true,
            characterData: true,
            attributes: true,
            attributeFilter: ['disabled'],
        });
    }

    function initArenaSelects(root = document) {
        if (!document.body || !document.body.classList.contains('arena')) return;
        const scope = root && typeof root.querySelectorAll === 'function' ? root : document;
        scope.querySelectorAll(SELECTOR).forEach(enhanceSelect);
    }

    window.initArenaSelects = initArenaSelects;

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => initArenaSelects(document));
    } else {
        initArenaSelects(document);
    }

    document.addEventListener('shown.bs.modal', (event) => {
        initArenaSelects(event.target);
        allInstances.forEach((inst) => {
            if (event.target.contains(inst.select)) {
                syncTrigger(inst);
            }
        });
    });

    document.addEventListener('hide.bs.modal', () => {
        closeAll();
    });
})();
