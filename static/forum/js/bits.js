(() => {
    const page = document.querySelector('.bits-page, #home-bits');
    if (!page) return;
    const key = 'bits-shop:' + page.dataset.userId;
    const balance = Number(page.dataset.balance);
    const color = page.dataset.activeColor || '';
    let previous;
    const isHomeCard = page.id === 'home-bits';
    const value = page.querySelector('.home-stat, .bits-balance-value');
    const formatter = new Intl.NumberFormat();
    let animationFrame;

    function animateCount(from, to) {
        const started = performance.now();
        const duration = 900;

        function frame(now) {
            const progress = Math.min((now - started) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            value.textContent = formatter.format(Math.round(from + (to - from) * eased));
            if (progress < 1) animationFrame = requestAnimationFrame(frame);
        }

        animationFrame = requestAnimationFrame(frame);
    }

    function handleCardActive() {
        if (!value || !window.matchMedia('(prefers-reduced-motion: no-preference)').matches) return;
        cancelAnimationFrame(animationFrame);
        value.textContent = formatter.format(0);
        animateCount(0, balance);
    }

    function handleCardInactive() {
        cancelAnimationFrame(animationFrame);
        if (value) value.textContent = formatter.format(balance);
    }

    if (isHomeCard) {
        window.addEventListener('bits-card-active', handleCardActive);
        window.addEventListener('bits-card-inactive', handleCardInactive);
    }

    try {
        previous = JSON.parse(sessionStorage.getItem(key));
        sessionStorage.setItem(key, JSON.stringify({ balance, color }));
    } catch {
        return;
    }

    if (!previous || !Number.isFinite(previous.balance)) return;

    const change = balance - previous.balance;
    if (change > 0) {
        const delta = page.querySelector('.bits-delta');
        if (delta) delta.textContent = '+' + change;
        page.classList.add('balance-changed');

        if (!isHomeCard && value && window.matchMedia('(prefers-reduced-motion: no-preference)').matches) {
            animateCount(previous.balance, balance);
        }
    }
    if (color && color !== previous.color) {
        page.classList.add('color-changed');
    }
})();
