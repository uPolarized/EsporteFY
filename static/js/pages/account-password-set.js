(() => {
    document.addEventListener('DOMContentLoaded', () => {
        const form = document.querySelector('.js-password-set-form, form.add-email-form');
        if (!form) return;

        form.addEventListener('submit', (event) => {
            const hasRecaptchaWidget = Boolean(form.querySelector('.g-recaptcha'));
            if (!hasRecaptchaWidget) return;

            if (typeof grecaptcha !== 'undefined' && typeof grecaptcha.getResponse === 'function') {
                const response = grecaptcha.getResponse();
                if (!response || response.length === 0) {
                    event.preventDefault();
                    const msg = 'Por favor, confirme que você não é um robô antes de continuar.';
                    if (window.showToast) {
                        window.showToast('warning', msg);
                    } else {
                        alert(msg);
                    }
                }
            }
        });
    });
})();
