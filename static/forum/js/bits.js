(() => {
    const page = document.querySelector('.bits-page');
    const key = 'bits-shop:' + page.dataset.userId;
    const balance = Number(page.dataset.balance);
    const color = page.dataset.activeColor;
    let previous;

    try {
        previous = JSON.parse(sessionStorage.getItem(key));
        sessionStorage.setItem(key, JSON.stringify({ balance, color }));
    } catch {
        return;
    }

    if (!previous || !Number.isFinite(previous.balance)) return;

    const change = balance - previous.balance;
    if (change) {
        page.querySelector('.bits-delta').textContent = change > 0 ? '+' + change : String(change);
        page.classList.add('balance-changed');
    }
    if (color && color !== previous.color) {
        page.classList.add('color-changed');
    }
})();
